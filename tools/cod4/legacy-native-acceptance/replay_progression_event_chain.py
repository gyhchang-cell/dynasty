"""Replay bound release and migration classes at the native Forge player-event boundaries."""

from copy import deepcopy
from dataclasses import dataclass
from functools import cache
import gzip
from importlib.util import module_from_spec, spec_from_file_location
import json
from math import floor
import re
from struct import unpack_from
from uuid import UUID
from zipfile import ZipFile

from audit_release_migration_build_inputs import AUDIT, HANDLERS, PARSER, ROOT, body_hash, git, jar_contents, pin
from check_release_migration_overlay import LOOKUP, MIGRATION
from deadline_loot_inputs import SHARED, checked, expect, inputs
from release_program import CompiledClass, Evaluator, Method, Object, OPCODES, read_decoder
from release_scalar import float32
from run_army_roster_recovery import method_signature
from run_fixture import Cursor, MC, SERVER_PLAYER


DYN = "com/dynasty/"
LEGACY = DYN + "LegacyPlayerProgression"
EVENTS = DYN + "DynastyWorldEvents"
MANUAL = DYN + "DynastyManual"
STATS = DYN + "DynastyStats"
PERKS = DYN + "DynastyRankPerks"
ADVANCEMENTS = DYN + "DynastyAdvancements"
MERIT = DYN + "DynastyMerit"
CONTENT = DYN + "expansion/ContentProgress"
SLOTS = DYN + "DynastySlotProgression"
SCHOOL = DYN + "DynastySchoolProgression"
ARMY = DYN + "army/ArmyRoster"
SECRET = DYN + "cod3/SecretTracker"
GUIDANCE = DYN + "expansion/ExpansionSupplies$Guidance"
SUPPLIES = DYN + "expansion/ExpansionSupplies"
PLAYER = MC + "world/entity/player/Player"
LIST = MC + "server/players/PlayerList"
LEVEL = MC + "server/level/ServerLevel"
ENTITY = MC + "world/entity/Entity"
TAG = MC + "nbt/CompoundTag"
ITEM = MC + "world/item/ItemStack"
ITEM_LIKE = MC + "world/level/ItemLike"
INVENTORY = MC + "world/entity/player/Inventory"
ATTRS = MC + "world/entity/ai/attributes/"
CONNECTION = MC + "network/Connection"
PACKET_LISTENER = MC + "server/network/ServerGamePacketListenerImpl"
ACTION = MC + "network/protocol/game/ServerboundClientCommandPacket"
SERVER = MC + "server/MinecraftServer"
KEY = MC + "resources/ResourceKey"
RESOURCE = MC + "resources/ResourceLocation"
FORGE = "net/minecraftforge/"
FACTORY = FORGE + "event/ForgeEventFactory"
PLAYER_EVENT = FORGE + "event/entity/player/PlayerEvent$"
EVENT_BASE = PLAYER_EVENT.removesuffix("$")
LIVING_EVENT = FORGE + "event/entity/living/LivingEvent"
CLONE, LOGIN, DIM = (PLAYER_EVENT + name for name in ("Clone", "PlayerLoggedInEvent", "PlayerChangedDimensionEvent"))
BUS = FORGE + "eventbus/api/IEventBus"
OPS = "fixture/LegacyOpcodes"
GIVEN = "dynasty_manual_given"
NESTED = "PlayerPersisted"
WINDOW = "dynasty_merit_kill_window"
SPENT = "dynasty_merit_kill_earned"
BLESSING = "DynastyXuanniaoBlessing"
FIRST_KILL = "dynasty_firstkill_dragon_emperor"
RELEASE_BUILD = "resume-20261203/cod4-legacy-release-build-input-selection.json"
RELEASE_BUILD_SHA = "1afd69e18f22329706289ecec0443feb109887bf7bf993ca51103960bfd1526b"
IDENTITY = "resume-20261123/cod4-migration-original-uuid-native-evidence-gap.json"
SCOPE_HEAD = "eea7b13ff3c8f2ccd3d4300388c1019fe95438dc"
GATE = AUDIT / "legacy-migration-acceptance"
LEDGER_SHA = "98daffb246d62cf1f2a4a964eb36b64be2d3d9ea93b2423c91f5fdd74f1ff7b0"
READ_PLAYER = ROOT / "tools/cod4/armor-network-acceptance/read-playerdata.py"
ORIGINAL = {
    "bcfabdf2f0b76fe79b7865ffe098def95ef902b57c6856e919d7f6f1209bca08",
    "859ca33729458ed5264247ce863f7d6268a906d6a627486f8421260f5d9f545d",
}
NATIVE = {
    ENTITY: "4701eaf96a2590af14040385e0c90c0e8b3ef47d74c12c582cb3d489b5864f08",
    SERVER_PLAYER: "9d59893de44e4a3a38d892e27376714bd05636fa6f31cdda10d9a0701c3342e3",
    LIST: "d7f410a1fe9eb05185b9bd59b49bea8cf9cd24069730951b94b665b64e9b4653",
    FACTORY: "75c2fec6bc1bdc376ff966df4568413e7144245bd6a62d91c19a92cffe7216a9",
    CLONE: "5a2930cbdde2f8c723337f71bfedaa9c3bc71b0e173e3a48084874c717a214dd",
    LOGIN: "22e99631ba69430ed1bfee1a5612d6ae26bfce2d3babe1947f8214f6d5285383",
    DIM: "3d7402958d0781b7ee014aa805eef5e079e0c8dd864271603f4ba42f657ab8d1",
    EVENT_BASE: "281b6ea88f16d58b30fc19794e63b47bd4640ce6e504ba14ae08248ef8812e90",
    LIVING_EVENT: "9a923a546c71adc6a40d55a74bf9ab5a2bf9efb2893dbe8a2501bb58154650a3",
    PACKET_LISTENER: "8bcf74fa649eeec89b4f22726da82f64db2d7e6dbc05e96e300e349daca04649",
    PACKET_LISTENER + "$2": "d8383ea9b20ee80e9efe9307fda309b4116e6a9485536523cf3b90e2d623d6fc",
}
RESTORE = Method(SERVER_PLAYER, "m_9015_", f"(L{SERVER_PLAYER};Z)V")
CLIENT_COMMAND = Method(PACKET_LISTENER, "m_6272_", f"(L{ACTION};)V")
RESPAWN = Method(LIST, "m_11236_", f"(L{SERVER_PLAYER};Z)L{SERVER_PLAYER};")
PLACE = Method(LIST, "m_11261_", f"(L{CONNECTION};L{SERVER_PLAYER};)V")
TRAVEL = Method(SERVER_PLAYER, "m_8999_", f"(L{LEVEL};DDDFF)V")
TELEPORTER = Method(SERVER_PLAYER, "changeDimension", f"(L{LEVEL};L{FORGE}common/util/ITeleporter;)L{ENTITY};")
GET_SAVE = Method(ENTITY, "m_20240_", f"(L{TAG};)L{TAG};")
LOAD_SAVE = Method(ENTITY, "m_20258_", f"(L{TAG};)V")
MIGRATE = Method(LEGACY, "clonePlayer", f"(L{CLONE};)V")
RECONCILE_COPY = Method(CONTENT, "clone", f"(L{CLONE};)V")
MILESTONE_COPY = Method(SLOTS, "onClone", f"(L{CLONE};)V")
SCHOOL_COPY = Method(SCHOOL, "onClone", f"(L{CLONE};)V")
ARMY_COPY = Method(ARMY, "clone", f"(L{CLONE};)V")
SECRET_COPY = Method(SECRET, "clone", f"(L{CLONE};)V")
GUIDANCE_RESET = Method(GUIDANCE, "clone", f"(L{CLONE};)V")
LOGIN_SUBSCRIBER = Method(EVENTS, "onPlayerLogin", f"(L{LOGIN};)V")
APPLY_RANK = Method(PERKS, "apply", f"(L{SERVER_PLAYER};)V")
DERIVED_RANK = Method(ADVANCEMENTS, "checkDerived", f"(L{SERVER_PLAYER};)V")
DIMENSION_TICK = Method(EVENTS, "onServerTick", f"(L{FORGE}event/TickEvent$ServerTickEvent;)V")
DIMENSION_LANDINGS = {"dim_celestial": (224, 216), "dim_underworld": (233, 221)}
INIT_OWNERS = {LEGACY, STATS, PERKS}


