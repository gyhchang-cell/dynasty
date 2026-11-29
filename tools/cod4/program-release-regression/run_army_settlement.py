"""Replay released army loot settlement with modeled storage and Forge toss outcomes."""

import argparse
from functools import cache
from hashlib import sha256
from io import BytesIO
import json
from uuid import UUID
from zipfile import ZipFile

from release_program import CompiledClass, Method, Object, OPCODES, read_decoder
from release_scalar import ScalarEvaluator
from run_fixture import AUDIT, MC, PARSER, ROOT, SERVER_LEVEL, SERVER_PLAYER, Cursor, pin, release_jar
from run_gift_forge_toss import FORGE_HOOKS, FORGE_SOURCE, PINNED_NATIVE, PLAYER_TOSS, ITEM_ENTITY, ForgeToss
from run_mercury_reload import RoomTags


ARMY = "com/dynasty/army/ArmyEncounters"
ROSTER = "com/dynasty/army/ArmyRoster"
SERVER = MC + "server/MinecraftServer"
COMPOUND = MC + "nbt/CompoundTag"
NBT_LIST = MC + "nbt/ListTag"
LIVING = MC + "world/entity/LivingEntity"
STACK = MC + "world/item/ItemStack"
INVENTORY = MC + "world/entity/player/Inventory"
ENTITY_TYPE = MC + "world/entity/EntityType"
LOCATION = MC + "resources/ResourceLocation"
POSITION = MC + "core/BlockPos"
VEC = MC + "world/phys/Vec3"
AABB = MC + "world/phys/AABB"
ADV_MANAGER = MC + "server/ServerAdvancementManager"
ADVANCEMENTS = MC + "server/PlayerAdvancements"
REGISTRY = "net/minecraftforge/registries/IForgeRegistry"
DROPS = "net/minecraftforge/event/entity/living/LivingDropsEvent"
SETTLE = Method(ARMY, "settleOutcome", f"(L{SERVER_PLAYER};)V")
LOOT = Method(ARMY, "loot", f"(L{DROPS};)V")
ACTIVE_METHODS = {"loot", "deliver", "settleOutcome", "finish", "inside", "active"}
ARRAYS = "fixture/Arrays"
VICTIM_ID = UUID(int=1)
COMMANDER_ID = UUID(int=2)
ENCOUNTER_ID = UUID(int=3)
ARMY_SHA = "ed1e9bfc0b01f2dab7075e7248b0d2bec11996fd7b13537ae732ef9429143d7a"
REWARD_STACK = "dynasty:rebel_head"


class SettlementEvaluator(ScalarEvaluator):
    @cache
    def program(self, method):
        if (method.owner, method.name) != (ARMY, "finish"):
            return super().program(method)
        arrays = {
            0x32: "get / ([Ljava/lang/Object;I)Ljava/lang/Object;",
            0x53: "set / ([Ljava/lang/Object;ILjava/lang/Object;)V",
            0xBD: "new / (I)[Ljava/lang/Object;",
            0xBE: "len / ([Ljava/lang/Object;)I",
        }
        opcodes = OPCODES | {"anewarray": 0xBD}
        instructions = {}
        for row in self.classes[ARMY].method_body(method):
            name = row["op"]
            op = opcodes[name] if name in opcodes else int(name[3:], 16)
            raw = bytes.fromhex(row["operands_hex"])
            ref = row.get("constant")
            instructions[row["offset"]] = (0xB8, raw, f"{ARRAYS} / {arrays[op]}") if op in arrays else (op, raw, ref)
        return instructions

    def invoke(self, method, receiver, values):
        if method.owner != ARRAYS:
            return super().invoke(method, receiver, values)
        if method.name == "new":
            return [None] * values[0]
        if method.name == "get":
            return values[0][values[1]]
        if method.name == "set":
            values[0][values[1]] = values[2]
            return None
        if method.name == "len":
            return len(values[0])
        raise ValueError(f"Unhandled array operation {method}")


