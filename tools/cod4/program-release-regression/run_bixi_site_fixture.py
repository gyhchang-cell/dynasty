"""Replay packaged Bixi placement admission and legacy marker/piece reads."""

import json
from functools import cache
from uuid import UUID

from deadline_loot_inputs import expect, inputs
from release_program import OPCODES, Evaluator, Method, Object
from run_fixture import Cursor


BLUEPRINT = "com/dynasty/blueprint/"
SPAWNS = BLUEPRINT + "BlueprintSpawns"
STATE = BLUEPRINT + "BlueprintSpawnState"
MARKER = STATE + "$Marker"
MOB = BLUEPRINT + "TemplateMob"
PIECE = "com/dynasty/structure/TombPiece"
PIECE_PARENT = "com/dynasty/structure/DynastyStructurePiece"
LEVEL = "net/minecraft/server/level/ServerLevel"
SERVER = "net/minecraft/server/MinecraftServer"
REGISTRY_ACCESS = "net/minecraft/core/RegistryAccess"
TICK_EVENT = "net/minecraftforge/event/TickEvent"
POS = "net/minecraft/core/BlockPos"
MUTABLE_POS = POS + "$MutableBlockPos"
TAG = "net/minecraft/nbt/CompoundTag"
LIST_TAG = "net/minecraft/nbt/ListTag"
TYPE = "net/minecraft/world/entity/EntityType"
AABB = "net/minecraft/world/phys/AABB"
REGISTRY_OBJECT = "net/minecraftforge/registries/RegistryObject"
RESOURCE_KEY = "net/minecraft/resources/ResourceKey"
RESOURCE = "net/minecraft/resources/ResourceLocation"
DIFFICULTY = "net/minecraft/world/Difficulty"
RULES = "net/minecraft/world/level/GameRules"
WORLD_TICK = 1000
MEMBER = UUID(int=21)
NEW_MEMBER = UUID(int=22)
KEY = "dynasty:imperial_tomb@0:bixi"
SPAWN = Method(SPAWNS, "spawnBixi", f"(L{LEVEL};Ljava/lang/String;L{POS};L{POS};)Z")
LOAD = Method(STATE, "load", f"(L{TAG};)L{STATE};")
DEATH = Method(STATE, "memberDied", "(Ljava/util/UUID;J)V")
TICK = Method(SPAWNS, "tick", f"(L{TICK_EVENT}$LevelTickEvent;)V")
RELEASE = Method(SPAWNS, "releaseMember", f"(L{LEVEL};Ljava/util/UUID;)V")
TICK_SCAN_START = 94
PIECE_CTOR = Method(PIECE, "<init>", "(Lnet/minecraft/world/level/levelgen/structure/pieces/StructurePieceType;"
                    f"L{TAG};)V")
OFFSET = Method(PIECE, "bixiPosition", f"()L{POS};")


class SiteEvaluator(Evaluator):
    @cache
    def program(self, method):
        if method == TICK:
            # Only decode the pinned dispatcher prefix. The later player walk uses arrays.
            return {row["offset"]: (
                OPCODES[row["op"]] if row["op"] in OPCODES else int(row["op"][3:], 16),
                bytes.fromhex(row["operands_hex"]), row.get("constant"),
            ) for row in self.classes[SPAWNS].method_body(method) if row["offset"] < TICK_SCAN_START}
        # Fixture coordinates and ticks use exact, bounded integers.
        integral_arithmetic = {0x64: 0x65, 0x61: 0x60}
        return {pc: (integral_arithmetic.get(op, op), raw, ref)
                for pc, (op, raw, ref) in super().program(method).items()}