@dataclass
class NbtTag:
    kind: int
    value: object


def compound(value=None):
    return NbtTag(10, {} if value is None else value)


def archive_frames():
    reference = json.loads((AUDIT / IDENTITY).read_text())["private_identity"]
    files = {row["sha256"]: row for row in reference["player_archives"] if row["nbt_uuid_path"] == "UUID"}
    expect(files.keys() == ORIGINAL and not reference["second_original_uuid_bound"], "Archive custody changed")
    spec = spec_from_file_location("legacy_typed_nbt_base", READ_PLAYER)
    module = module_from_spec(spec)
    spec.loader.exec_module(module)

    class TypedNbt(module.Nbt):
        def tag(self, kind):
            if kind != 10:
                return NbtTag(kind, super().tag(kind))
            values = {}
            while child := self.unpack("B"):
                name = self.text()
                expect(name not in values, "Duplicate historical NBT key")
                values[name] = self.tag(child)
            return compound(values)

    result = {}
    for digest, item in files.items():
        path = checked(ROOT / item["path"], digest)
        reader = TypedNbt(gzip.decompress(path.read_bytes()))
        expect(reader.unpack("B") == 10, "Expected a compound player image")
        reader.text()
        player = reader.tag(10)
        expect(reader.i == len(reader.b), "Trailing archive NBT")
        identity = UUID(bytes=b"".join(word.to_bytes(4, "big", signed=True) for word in player.value["UUID"].value))
        expect(str(identity) == path.name.split(".", 1)[0], "Archive UUID does not match saved file")
        result["backup" if path.suffix == ".dat_old" else "last_snapshot"] = (pin(path), player, str(identity))
    expect(len({frame[2] for frame in result.values()}) == 1, "Inputs must be the same original player")
    return result


class MigrationVM(Evaluator):
    @cache
    def program(self, method):
        opcodes = OPCODES | {"putstatic": 0xB3, "anewarray": 0xBD, "newarray": 0xBC,
                             "tableswitch": 0xAA, "lookupswitch": 0xAB, "athrow": 0xBF}
        instructions = {}
        for row in self.classes[method.owner].method_body(method):
            label, ref = row["op"], row.get("constant")
            operands = bytes.fromhex(row["operands_hex"])
            pc = row["offset"]
            if method.owner in INIT_OWNERS or method == SECRET_COPY:
                if label == "putstatic":
                    field = ref.split(" / ")[1]
                    instructions[pc] = (0xB8, operands, f"{OPS} / {field} / (Ljava/lang/Object;)V")
                    continue
                adapter = {
                    "anewarray": "array / (I)Ljava/lang/Object;", "newarray": "array / (I)Ljava/lang/Object;",
                    "op_bc": "array / (I)Ljava/lang/Object;", "op_53": "store / (Ljava/lang/Object;ILjava/lang/Object;)V",
                    "op_4f": "storeInt / (Ljava/lang/Object;II)V",
                    "op_32": "load / (Ljava/lang/Object;I)Ljava/lang/Object;", "op_2e": "loadInt / (Ljava/lang/Object;I)I",
                    "op_be": "length / (Ljava/lang/Object;)I", "op_68": "multiplyInt / (II)I",
                    "op_6b": "multiplyDouble / (DD)D", "op_86": "intToFloat / (I)F",
                    "op_6a": "multiplyFloat / (FF)F",
                }.get(label)
                if adapter:
                    instructions[pc] = (0xB8, operands, f"{OPS} / {adapter}")
                    continue
            op = opcodes[label] if label in opcodes else int(label[3:], 16)
            if method.owner in (STATS, PERKS):
                op = {0x64: 0x65, 0x95: 0x97, 0xAF: 0xB0}.get(op, op)
            if method == CLIENT_COMMAND and op == 0x95:
                op = 0x97  # The fixture uses only finite health values.
            instructions[pc] = (op, operands, ref)
        return instructions