class ArmyWorld(ForgeToss):
    """Reuse the Forge toss bridge while exercising the separate released army callback."""

    def __init__(self, classes, capacity, cancelled, added, won, commander_alive):
        super().__init__(cancelled, added, reenter=False)
        self.world.type_name = SERVER_LEVEL
        self.player.fields["f_8924_"] = Object(SERVER)
        self.room = {"Phase": "ACTIVE", "Id": ENCOUNTER_ID, "Stage": 0, "BossDefeated": won}
        self.roster_row = {"State": "DEPLOYED", "Health": 420, "Entity": UUID(int=4)}
        self.capacity = capacity
        self.commander_alive = commander_alive
        self.army_calls = []
        self.inventory_items = []
        self.toss_counts = []
        self.drop_locations = []
        self.location = "arena"
        self.vm = SettlementEvaluator(classes, self)

    @staticmethod
    def evaluate(method):
        return (method.owner == ARMY and method.name in ACTIVE_METHODS
                or method == PLAYER_TOSS or method.owner == FORGE_HOOKS)

    def static(self, owner, name, descriptor):
        if (owner, name) == (ARMY, "BOSSES"):
            return ["rebel_general"]  # Stage 0 only.
        return super().static(owner, name, descriptor)

    def new(self, owner):
        return {} if owner == COMPOUND else super().new(owner)

    def instance_of(self, value, owner):
        if owner in {COMPOUND, MC + "nbt/Tag"}:
            return isinstance(value, dict)
        return super().instance_of(value, owner)

    def invoke(self, method, receiver, args):
        owner, name = method.owner, method.name
        if owner == ARMY:
            return self.army_call(name, args)
        if owner == ROSTER:
            if name == "soldiers":
                return [self.roster_row]
            if name in {"recallNow", "changed"}:
                return 0 if name == "recallNow" else None
        if owner == COMPOUND:
            return self.nbt(name, receiver, args)
        if owner in {NBT_LIST, "java/util/List", "java/util/Collection"}:
            if name == "iterator":
                return Cursor(receiver)
            if name == "size":
                return len(receiver)
            if name == "isEmpty":
                return not receiver
            if name == "add":
                receiver.append(args[0])
                return True
            if name == "clear":
                receiver.clear()
                return None
        if owner == "java/util/Iterator":
            return {"hasNext": receiver.has_next, "next": receiver.take}[name]()
        if owner == "java/util/UUID":
            return str(receiver) if name == "toString" else receiver == args[0]
        if (owner, name) == ("java/lang/String", "equals"):
            return receiver == args[0]
        if owner == DROPS:
            return receiver.fields[{"getEntity": "victim", "getDrops": "drops"}[name]]
        if owner == LIVING:
            return {"m_20148_": receiver.fields["uuid"], "getPersistentData": receiver.fields["nbt"],
                    "m_9236_": self.world}[name]
        if (owner, name) == (ITEM_ENTITY, "m_32055_"):
            return receiver.fields["stack"]
        if owner == STACK:
            return self.stack_call(name, receiver, args)
        if owner == SERVER_PLAYER:
            if name == "m_150109_":
                return self
            if name == "m_36176_":
                stack, random_toss = args
                if random_toss:
                    raise ValueError("Release unexpectedly requests a random toss")
                self.toss_counts.append(stack.fields["count"])
                return self.vm.invoke(PLAYER_TOSS, self.player, args)
            if name == "m_6084_":
                return self.commander_alive
            if name == "m_8960_":
                return Object(ADVANCEMENTS)
        if (owner, name) == (INVENTORY, "m_36054_"):
            return self.insert(args[0])
        if (owner, name) == (MC + "world/level/Level", "addFreshEntity") and self.add_result:
            self.drop_locations.append(self.location)
        if (owner, name) in {(AABB, "<init>"), (POSITION, "m_122022_"), (VEC, "m_82512_")}:
            return None
        if (owner, name) == (AABB, "m_82400_"):
            return receiver
        if (owner, name) == (SERVER_LEVEL, "m_6443_"):
            return []  # Model an arena with no remaining tagged mobs.
        if owner == SERVER:
            if name == "m_129880_":
                return self.world
            if name == "m_129889_":
                return Object(ADV_MANAGER)
        if (owner, name) == (LOCATION, "<init>"):
            receiver.fields["path"] = args[1]
            return None
        if (owner, name) == (REGISTRY, "getValue"):
            return Object(ENTITY_TYPE)
        if (owner, name) == (ADV_MANAGER, "m_136041_"):
            return args[0] if args[0].fields["path"].startswith("army_clear_") else None
        if (owner, name) == (ADVANCEMENTS, "m_135988_"):
            self.army_calls.append("award:" + args[0].fields["path"])
            return True
        if (owner, name) in {("com/dynasty/DynastyBossCombat", "grantFirstKill"),
                             ("com/dynasty/DynastyWorldEvents", "creditKill")}:
            self.army_calls.append(name)
            return None
        return super().invoke(method, receiver, args)

    def army_call(self, name, args):
        if name == "session":
            return self.room
        if name == "commander":
            return self.player if args[1] == COMMANDER_ID else None
        if name == "troops":
            return []
        if name == "message":
            return None
        if name == "evacuate":
            self.army_calls.append("evacuate_called")
            if self.commander_alive:
                self.location = "return"
            return None
        raise ValueError(f"Unhandled army fixture method {name}")

    @staticmethod
    def nbt(name, tag, args):
        if name == "m_128403_":
            return isinstance(tag.get(args[0]), UUID)
        if name == "m_128342_":
            return tag[args[0]]
        if name == "m_128350_":
            tag[args[0]] = args[1]
            return None
        if name == "m_128473_":
            tag.pop(args[0], None)
            return None
        return RoomTags.compound(name, tag, args)

    @staticmethod
    def stack_call(name, stack, args):
        if name == "m_41712_":
            return Object(STACK, dict(args[0]))
        if name == "m_41777_":
            return Object(STACK, dict(stack.fields))
        if name == "m_41739_":
            args[0].update(stack.fields)
            return args[0]
        raise ValueError(f"Unhandled army stack method {name}")

    def insert(self, stack):
        count = stack.fields["count"]
        accepted = min(count, self.capacity)
        self.inventory_items.extend([stack.fields["id"]] * accepted)
        self.capacity -= accepted
        stack.fields["count"] -= accepted
        # The pinned vanilla loop returns false after its final zero-progress
        # attempt when a survival stack still has an uninserted remainder.
        return stack.fields["count"] == 0

    def death_drops(self, victim_id=VICTIM_ID):
        victim = Object(LIVING, {"uuid": victim_id, "nbt": {"ArmyCommander": COMMANDER_ID, "ArmyEncounter": ENCOUNTER_ID}})
        item = Object(ITEM_ENTITY, {"stack": Object(STACK, {"id": REWARD_STACK, "count": 2})})
        event = Object(DROPS, {"victim": victim, "drops": [item]})
        self.vm.invoke(LOOT, None, [event])
        return not event.fields["drops"]

    def snapshot(self):
        return {
            "phase": self.room["Phase"], "bank": list(self.room.get("Loot", [])), "roster": self.roster_row["State"],
            "inventory_count": self.inventory_items.count(REWARD_STACK), "drop_locations": list(self.drop_locations),
            "toss_counts": list(self.toss_counts),
            "toss_bridge": list(self.trace), "army_calls": list(self.army_calls),
            "loot_receipts": dict(self.room.get("LootReceipts", {})), "player_location": self.location,
        }