class SiteWorld:
    def __init__(self, classes, *, dimension="minecraft:overworld", peaceful=False,
                 gamerule=True, loaded=True, admitted=True):
        self.vm = SiteEvaluator(classes, self)
        self.overworld = Object(RESOURCE_KEY, {"path": "minecraft:overworld"})
        self.dimension = self.overworld if dimension == "minecraft:overworld" else Object(RESOURCE_KEY, {"path": dimension})
        self.peaceful = Object(DIFFICULTY)
        self.difficulty = self.peaceful if peaceful else Object(DIFFICULTY)
        self.rules = gamerule
        self.loaded = loaded
        self.admitted = admitted
        self.tick = WORLD_TICK
        self.world = Object(LEVEL)
        self.end_phase = Object(TICK_EVENT + "$Phase")
        self.overworld_site = self
        self.registry_reads = 0
        self.types = {}
        self.data = self.vm.invoke(LOAD, None, [{}])
        self.storage_lookups = 0
        self.creations = 0
        self.add_calls = 0
        self.dirty = 0

    @staticmethod
    def evaluate(method):
        return (method in (PIECE_CTOR, OFFSET) or method.owner == MARKER and method.name == "<init>"
                or method.owner == STATE and method.name in ("<init>", "load", "memberDied")
                or method.owner == SPAWNS and method.name in (
                    "spawnBixi", "spawnAuthoredGroup", "underworld", "releaseMember"))

    @staticmethod
    def new(owner):
        if owner == "java/util/LinkedHashSet":
            return set()
        if owner == "java/util/LinkedHashMap":
            return {}
        return Object(owner)

    @staticmethod
    def instance_of(value, owner):
        if owner in (TAG, "net/minecraft/nbt/Tag"):
            return isinstance(value, dict)
        return isinstance(value, Object) and value.type_name == owner

    def static(self, owner, name, descriptor):
        if (owner, name) == ("net/minecraft/world/level/Level", "f_46428_"):
            return self.overworld
        if (owner, name) == (TICK_EVENT + "$Phase", "END"):
            return self.end_phase
        if owner == DIFFICULTY:
            return self.peaceful
        if owner == BLUEPRINT + "BlueprintEntities":
            return self.types.setdefault(name, Object(TYPE, {"token": name}))
        return name

    def invoke(self, method, receiver, args):
        owner, name = method.owner, method.name
        if name == "<init>" and owner in (PIECE_PARENT, "java/lang/Object", "java/util/LinkedHashMap",
                                        "java/util/LinkedHashSet", "net/minecraft/world/level/saveddata/SavedData", AABB):
            return None
        if owner == TAG:
            return self.compound(name, receiver, args)
        if owner in (LIST_TAG, "java/util/Collection") and name == "iterator":
            return Cursor(receiver)
        if owner == "java/util/Iterator":
            return {"hasNext": receiver.has_next, "next": receiver.take}[name]()
        if owner == "java/util/Map":
            if name == "put":
                key, value = args
                old = receiver.get(key)
                receiver[key] = value
                return old
            if name == "get":
                return receiver.get(args[0])
            if name == "values":
                return list(receiver.values())
        if owner == "java/util/Set":
            if name == "isEmpty":
                return not receiver
            present = args[0] in receiver
            if name == "add":
                receiver.add(args[0])
                return not present
            if name == "remove":
                receiver.discard(args[0])
                return present
        if owner == "java/util/List":
            if name == "of":
                return list(args)
            if name == "get":
                return receiver[args[0]]
            if name == "size":
                return len(receiver)
            if name == "isEmpty":
                return not receiver
        if owner == "java/lang/Math":
            return {"min": min, "max": max}[name](*args)
        if owner == LEVEL:
            if name == "m_7654_":
                return Object(SERVER)
            if name == "m_9598_":
                self.registry_reads += 1
                return Object(REGISTRY_ACCESS)
            if name == "m_46467_" and receiver is self.overworld_site.world:
                return self.overworld_site.tick
            return self.level(name, args)
        if (owner, name) == (REGISTRY_ACCESS, "m_175515_"):
            return Object("net/minecraft/core/Registry")
        if (owner, name) == (SERVER, "m_129783_"):
            return self.overworld_site.world
        if owner == POS:
            if name == "m_122022_":
                return Object(POS, {"xyz": (0, 16, 0), "packed": args[0]})
            if name == "m_123331_":
                return sum((a - b) ** 2 for a, b in zip(receiver.fields["xyz"], args[0].fields["xyz"], strict=True))
            if name in ("m_123341_", "m_123342_", "m_123343_"):
                return receiver.fields["xyz"][int(name[-2]) - 1]
        if owner in (POS, MUTABLE_POS) and name == "m_7949_":
            return Object(POS, receiver.fields.copy())
        if owner == PIECE and name == "m_163582_":
            return Object(MUTABLE_POS, {"xyz": tuple(args)})
        if owner == AABB and name == "m_82400_":
            return receiver
        if (owner, name) == (REGISTRY_OBJECT, "get"):
            return receiver
        if (owner, name) == (RESOURCE_KEY, "m_135782_"):
            return receiver.fields["path"]
        if (owner, name) == (RESOURCE, "toString"):
            return receiver
        if (owner, name) == ("java/lang/String", "equals"):
            return receiver == args[0]
        if (owner, name) == (TYPE, "m_20615_"):
            self.creations += 1
            return Object(MOB, {"uuid": NEW_MEMBER})
        if (owner, name) == (SPAWNS, "authoredSpace"):
            return True
        if (owner, name) == (RULES, "m_46207_"):
            return self.rules
        if (owner, name) == (STATE, "get"):
            self.storage_lookups += 1
            return self.overworld_site.data if args[0] is self.overworld_site.world else self.data
        if (owner, name) == (STATE, "m_77762_"):
            self.dirty += 1
            return None
        if owner == MOB:
            if name == "m_20148_":
                return receiver.fields["uuid"]
            if name == "bindEncounter":
                receiver.fields["key"] = args[0]
            elif name == "m_6518_":
                expect(args[2] == "STRUCTURE", "Placement no longer declares STRUCTURE birth")
            elif name not in ("m_7678_", "m_21530_"):
                raise ValueError(f"Unexpected Bixi entity call: {method}")
            return None
        raise ValueError(f"Unknown Bixi fixture operation: {method}")

    def level(self, name, args):
        if name == "m_7967_":
            self.add_calls += 1
            expect(args[0].fields["key"].endswith(":bixi"), "Admission lost authored marker")
            return self.admitted
        return {
            "m_141937_": -64, "m_151558_": 320, "m_46472_": self.dimension,
            "m_46791_": self.difficulty, "m_46469_": Object(RULES),
            "m_46467_": self.tick, "m_46805_": self.loaded, "m_6443_": [], "m_6436_": None,
        }[name]

    @staticmethod
    def compound(name, receiver, args):
        key = args[0]
        if name == "m_128403_":
            return isinstance(receiver.get(key), UUID)
        default = {"m_128437_": [], "m_128461_": "", "m_128451_": 0, "m_128454_": 0,
                   "m_128471_": False, "m_128342_": None}[name]
        return receiver.get(key, default)

    def load_marker(self, **overrides):
        fields = {"Key": KEY, "Centre": 0, "Produced": 1, "NextSpawn": 0, "Members": [{"Id": MEMBER}]}
        self.data = self.vm.invoke(LOAD, None, [{"Markers": [fields | overrides]}])

    def spawn(self, key=KEY):
        pos = Object(POS, {"xyz": (0, 16, 0)})
        player = Object(POS, {"xyz": (8, 16, 0)})
        return bool(self.vm.invoke(SPAWN, None, [self.world, key, pos, player]))

    def counts(self):
        return {"storage_lookups": self.storage_lookups, "new_entities": self.creations,
                "world_admissions_attempted": self.add_calls, "dirty_calls": self.dirty,
                "keys": list(self.data.fields["markers"])}