class Replay:
    def __init__(self, classes, *, clone_order="before_content", has_space=True):
        self.vm = MigrationVM(classes, self)
        self.has_subscriber = LEGACY in classes
        self.clone_order = clone_order
        self.listeners = None
        self.has_space = has_space
        self.statics = {}
        self.posts = []
        self.invalid = []
        self.deliveries = []
        self.rank_perk_reads = []
        self.award_requests = []
        self.dimension = "minecraft:overworld"
        if self.has_subscriber:
            self.vm.run(Method(LEGACY, "<clinit>", "()V"), None, [])
            expect(len(self.statics["ROOT_TYPES"]) == 104 and len(self.statics["FIRST_KILLS"]) == 10,
                   "Typed whitelist initialization lost keys")
        for owner in (STATS, PERKS):
            self.vm.run(Method(owner, "<clinit>", "()V"), None, [])

    @staticmethod
    def actor(identity):
        attrs = {key: Object(ATTRS + "AttributeInstance") for key in ("f_22276_", "f_22281_", "f_22284_")}
        return Object(SERVER_PLAYER, {"uuid": identity, "persistentData": compound(), "attributes": attrs,
                                     "health": 20.0, "f_8944_": False, "tabListHeader": None, "tabListFooter": None})

    @staticmethod
    def evaluate(method):
        return (method.owner in (LEGACY, FACTORY, MANUAL) or method in (LOGIN_SUBSCRIBER, RECONCILE_COPY)
                or method.owner == STATS and method.name in ("getRank", "getMerit", "getRebellion", "setRank",
                                                             "rankForMerit", "thresholds", "addMerit", "meritToNext")
                or method.owner == PERKS and method != APPLY_RANK
                or method.owner == ADVANCEMENTS and method.name in ("checkDerived", "awardForRank")
                or method in (MILESTONE_COPY, SCHOOL_COPY, ARMY_COPY, SECRET_COPY, GUIDANCE_RESET)
                or method.owner == SLOTS and method.name == "progress"
                or method.owner == ARMY and method.name == "data"
                or method.owner == SUPPLIES and method.name == "clearWarm"
                or method.owner in (CLONE, LOGIN, DIM, EVENT_BASE, LIVING_EVENT)
                and method.name in ("<init>", "getOriginal", "isWasDeath", "getFrom", "getTo")
                or method.owner == EVENT_BASE and method.name == "getEntity")

    @staticmethod
    def instance_of(value, owner):
        if isinstance(value, Object):
            return value.type_name == owner
        types = {"java/lang/String": str, "java/lang/Integer": int, "java/util/Map$Entry": tuple}
        return owner in types and isinstance(value, types[owner])

    @staticmethod
    def new(owner):
        if owner == "java/util/LinkedHashMap":
            return {}
        if owner == "java/util/ArrayList":
            return []
        if owner == TAG:
            return compound()
        if owner == MC + "nbt/ListTag":
            return NbtTag(9, [])
        return Object(owner)

    def static(self, owner, name, descriptor):
        if owner in INIT_OWNERS:
            return self.statics[name]
        if owner in (ATTRS + "Attributes", ATTRS + "AttributeModifier$Operation"):
            return name
        if owner == FORGE + "common/MinecraftForge" and name == "EVENT_BUS":
            return Object(BUS)
        if owner == MANUAL and name == "MANUAL":
            return Object(FORGE + "registries/RegistryObject")
        if owner == DYN + "Dynasty" and name == "LOGGER":
            return Object("org/slf4j/Logger")
        raise ValueError((owner, name, descriptor))

    @staticmethod
    def nbt(name, receiver, args):
        fields = receiver.value
        previous = fields.get(args[0]) if args else None
        kind = previous.kind if previous else 0
        if name == "m_128365_":
            fields[args[0]] = args[1]
            return previous
        if name == "m_128379_":
            fields[args[0]] = NbtTag(1, int(args[1]))
            return None
        if name == "m_128405_":
            fields[args[0]] = NbtTag(3, args[1])
            return None
        if name == "m_128473_":
            fields.pop(args[0], None)
            return None
        if name == "m_128425_":
            return kind == args[1] or args[1] == 99 and 1 <= kind <= 6
        if name == "m_128403_":
            return kind == 11 and len(previous.value) == 4
        if name == "m_128471_":
            return (int(previous.value) & 255) != 0 if 1 <= kind <= 6 else False
        if name == "m_128451_":
            return int(previous.value) if 1 <= kind <= 6 else 0
        if name == "m_128469_":
            return previous if kind == 10 else compound()
        if name == "m_128441_":
            return previous is not None
        if name == "m_128423_":
            return previous
        if name == "m_6426_":
            return receiver if receiver.kind in (1, 2, 3, 4, 5, 6, 8) else deepcopy(receiver)
        raise ValueError(f"Unhandled CompoundTag call: {name}")

    def invoke(self, method, receiver, args):
        owner, name = method.owner, method.name
        if owner == OPS:
            if name == "array":
                return [None] * args[0]
            if name in ("load", "loadInt"):
                return args[0][args[1]]
            if name == "length":
                return len(args[0])
            if name in ("store", "storeInt"):
                args[0][args[1]] = args[2]
                return None
            if name in ("multiplyInt", "multiplyDouble"):
                return args[0] * args[1]
            if name == "intToFloat":
                return float(args[0])
            if name == "multiplyFloat":
                return float32(args[0] * args[1])
            self.statics[name] = args[0]
            return None
        if owner in (TAG, MC + "nbt/Tag", MC + "nbt/ListTag"):
            if name == "<init>":
                return None
            return self.nbt(name, receiver, args)
        if owner == FORGE + "event/entity/EntityEvent" and name == "<init>":
            return None
        if owner in (CLONE, LOGIN, DIM) and name == "getEntity":
            return self.vm.run(Method(EVENT_BASE, "getEntity", f"()L{PLAYER};"), receiver, [])
        if owner == BUS and name == "post":
            event, = args
            subject = self.vm.run(Method(EVENT_BASE, "getEntity", f"()L{PLAYER};"), event, [])
            receipt = {"event": event.type_name.rsplit("$", 1)[1], "uuid": subject.fields["uuid"]}
            if event.type_name == CLONE:
                old = self.vm.run(Method(CLONE, "getOriginal", f"()L{PLAYER};"), event, [])
                death = self.vm.run(Method(CLONE, "isWasDeath", "()Z"), event, [])
                receipt.update(was_death=bool(death), same_uuid=old.fields["uuid"] == subject.fields["uuid"],
                               different_objects=old is not subject,
                               forge_nested_is_initially_aliased=self.data(old).get(NESTED) is self.data(subject).get(NESTED)
                               if NESTED in self.data(old) else False)
                migration = (MIGRATE,) if self.has_subscriber else ()
                dispatch = (*migration, RECONCILE_COPY) if self.clone_order == "before_content" else (RECONCILE_COPY, *migration)
                for listener in self.listeners if self.listeners is not None else dispatch:
                    self.vm.run(listener, None, [event])
            elif event.type_name == LOGIN:
                self.vm.run(LOGIN_SUBSCRIBER, None, [event])
            elif event.type_name == DIM:
                receipt.update(from_dimension=self.vm.run(Method(DIM, "getFrom", f"()L{KEY};"), event, []),
                               to_dimension=self.vm.run(Method(DIM, "getTo", f"()L{KEY};"), event, []))
            self.posts.append(receipt)
            return False
        if owner in (SERVER_PLAYER, PLAYER, ENTITY):
            if name == "getPersistentData":
                return receiver.fields["persistentData"]
            if name == "m_20148_":
                return receiver.fields["uuid"]
            if name == "m_150109_":
                return Object(INVENTORY)
            if name == "m_36176_":
                self.deliveries.append({"uuid": receiver.fields["uuid"], "via": "drop", "item": args[0].fields["item"]})
                return Object("item_entity")
            if name in ("m_213846_", "m_143429_"):
                return None
            if name == "m_21051_":
                return receiver.fields["attributes"][args[0]]
            if name == "m_21223_":
                return receiver.fields["health"]
            if name == "m_21233_":
                return 20.0 + sum(self.perk_values(receiver).get("f_22276_", {}).values())
            if name == "m_21153_":
                receiver.fields["health"] = args[0]
                return None
        if owner == ATTRS + "AttributeInstance":
            if name == "m_22111_":
                return receiver.fields.get(args[0])
            if name == "m_22120_":
                receiver.fields.pop(args[0])
                return None
            if name == "m_22125_":
                modifier, = args
                expect(modifier.fields["id"] not in receiver.fields, "Duplicate modifier ID")
                receiver.fields[modifier.fields["id"]] = modifier
                return None
        if owner == ATTRS + "AttributeModifier":
            if name == "<init>":
                receiver.fields.update(zip(("id", "name", "amount", "operation"), args, strict=True))
                return None
            if name == "m_22218_":
                return receiver.fields["amount"]
        if owner == LEVEL and name == "m_46472_":
            return receiver.fields["dimension"]
        if (owner, name) == (SERVER, "m_6846_"):
            return Object(LIST)
        if method == RESPAWN:
            return self.clone(args[0], keep_everything=args[1])
        if owner == KEY and name == "m_135782_":
            namespace, path = receiver.split(":", 1)
            return Object(RESOURCE, {"m_135827_": namespace, "m_135815_": path})
        if owner == RESOURCE:
            return receiver.fields[name]
        if owner == SERVER_PLAYER and method == RESTORE:
            return self.vm.execute(method, {0: receiver, 1: args[0], 2: args[1]}, 296)
        if owner == "java/util/UUID" and name == "equals":
            return receiver == args[0]
        if owner == "java/lang/String" and name == "equals":
            return receiver == args[0]
        if owner == "java/util/UUID" and name == "fromString":
            return str(UUID(args[0]))
        if owner == "java/lang/Math" and name in ("max", "min"):
            return (max if name == "max" else min)(args)
        if owner == "java/lang/Math" and name == "round":
            return floor(args[0] + 0.5)
        if owner == FORGE + "registries/RegistryObject" and name == "get":
            return Object(ITEM_LIKE)
        if owner == ITEM and name == "<init>":
            receiver.fields["item"] = "dynasty:dynasty_manual"
            return None
        if owner == INVENTORY and name == "m_36054_":
            if self.has_space:
                self.deliveries.append({"uuid": self.login_actor.fields["uuid"], "via": "inventory",
                                        "item": args[0].fields["item"]})
            return self.has_space
        if owner == DYN + "DynastyTrinkets" and name in ("tick", "forget"):
            return None
        if owner == DYN + "DynastyTrinkets" and name in ("activeIds", "meritMultiplier"):
            return set() if name == "activeIds" else 1.0
        if owner == "java/util/Set" and name == "contains":
            return args[0] in receiver
        if method == APPLY_RANK:
            actor, = args
            before = self.stats(actor)
            self.vm.run(APPLY_RANK, None, args)
            self.rank_perk_reads.append({"before": before, "after": self.stats(actor), "modifiers": self.perk_values(actor)})
            return None
        if owner == ADVANCEMENTS and name == "award":
            self.award_requests.append(args[1])
            return None
        if (owner, name) in ((ADVANCEMENTS, "awardForEvent"), (MERIT, "onEvent")):
            actor, key = args
            advancement_pc, merit_pc = DIMENSION_LANDINGS[key]
            pc = advancement_pc if owner == ADVANCEMENTS else merit_pc
            return self.vm.execute(method, {0: actor, 1: key}, pc, stop_before=328 if owner == MERIT else None)
        if owner == MC + "network/chat/Component" and name == "m_237113_":
            return args[0]
        if owner == "org/slf4j/Logger" and name == "warn":
            self.invalid.extend(args[2])
            return None
        if owner == "java/lang/Integer":
            return args[0] if name == "valueOf" else receiver
        if owner == "java/util/List":
            if name == "of":
                return tuple(args[0]) if method.arguments == ("[Ljava/lang/Object;",) else tuple(args)
            if name == "copyOf":
                return tuple(args[0])
            if name == "add":
                receiver.append(args[0])
                return True
            if name == "isEmpty":
                return not receiver
        if owner in ("java/util/LinkedHashMap", "java/util/ArrayList") and name == "<init>":
            return None
        if owner == "java/util/Map":
            if name == "copyOf":
                return dict(args[0])
            if name == "put":
                previous = receiver.get(args[0])
                receiver[args[0]] = args[1]
                return previous
            if name == "entrySet":
                return list(receiver.items())
        if owner == "java/util/Map$Entry":
            return receiver[0 if name == "getKey" else 1]
        if name == "iterator":
            return Cursor(receiver)
        if owner == "java/util/Iterator":
            return receiver.has_next() if name == "hasNext" else receiver.take()
        raise ValueError(f"Unhandled progression boundary: {method}")

    @staticmethod
    def data(actor):
        return actor.fields["persistentData"].value

    def load(self, identity, image):
        actor = self.actor(identity)
        self.vm.execute(LOAD_SAVE, {0: actor, 1: deepcopy(image)}, 490, stop_before=513)
        return actor

    def save(self, actor):
        image = compound()
        self.vm.execute(GET_SAVE, {0: actor, 1: image}, 475, stop_before=497)
        return image

    def login(self, actor):
        self.login_actor = actor
        self.vm.execute(PLACE, {2: actor}, 1159)

    def clone(self, old, *, keep_everything, target_defaults=None):
        replacement = self.actor(old.fields["uuid"])
        if target_defaults:
            self.data(replacement).update(deepcopy(target_defaults))
        self.vm.execute(RESPAWN, {1: old, 2: keep_everything, 9: replacement}, 137, stop_before=144)
        return replacement

    def respawn_command_branch(self, actor, *, end_return=False, reject_while_alive=False):
        packet_handler = Object(PACKET_LISTENER, {"f_9743_": actor, "f_9745_": Object(SERVER)})
        actor.fields["f_8944_"] = end_return
        actor.fields["health"] = 20.0 if end_return or reject_while_alive else 0.0
        end = 97 if end_return else 148
        self.vm.execute(CLIENT_COMMAND, {0: packet_handler}, respawn_switch_landing(self.vm.classes), stop_before=end)
        expect(not actor.fields["f_8944_"], "End-return command should consume the wonGame marker")
        return packet_handler.fields["f_9743_"]

    def travel(self, actor, to, *, teleporter=False):
        old_level = Object(LEVEL, {"dimension": self.dimension})
        new_level = Object(LEVEL, {"dimension": to})
        if teleporter:
            same_player = self.vm.execute(TELEPORTER, {0: actor, 1: new_level, 4: self.dimension}, 466)
            expect(same_player is actor, "Native teleporter event tail replaced the player")
        else:
            self.vm.execute(TRAVEL, {0: actor, 1: new_level, 10: old_level}, 247)
        expect(self.posts[-1]["to_dimension"] == to and self.posts[-1]["from_dimension"] == self.dimension,
               "Ordinary dimension event endpoints drifted")
        self.dimension = to

    def stats(self, actor):
        return {name: self.vm.run(Method(STATS, "get" + name.title(), f"(L{PLAYER};)I"), None, [actor])
                for name in ("rank", "merit")}

    def scanned_dimension(self, actor):
        level = Object(LEVEL, {"dimension": self.dimension})
        self.vm.execute(DIMENSION_TICK, {3: level, 5: actor}, 225, stop_before=336)

    @staticmethod
    def perk_values(actor):
        return {attribute: {item.fields["name"]: item.fields["amount"] for item in inst.fields.values()}
                for attribute, inst in actor.fields["attributes"].items() if inst.fields}