def run_cases(classes):
    specs = (
        ("victory_returns_banked_loot", 2, False, True, True, True, 2, [], "PASS"),
        ("full_survival_inventory_places_loot_in_arena_before_return", 0, False, True, True, True, 0, ["arena"], "PASS"),
        ("partial_survival_insert_tosses_remainder", 1, False, True, True, True, 1, ["arena"], "PASS"),
        ("forge_toss_cancel_loses_banked_loot", 0, True, False, True, True, 0, [], "KNOWN_FAIL"),
        ("forge_world_insert_refusal_loses_banked_loot", 0, False, False, True, True, 0, [], "KNOWN_FAIL"),
        ("troop_wipe_with_preexisting_loot_awards_nothing", 2, False, True, False, True, 0, [], "PASS"),
        ("commander_down_in_same_snapshot_as_boss_still_wins", 2, False, True, True, False, 2, [], "PASS"),
    )
    for name, slots, cancel, add, won, alive, inventory, drops, baseline in specs:
        fixture = ArmyWorld(classes, slots, cancel, add, won, alive)
        cleared = fixture.death_drops()
        before = fixture.snapshot()
        fixture.vm.invoke(SETTLE, None, [fixture.player])
        first = fixture.snapshot()
        fixture.vm.invoke(SETTLE, None, [fixture.player])
        cleared_again = fixture.death_drops()
        again = fixture.snapshot()
        calls = (["grantFirstKill", "creditKill", "award:army_clear_rebel_general"] if won else []) + ["evacuate_called"]
        remaining = 2 - slots if won else 0
        toss = []
        if remaining:
            toss = ["capture_on", "create_captured_entity", "capture_off", "toss_event"]
            if not cancel:
                toss.append("world_add_accepted" if add else "world_add_rejected")
        matching = (cleared and cleared_again and before["bank"] == [{"id": REWARD_STACK, "count": 2}]
                    and before["inventory_count"] == 0 and before["army_calls"] == []
                    and first == again and first["roster"] == "WOUNDED"
                    and first["phase"] == ("WON" if won else "LOST")
                    and first["bank"] == ([] if won else before["bank"])
                    and first["inventory_count"] == inventory and first["drop_locations"] == drops
                    and first["toss_counts"] == ([remaining] if remaining else []) and first["toss_bridge"] == toss
                    and first["army_calls"] == calls and first["player_location"] == ("return" if alive else "arena")
                    and first["loot_receipts"] == {str(VICTIM_ID): True})
        yield {"case": name, "status": baseline if matching else "FAIL", "before": before,
               "settled": first, "repeated": again, "native_game_status": "NOT_RUN"}

    for won in (True, False):
        name = "late_unique_drop_after_victory" if won else "late_unique_drop_after_defeat"
        fixture = ArmyWorld(classes, 0, False, True, won, True)
        fixture.vm.invoke(SETTLE, None, [fixture.player])
        settled = fixture.snapshot()
        unique = UUID(int=5)
        cleared = fixture.death_drops(unique)
        first = fixture.snapshot()
        cleared_again = fixture.death_drops(unique)
        repeat = fixture.snapshot()
        expected = settled | {"loot_receipts": {str(unique): True}}
        if won:
            expected |= {"drop_locations": ["return"], "toss_counts": [2],
                         "toss_bridge": ["capture_on", "create_captured_entity", "capture_off", "toss_event",
                                         "world_add_accepted"]}
        yield {"case": name, "status": "PASS" if cleared and cleared_again and first == repeat == expected else "FAIL",
               "before": settled, "settled": first, "repeated": repeat, "native_game_status": "NOT_RUN"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--strict", action="store_true", help="Also fail on modeled refused drops with lost loot")
    args = parser.parse_args()
    raw, binding = release_jar()
    decoder = read_decoder(PARSER)
    forge = ROOT / json.loads(FORGE_SOURCE.read_text())["forge"]
    classes = {}
    for archive, expected_classes in ((BytesIO(raw), {ARMY: ARMY_SHA}), (forge, PINNED_NATIVE)):
        with ZipFile(archive) as jar:
            for name, expected in expected_classes.items():
                entry = jar.read(name + ".class")
                if sha256(entry).hexdigest() != expected:
                    raise ValueError(f"Different class bytes: {name}")
                classes[name] = CompiledClass.read(decoder, entry)
    cases = list(run_cases(classes))
    print(json.dumps({
        "task": "COD6 army settlement and premature drop custody",
        "release": binding | {"army_class_sha256": ARMY_SHA},
        "forge": {"source_receipt": pin(FORGE_SOURCE), "class_sha256": PINNED_NATIVE},
        "scope": "Released loot, finish, delivery and outcome branches plus cached Forge toss bytecode. "
                 "Inventory transfer, event outcomes, world insertion, reward consumers and evacuation are modeled. "
                 "No native game, real loot pickup, actual player advancement table or party is exercised.",
        "cases": cases, "native_game_status": "NOT_RUN",
    }, indent=2))
    return int(any(c["status"] == "FAIL" or (args.strict and c["status"] == "KNOWN_FAIL") for c in cases))


if __name__ == "__main__":
    raise SystemExit(main())