def dispatcher_cases(classes):
    for case, options, phase, tick, expected in (
        ("overworld_end_due", {}, "END", 1000, 1),
        ("celestial_end_due", {"dimension": "dynasty:celestial_dynasty"}, "END", 1000, 0),
        ("underworld_shared_scanner_end_due", {"dimension": "dynasty:underworld"}, "END", 1000, 1),
        ("overworld_start", {}, "START", 1000, 0),
        ("overworld_end_not_due", {}, "END", 1001, 0),
        ("overworld_end_peaceful", {"peaceful": True}, "END", 1000, 0),
        ("overworld_end_spawning_disabled", {"gamerule": False}, "END", 1000, 0),
    ):
        w = SiteWorld(classes, **options)
        w.tick = tick
        actor = w.end_phase if phase == "END" else Object(TICK_EVENT + "$Phase")
        event = Object(TICK_EVENT + "$LevelTickEvent", {"phase": actor, "level": w.world})
        # Stop after looking up the structure registry, before walking player/site lists.
        w.vm.execute(TICK, {0: event}, 0, stop_before=TICK_SCAN_START)
        expect(w.registry_reads == expected and not w.storage_lookups, f"Dispatcher changed: {case}")
        yield {"case": case, "registry_reads": w.registry_reads}


def release_owner_case(classes):
    main = SiteWorld(classes)
    main.tick = 1600
    main.load_marker()
    celestial = SiteWorld(classes, dimension="dynasty:celestial_dynasty")
    celestial.tick = 1900
    celestial.load_marker()
    celestial.overworld_site = main
    celestial.vm.invoke(RELEASE, None, [celestial.world, MEMBER])
    owner = main.data.fields["markers"][KEY].fields
    local = celestial.data.fields["markers"][KEY].fields
    expect(not owner["members"] and owner["nextSpawn"] == 13600 and local["members"] == {MEMBER}
           and local["nextSpawn"] == 0 and celestial.dirty == 1,
           "Cross-dimension release stopped targeting the Overworld state and clock")
    return {"death_dimension": "dynasty:celestial_dynasty", "released_from": "minecraft:overworld",
            "overworld_clock": main.tick, "celestial_clock": celestial.tick,
            "overworld_respawn_at": owner["nextSpawn"], "celestial_member_retained": True}