def respawn_switch_landing(classes):
    # Verify the compiled enum's PERFORM_RESPAWN mapping and its lookup-switch target.
    dispatcher = Method(PACKET_LISTENER + "$2", "<clinit>", "()V")
    initializers = classes[dispatcher.owner].method_body(dispatcher)
    [mapping] = [i for i, row in enumerate(initializers) if " / PERFORM_RESPAWN / " in row.get("constant", "")]
    expect([row["op"] for row in initializers[mapping + 2:mapping + 4]] == ["op_04", "op_4f"],
           "Client respawn action enum no longer maps to case 1")
    [switch] = [row for row in classes[PACKET_LISTENER].method_body(CLIENT_COMMAND) if row["op"] == "op_ab"]
    operands = bytes.fromhex(switch["operands_hex"])
    switch_pc = switch["offset"]
    padding = (-(switch_pc + 1)) % 4
    _, count = unpack_from(">ii", operands, padding)
    entries = dict(unpack_from(">ii", operands, padding + 8 + i * 8) for i in range(count))
    landing = switch_pc + entries[1]
    expect(landing == 60, "Changed native respawn guard entry")
    return landing


def historical_case(classes, frame, keep_everything, *, order="before_content", has_space=True):
    pin_record, image, identity = frame
    w = Replay(classes, clone_order=order, has_space=has_space)
    original = w.load(identity, image)
    archived = deepcopy(w.data(original))
    expected_stats = w.stats(original)
    expect(expected_stats["rank"] > 0 and expected_stats["merit"] > 0 and GIVEN not in archived,
           "Expected archived earned progress without the later manual receipt")
    w.login(original)
    expect(len(w.deliveries) == 1 and w.stats(original) == expected_stats, "First-login receipt changed")
    stable_after_login = deepcopy(w.data(original))
    w.login(original)
    w.travel(original, "dynasty:celestial_dynasty")
    w.travel(original, "minecraft:overworld", teleporter=True)
    expect(w.data(original) == stable_after_login and len(w.deliveries) == 1, "Relog or ordinary travel changed progress")
    before = w.save(original)
    expect(before.value["ForgeData"] is not original.fields["persistentData"], "Entity save should detach its ForgeData")
    original = w.load(identity, before)
    w.login(original)
    expect(len(w.deliveries) == 1, "Native ForgeData reopen replayed the manual")
    replacement = w.respawn_command_branch(original, end_return=keep_everything)
    expect(replacement is not original and w.posts[-1]["event"] == "Clone"
           and w.posts[-1]["was_death"] == (not keep_everything), "Native command branch did not reach the expected Clone")
    expect(w.data(original) == stable_after_login, "Clone touched the historical source root")
    after_clone = w.stats(replacement)
    has_previous_manual_receipt = GIVEN in w.data(replacement)
    expect(after_clone == (expected_stats if w.has_subscriber else {"rank": 0, "merit": 0})
           and has_previous_manual_receipt == w.has_subscriber,
           "Installed versus candidate Clone behavior changed")
    expect(set(w.data(replacement)) & set(archived) == (set(archived) if w.has_subscriber else set()),
           "A retained original root field diverged")
    expect(not w.has_subscriber or all(w.data(replacement)[key] == tag
                                      for key, tag in w.data(original).items() if key in archived),
           "Migrated root fields should retain the original typed values")
    event_count = len(w.posts)
    expect(w.respawn_command_branch(replacement, reject_while_alive=True) is replacement
           and len(w.posts) == event_count, "A repeat respawn action on a living replacement triggered another Clone")
    w.login(replacement)
    after_second_login = w.save(replacement)
    w.login(w.load(identity, after_second_login))
    expect(len(w.deliveries) == (1 if w.has_subscriber else 2), "Handbook replay after clone changed")
    return {"source": pin_record, "data_version": image.value["DataVersion"].value, "expected_stats": expected_stats,
            "archived_forge_data": {key: {"type": tag.kind, "value": tag.value} for key, tag in archived.items()},
            "after_clone": after_clone, "clone_inherits_manual_receipt": has_previous_manual_receipt,
            "manual_deliveries": w.deliveries, "events": w.posts,
            "repeat_respawn_action_after_replacement_posts_no_clone": True,
            "copied_archive_keys": sorted(set(archived) & set(w.data(replacement))),
            "rank_apply_reads": w.rank_perk_reads}


def tag_record(tag):
    if tag.kind == 10:
        return {"type": 10, "value": {key: tag_record(value) for key, value in tag.value.items()}}
    return {"type": tag.kind, "value": tag.value}


def version_controls(classes, frame):
    """Inject field variants into a copy of one original file and traverse the real event bridge."""
    _, historical, original_uuid = frame
    cases = {}
    for case in ("no_forge_data", "old_partial", "typed_current", "missing_rank_existing_manual", "malformed"):
        image = deepcopy(historical)
        tagged = image.value["ForgeData"].value
        if case == "no_forge_data":
            del image.value["ForgeData"]
        elif case == "old_partial":
            tagged[WINDOW] = NbtTag(4, 1998)
            tagged[NESTED] = compound({FIRST_KILL: NbtTag(1, 1), "retained_owner_metadata": NbtTag(8, "original")})
            tagged["unreviewed_root"] = NbtTag(8, "leave on the source")
        elif case == "typed_current":
            tagged[WINDOW] = NbtTag(4, 1998)
            tagged[SPENT] = NbtTag(3, 9)
            tagged[BLESSING] = deepcopy(historical.value["UUID"])
            tagged[GIVEN] = NbtTag(1, 1)
            tagged[FIRST_KILL] = NbtTag(1, 0)
            tagged[NESTED] = compound({FIRST_KILL: NbtTag(1, 1)})
        elif case == "missing_rank_existing_manual":
            del tagged["dynasty_rank"]
            tagged[GIVEN] = NbtTag(1, 1)
        else:
            tagged[WINDOW] = NbtTag(3, 1998)
            tagged[SPENT] = NbtTag(3, 9)
            tagged[BLESSING] = NbtTag(11, [0, 0, 0])
            tagged["dynasty_rank"] = NbtTag(4, 2)
            tagged["dq_p_18"] = NbtTag(8, "1")
        w = Replay(classes, clone_order="after_content")
        player = w.load(original_uuid, image)
        source_before = deepcopy(w.data(player))
        replacement = w.clone(player, keep_everything=False)
        copied = w.data(replacement)
        expect(source_before == w.data(player), "Source typed root was mutated")
        expect(w.data(w.load(original_uuid, w.save(replacement))) == copied, "Native ForgeData handoff lost migrated values")
        if case == "no_forge_data":
            expect(copied == {} and w.invalid == [], "Missing data should not fabricate progress or diagnostic")
        if case == "old_partial":
            expect(WINDOW not in copied and SPENT not in copied and "unreviewed_root" not in copied
                   and copied[FIRST_KILL].value == 1 and copied[NESTED].value["retained_owner_metadata"].value == "original"
                   and w.invalid == [WINDOW + "/" + SPENT], "Wrote an incomplete budget or lost a nested receipt")
        if case == "typed_current":
            expect(all(copied[key] == tagged[key] for key in (BLESSING, WINDOW, SPENT, GIVEN))
                   and copied[FIRST_KILL].value == 1 and tagged[FIRST_KILL].value == 0
                   and copied[NESTED] is not tagged[NESTED] and not w.invalid, "Typed pair, UUID or alias diverged")
        if case == "missing_rank_existing_manual":
            expect("dynasty_rank" not in copied and copied["dynasty_merit"].value == 280 and not w.invalid,
                   "Source without a rank should only copy its earned merit")
        if case == "malformed":
            expect(not ({WINDOW, SPENT, BLESSING, "dynasty_rank", "dq_p_18"} & copied.keys())
                   and set(w.invalid) == {BLESSING, "dynasty_rank", "dq_p_18", WINDOW + "/" + SPENT}
                   and w.stats(replacement) == {"rank": 0, "merit": 280},
                   "Malformed tags contaminated another field or fabricated an economic budget")
        before_login = {key: tag_record(tag) for key, tag in sorted(copied.items())}
        w.login(replacement)
        w.login(replacement)
        expect(len(w.deliveries) == (0 if case in ("typed_current", "missing_rank_existing_manual") else 1),
               "Optional receipt was consumed incorrectly")
        immediately_after_login = w.stats(replacement)
        cases[case] = {"copied_before_login": before_login,
                       "malformed_or_incomplete_fields_logged": sorted(w.invalid),
                       "manual_deliveries_over_two_logins": len(w.deliveries),
                       "stats_after_two_logins": immediately_after_login}
        if case == "missing_rank_existing_manual":
            expect(immediately_after_login == {"rank": 0, "merit": 280} and not w.rank_perk_reads,
                   "Existing handbook receipt should bypass the login rank update")
            w.vm.run(DERIVED_RANK, None, [replacement])
            expect(w.stats(replacement) == {"rank": 2, "merit": 280}
                   and "rank_official" in w.award_requests and "rank_scholar" not in w.award_requests
                   and w.perk_values(replacement)["f_22276_"] == {"dynasty_rank_health": 4.0},
                   "Derived check failed to restore the earned rank and perks")
            cases[case]["after_explicit_derived_check"] = {"stats": w.stats(replacement), "perk_modifiers": w.perk_values(replacement),
                                                         "advancement_requests": w.award_requests}
    return cases