def runs(classes):
    for case, options, expected, lookups, added in (
        ("overworld_authored_positive", {}, True, 1, 1),
        ("celestial_authored_rejected_before_ledger", {"dimension": "dynasty:celestial_dynasty"}, False, 0, 0),
        ("underworld_bixi_not_palanquin_exception", {"dimension": "dynasty:underworld"}, False, 0, 0),
        ("peaceful", {"peaceful": True}, False, 0, 0),
        ("gamerule_off", {"gamerule": False}, False, 0, 0),
        ("authored_pad_unloaded", {"loaded": False}, False, 1, 0),
        ("entity_admission_refused", {"admitted": False}, False, 1, 1),
    ):
        w = SiteWorld(classes, **options)
        found = w.spawn()
        expect(found == expected and w.storage_lookups == lookups and w.add_calls == added
               and w.counts()["keys"] == ([KEY] if expected else []), f"Bixi admission changed: {case}")
        yield {"case": case, "registered": found, **w.counts()}
    w = SiteWorld(classes)
    w.load_marker()
    expect(not w.spawn() and not w.creations, "Absent loaded entity consumed a saved UUID")
    expect(not w.spawn() and not w.dirty, "Duplicate tick changed existing marker")
    w.vm.invoke(DEATH, w.data, [MEMBER, WORLD_TICK])
    w.tick = WORLD_TICK + 11999
    expect(not w.spawn(), "Bixi respawned before persisted cooldown")
    w.tick += 1
    expect(w.spawn(), "Bixi did not re-admit at cooldown with no saved members")
    yield {"case": "saved_member_preserved_unloaded_until_death_then_12000_tick_cooldown",
           "register_tick": w.tick, **w.counts()}

    cleared = SiteWorld(classes)
    cleared.load_marker(Cleared=True, Members=[])
    expect(not cleared.spawn() and not cleared.creations, "Old cleared marker re-opened")
    yield {"case": "saved_cleared_site_stays_closed", **cleared.counts()}

    changed = SiteWorld(classes)
    changed.load_marker()
    expect(changed.spawn("dynasty:legacy_imperial_tomb@0:bixi") and len(changed.counts()["keys"]) == 2,
           "Changed key control did not bypass the previous per-key saved member")
    yield {"case": "simulated_site_key_change_is_a_new_admission", **changed.counts()}


def old_piece_cases(classes):
    w = SiteWorld(classes)
    result = []
    for layout, distance in ((None, 24), (1, 24), (2, 20), (3, 20)):
        saved = {} if layout is None else {"DynastyTombLayout": layout}
        piece = w.vm.new(PIECE)
        w.vm.invoke(PIECE_CTOR, piece, [Object("fixture/PieceType"), saved])
        pos = w.vm.invoke(OFFSET, piece, []).fields["xyz"]
        expect(pos == (20, 1, distance), f"Legacy Bixi layout changed: {layout}")
        result.append({"saved_layout": layout, "local_pad": pos})
    return result


def main():
    classes, binding = inputs({SPAWNS, STATE, MARKER, PIECE}, {})
    print(json.dumps({
        "scope": "COD1 #27 authored spawn dimension, saved marker and TombPiece compatibility",
        "binding": binding, "dispatcher_prefix": list(dispatcher_cases(classes)),
        "spawn": list(runs(classes)), "legacy_piece": old_piece_cases(classes),
        "release_member": release_owner_case(classes),
        "limits": [
            "Actual selected bytecode runs using in-memory world/ledger inputs. The fixture injects a valid authored pad.",
            "StructureStart search, world coordinate transform, living entity geometry and Forge join listeners are "
            "outside this replay. No actual save is read or written.",
            "The changed-key control calls the placement helper, not the legacy structure branch. "
            "It demonstrates why changing IDs requires migration, not that the legacy feature now spawns Bixi.",
        ],
        "java_starts": 0, "worlds_opened": 0, "production_writes": 0,
    }, indent=2))


if __name__ == "__main__":
    main()