def historical_death_controls(variants, identity):
    archive = AUDIT / "old-world-acceptance"
    report = archive / "report.json"
    accepted = json.loads(report.read_text())
    death = accepted["death_respawn"]
    expect(death["actual_native_server_kill"] and death["actual_DeathScreen_Respawn_C2S"]
           and death["native_inventories_unchanged"], "Native check did not establish a real respawn")
    refs = {key: pin(checked(archive / relative, accepted["evidence_hashes"][relative]))
            for key, relative in (("before", death["before_snapshot"]), ("after", death["after_snapshot"]),
                                  ("respawn_input", "run-05-death/native-respawn-input.txt"),
                                  ("native_log", "run-05-death/native.log"))}
    before, after = [json.loads((ROOT / refs[k]["path"]).read_text()) for k in ("before", "after")]
    expect(before["uuid"] == after["uuid"] == identity and before["nativeConnection"] and after["nativeConnection"]
           and before["inventory"] == after["inventory"], "Historical native attribution drifted")
    known = {}
    for key, value in death["confirmed_missing_permanent_fields_after_respawn"].items():
        pattern = rf"(?:[{{,]){re.escape(key)}:(-?\d+)(b?)(?=[,}}])"
        [(raw, suffix)] = re.findall(pattern, before["forgeData"])
        expect(int(raw) == value and not re.search(pattern, after["forgeData"]), f"Native field drift: {key}")
        known[key] = NbtTag(1 if suffix == "b" else 3, int(raw))
    isolated = {}
    for label in ("distribution", "reviewed_two_class_overlay", "isolated_full_build"):
        w = Replay(variants[label])
        actor = w.actor(identity)
        w.data(actor).update(deepcopy(known))
        replacement = w.clone(actor, keep_everything=False)
        expect(len(w.data(replacement).keys() & known.keys()) == (len(known) if w.has_subscriber else 0),
               "Old native five-field loss disagrees with the scope-limited replay")
        recovered = w.stats(replacement)
        w.vm.run(DERIVED_RANK, None, [replacement])
        isolated[label] = {"after_clone": recovered, "manual_receipt_after_clone": GIVEN in w.data(replacement),
                           "derived_rank_perks": w.perk_values(replacement), "advancement_requests": w.award_requests}
    expect(isolated["reviewed_two_class_overlay"] == isolated["isolated_full_build"], "Native snapshot replay disagrees by artifact")
    return {"historical_native_evidence": refs, "earlier_native_game_case": pin(report),
            "fixture_uses_only_the_five_verified_lost_fields": {key: tag_record(tag) for key, tag in known.items()},
            "same_uuid": identity, "old_real_inventory_unchanged": True, "results": isolated}


def dimension_receipts(variants, frame):
    _, archive, identity = frame
    receipt_keys = {dimension: "dynasty_merit_evt_" + key for dimension, key in
                    (("dynasty:celestial_dynasty", "dim_celestial"), ("dynasty:underworld", "dim_underworld"))}
    results = {}
    for label, classes in variants.items():
        w = Replay(classes)
        actor = w.load(identity, archive)
        expect(w.stats(actor)["merit"] == 280 and not (w.data(actor).keys() & set(receipt_keys.values())),
               "Native archive must lack later dimension receipts")
        by_visit = []
        for dimension in receipt_keys:
            before = w.stats(actor)["merit"]
            w.travel(actor, dimension)
            expect(w.stats(actor)["merit"] == before, "Changed-dimension event paid visit before the server scan")
            w.scanned_dimension(actor)
            expect(w.stats(actor)["merit"] == before + 40 and w.data(actor)[receipt_keys[dimension]] == NbtTag(1, 1),
                   "First qualifying stationary scan did not confirm original dimension merit")
            w.scanned_dimension(actor)
            expect(w.stats(actor)["merit"] == before + 40, "Repeated visit scan granted money twice")
            by_visit.append({"dimension": dimension, "before": before, "merit_after_two_scans": w.stats(actor)["merit"]})
        w.travel(actor, "minecraft:overworld")
        saved = w.save(actor)
        replacement = w.clone(w.load(identity, saved), keep_everything=True)
        before_clone_revisit = w.stats(replacement)["merit"]
        for dimension in receipt_keys:
            w.travel(replacement, dimension, teleporter=True)
            w.scanned_dimension(replacement)
            w.scanned_dimension(replacement)
        merit = w.stats(replacement)["merit"]
        expect(merit == (360 if w.has_subscriber else 80),
               "Post-Clone dimension receipts granted or lost progress unexpectedly")
        results[label] = {"first_visits": by_visit, "merit_immediately_after_end_clone": before_clone_revisit,
                          "merit_after_two_revisits": merit,
                          "both_revisit_receipts_after": all(k in w.data(replacement) for k in receipt_keys.values()),
                          "advancement_requests": w.award_requests}
    return results


def neighboring_clone_handlers(variants, frame, native_proof):
    _, historical, identity = frame
    native = json.loads((ROOT / native_proof["historical_native_evidence"]["before"]["path"]).read_text())["forgeData"]
    expect("dynastyCod4:{crownGranted:1b}" in native and "dynasty_slot_milestones:{cod4_crown:1b}" in native
           and "DynastyArmyV1:{Soldiers:[]}" in native, "Historical independent progression flags changed")
    stable_nested = {"dynastyCod4": compound({"crownGranted": NbtTag(1, 1)}),
                     "dynasty_slot_milestones": compound({"cod4_crown": NbtTag(1, 1)})}
    transient = {"cod4Guide": compound(), "cod4WarmUntil": NbtTag(4, 300),
                 "cod4WarmDimension": NbtTag(8, "minecraft:overworld")}
    neighbors = (RECONCILE_COPY, SECRET_COPY, MILESTONE_COPY, SCHOOL_COPY, ARMY_COPY, GUIDANCE_RESET)
    receipt = {}
    for label in ("distribution", "isolated_full_build"):
        for order in ("before_whole_copy", "after_whole_copy"):
            for missing_slot in (False, True):
                w = Replay(variants[label])
                migration = (MIGRATE,) if w.has_subscriber else ()
                if order == "before_whole_copy":
                    w.listeners = (*migration, MILESTONE_COPY, RECONCILE_COPY, SECRET_COPY, *neighbors[3:])
                else:
                    w.listeners = (*neighbors, *migration)
                player = w.load(identity, historical)
                contents = deepcopy(stable_nested)
                if missing_slot:
                    del contents["dynasty_slot_milestones"]
                w.data(player)[NESTED] = compound(contents)
                w.data(player)["DynastyArmyV1"] = compound({"Soldiers": NbtTag(9, [])})
                w.data(player)["cod3_progress_8"] = compound({"fixture_step": NbtTag(3, 1)})
                w.data(player)["dynastySchoolProgression"] = compound({"fixture_school": NbtTag(3, 2)})
                w.data(player).update(deepcopy(transient))
                before = deepcopy(w.data(player))
                replacement = w.clone(player, keep_everything=False, target_defaults=transient)
                output = w.data(replacement)
                nested = output[NESTED].value
                expect(not (set(transient) & output.keys()) and nested["dynastyCod4"] == stable_nested["dynastyCod4"]
                       and nested["dynasty_slot_milestones"] == (compound() if missing_slot else stable_nested["dynasty_slot_milestones"]),
                       "Configured order lost a permanent crown receipt or preserved a transient effect")
                expect(all(output[key] == before[key] and output[key] is not w.data(player)[key]
                           for key in ("DynastyArmyV1", "cod3_progress_8", "dynastySchoolProgression")),
                       "An independently owned state failed to survive its dedicated handler")
                changes = sorted(key for key in before if before[key] != w.data(player)[key])
                expected = [NESTED] if missing_slot and order == "before_whole_copy" else []
                expect(changes == expected, "Unexpected mutation while native PlayerPersisted was shared")
                key = f"{label}_{order}_{'slot_missing' if missing_slot else 'crown_present'}"
                receipt[key] = {"order": [listener.owner for listener in w.listeners],
                                "source_content_changes": changes, "stats_after_clone": w.stats(replacement),
                                "target_root_keys": sorted(output), "target_nested": tag_record(output[NESTED]),
                                "source_nested_after": tag_record(w.data(player)[NESTED])}
    return receipt


def input_classes():
    stable_owners = {EVENTS, MANUAL, STATS, PERKS, ADVANCEMENTS, MERIT, SLOTS, SCHOOL, ARMY, SECRET, GUIDANCE, SUPPLIES}
    classes, binding = inputs(stable_owners, NATIVE)
    build_path = checked(AUDIT / RELEASE_BUILD, RELEASE_BUILD_SHA)
    reviewed = json.loads(build_path.read_text())
    decoder = read_decoder(PARSER)
    rebuild = reviewed["builds"]["verified_isolated_build"]["jar"]
    build_jar = checked(ROOT / rebuild["path"], rebuild["sha256"])
    defaults = reviewed["builds"]["default_build"]
    default_jar = checked(ROOT / defaults["path"], defaults["sha256"])
    expect(all(row["dynasty_jar_sha256"] == defaults["sha256"] for row in binding["carriers"]
               if row["role"] == "release_carrier"), "Default core is no longer the packaged core")
    for source in reviewed["source_history"]["sources"]:
        raw = git("show", f"{SCOPE_HEAD}:{source['path']}")
        expect(body_hash(raw) == source["sha256"] == body_hash((ROOT / source["path"]).read_bytes()),
               f"Formal source drift: {source['path']}")
    checked(LOOKUP, "80cbe838218e676bea1c34ff048c7bfa2b8c2eddcba1824c30c6ffc44afd54e6")
    with ZipFile(LOOKUP) as candidate, ZipFile(build_jar) as fresh, ZipFile(default_jar) as default, ZipFile(SHARED) as stage:
        absent = all(owner + ".class" not in archive.namelist() for owner in HANDLERS for archive in (default, stage))
        expect(absent, "The current release or staging now contains a migration subscriber")
        overlay = {entry: body_hash(candidate.read(entry)) for entry in candidate.namelist()}
        expect(overlay == MIGRATION, "Wrong reviewed migration pair")
        rebuilt = jar_contents(fresh, decoder)
        expect(rebuilt["subscribers"] == rebuild["subscribers"], "Retained Gradle migration classes changed")
        for owner in stable_owners:
            expect(body_hash(fresh.read(owner + ".class")) == binding["shared_executed_class_sha256"][owner],
                   f"Offline full candidate has a different adjoining owner: {owner}")
        content_hashes = {}
        content_classes = {}
        copy_signatures = {}
        for label, archive in (("distribution", default), ("project_staging", stage), ("isolated_full_build", fresh)):
            raw = archive.read(CONTENT + ".class")
            content_hashes[label] = body_hash(raw)
            content_classes[label] = CompiledClass.read(decoder, raw)
            [copy] = [m for m in content_classes[label].scope["methods"] if m["name"] == RECONCILE_COPY.name]
            copy_signatures[label] = method_signature(copy, content_classes[label])
        expect(all(signature == copy_signatures["distribution"] for signature in copy_signatures.values()),
               "ContentProgress Clone bytecode semantics differ")
        comparison = {
            "distribution": classes | {CONTENT: content_classes["distribution"]},
            "project_staging": classes | {CONTENT: content_classes["project_staging"]},
            "reviewed_two_class_overlay": classes | {CONTENT: content_classes["distribution"],
                                                     LEGACY: CompiledClass.read(decoder, candidate.read(LEGACY + ".class"))},
            "isolated_full_build": classes | {CONTENT: content_classes["isolated_full_build"],
                                              LEGACY: CompiledClass.read(decoder, fresh.read(LEGACY + ".class"))},
        }
    binding.update(build_receipt=pin(build_path), source_revision=SCOPE_HEAD,
                   official_source_entries=reviewed["source_history"]["sources"], overlay=pin(LOOKUP),
                   isolated_rebuilt_core=pin(build_jar), candidate_subscribers=rebuilt["subscribers"],
                   content_progress_class_sha256=content_hashes, normalized_content_clone_body_matches=True,
                   original_carriers_member_absence=[row["path"] for row in reviewed["carriers"]])
    expect(all(rebuild["subscribers"][owner]["subscribe_annotation"] for owner in HANDLERS), "Missing retained annotations")
    return comparison, binding


def main():
    variants, binding = input_classes()
    frames = archive_frames()
    progress = GATE / "research-progress.json"
    gate = json.loads(progress.read_text())
    expect(gate["target"] == gate["accepted_unique_implementations"] == 1000
           and gate["production_change_gate_met"] and gate["ledger_sha256"] == LEDGER_SHA,
           "Formal migration basis changed")
    ledger = checked(GATE / "reviewed.jsonl", LEDGER_SHA)
    matrix = {}
    for label, classes in variants.items():
        matrix[label] = {image + "_" + mode: historical_case(classes, frame, keep_everything=keep)
                         for image, frame in frames.items()
                         for mode, keep in (("death", False), ("end_return", True))}
    expect(matrix["reviewed_two_class_overlay"] == matrix["isolated_full_build"], "Candidate classpaths disagree")
    expect(matrix["distribution"] == matrix["project_staging"], "Installed project and packed release disagree")
    key = "last_snapshot_death"
    reverse = historical_case(variants["isolated_full_build"], frames["last_snapshot"], False, order="after_content")
    expect(reverse == matrix["isolated_full_build"][key], "Relative order with the existing whole-container copy matters")
    full = historical_case(variants["isolated_full_build"], frames["last_snapshot"], False, has_space=False)
    cross_version = {label: version_controls(variants[label], frames["last_snapshot"])
                     for label in ("reviewed_two_class_overlay", "isolated_full_build")}
    expect(cross_version["reviewed_two_class_overlay"] == cross_version["isolated_full_build"],
           "Missing-field results differ between previously reviewed and officially rebuilt candidate")
    dimensions = dimension_receipts(variants, frames["last_snapshot"])
    old_death = historical_death_controls(variants, frames["last_snapshot"][2])
    payload = {"input_binding": binding, "matrix": matrix, "existing_content_clone_orders_equivalent": True,
               "migration_research": {"progress": pin(progress), "ledger": pin(ledger), "accepted_unique": 1000},
               "manual_full_inventory_fallback": full["manual_deliveries"],
               "field_version_controls_at_native_event_boundary": cross_version["isolated_full_build"],
               "real_historical_respawn_fixture_crosscheck": old_death,
               "six_neighboring_clone_handlers_in_two_orders": neighboring_clone_handlers(variants, frames["last_snapshot"], old_death),
               "dimension_scan_and_per_destination_merit_receipts": dimensions,
               "limits": ["Released client-command death/End branch, player-list/login, restoreFrom, ordinary travel and Entity ForgeData slices "
                          "plus the native Forge event factory, constructors and getters. The event bus, player objects, slots, item registry, travel "
                          "destination, inventory and delivery acceptance are controlled. No packet, client, real inventory "
                          "transfer or whole-server event order.",
                          "Dispatches the relevant official Clone handler plus ContentProgress and the login handbook consumer. "
                          "Travel lineage posts the original UUID on the same object. Separately enters the already-due "
                          "server dimension-scan slice. The Java string-switch landing choices, attached trinket list "
                          "and advancement storage are supplied; the one-per-dimension mark and merit write are executed.",
                          "Both saved frames belong to the same original player. No alternate player assigned to this world."],
               "game_starts": 0, "production_writes": 0}
    print(json.dumps(payload, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
