"""Check loss at native inventory, Forge toss and entity-admission boundaries."""

import argparse
import json
from functools import cache
from math import cos, sin
from uuid import UUID

from deadline_loot_inputs import expect, inputs
from release_program import Method, Object
from release_scalar import float32
from run_army_settlement import (
    ARMY, ARMY_SHA, COMMANDER_ID, DROPS, ENCOUNTER_ID, FORGE_HOOKS, INVENTORY, ITEM_ENTITY,
    LIVING, LOOT, MC, REWARD_STACK, SERVER_LEVEL, SERVER_PLAYER, SETTLE, STACK, VICTIM_ID,
    ArmyWorld, SettlementEvaluator,
)
from run_fixture import Cursor
from run_gift_forge_toss import EVENT_BUS, PLAYER, TOSS_EVENT


ENTITY = MC + "world/entity/Entity"
LEVEL = MC + "world/level/Level"
MANAGER = MC + "world/level/entity/PersistentEntitySectionManager"
SECTION = MC + "world/level/entity/EntitySection"
SECTION_STORAGE = SECTION + "Storage"
ACCESS = MC + "world/level/entity/EntityAccess"
VISIBILITY = MC + "world/level/entity/Visibility"
CALLBACK = MC + "world/level/entity/LevelCallback"
NATIVE_LIST = MC + "core/NonNullList"
ABILITIES = MC + "world/entity/player/Abilities"
JOIN = "net/minecraftforge/event/entity/EntityJoinLevelEvent"
SCALAR = "fixture/ArmyScalar"
DROP = Method(PLAYER, "m_36176_", f"(L{STACK};Z)L{ITEM_ENTITY};")
DROP_THREE = Method(SERVER_PLAYER, "m_7197_", f"(L{STACK};ZZ)L{ITEM_ENTITY};")
INSERT = Method(INVENTORY, "m_36054_", f"(L{STACK};)Z")
ADD = Method(SERVER_LEVEL, "m_7967_", f"(L{ENTITY};)Z")
REWARD_OTHER = "dynasty:copper_coin"
NATIVE = {
    INVENTORY: "373c47e7b4cc22aed97bfbd45d23aafce1368ae6321f1bbfca51993b3d3e6ef6",
    PLAYER: "d92fe621db26ff9439304f1d6d55ec8b06340d5d641688fa73637c6c053dc71b",
    SERVER_PLAYER: "9d59893de44e4a3a38d892e27376714bd05636fa6f31cdda10d9a0701c3342e3",
    FORGE_HOOKS: "067e9d380975dd18f66c418885e112b37a2db22e3037221ac00ab368b9467af8",
    SERVER_LEVEL: "aeecf1ee8b33c9eb8a2a0c46a185464d1e02c3258e2e7cbfe96430fee3e06031",
    MANAGER: "78d47a1319700f02660d57020fc48cd6a863778ff92b143f391c24c6891e6273",
}


class NativeSettlement(SettlementEvaluator):
    @cache
    def program(self, method):
        maps = {
            0x64: "isub / (II)I", 0x62: "fadd / (FF)F", 0x63: "dadd / (DD)D", 0x66: "fsub / (FF)F",
            0x6B: "dmul / (DD)D", 0x76: "fneg / (F)F", 0x8D: "f2d / (F)D",
        }
        program = {}
        for pc, (op, raw, ref) in super().program(method).items():
            if op in maps:
                op, ref = 0xB8, f"{SCALAR} / {maps[op]}"
            elif (method.owner == FORGE_HOOKS and method.name == "onPlayerTossEvent" and op == 0xB6
                    and ref == f"{PLAYER} / {DROP_THREE.name} / {DROP_THREE.descriptor}"):
                # The Forge call is virtual and this fixture's player is a
                # ServerPlayer. Its invokespecial call still uses Player.
                ref = f"{SERVER_PLAYER} / {DROP_THREE.name} / {DROP_THREE.descriptor}"
            program[pc] = (op, raw, ref)
        return program

    def invoke(self, method, receiver, values):
        if method.owner == SCALAR:
            operation = {
                "isub": lambda a, b: a - b, "fadd": lambda a, b: float32(a + b), "dadd": lambda a, b: a + b,
                "fsub": lambda a, b: float32(a - b), "dmul": lambda a, b: a * b, "fneg": lambda a: -a, "f2d": float,
            }
            return operation[method.name](*values)
        return super().invoke(method, receiver, values)


def stack(item, count):
    return Object(STACK, {"id": item, "count": count})


class NativeArmyWorld(ArmyWorld):
    def __init__(self, classes, initial, modes, won, reenter):
        super().__init__(classes, 0, False, True, won, True)
        self.vm = NativeSettlement(classes, self)
        self.player.fields["f_19796_"] = Object(MC + "util/RandomSource")
        self.world.fields["f_46443_"] = False
        self.empty = stack("minecraft:air", 0)
        self.items = [stack("minecraft:cobblestone", 64) for _ in range(36)]
        self.items[0] = stack(REWARD_STACK, initial) if initial else self.empty
        armor, offhand = [self.empty] * 4, [self.empty]
        self.inventory = Object(INVENTORY, {"f_35974_": self.items, "f_35979_": [self.items, armor, offhand],
                                             "f_35977_": 0, "f_35978_": self.player})
        self.modes = modes
        self.mode = None
        self.reenter = reenter
        self.reentry_count = 0
        self.transfers = []
        self.section_entries = []
        self.known_uuids = {UUID(int=i + 500) for i, mode in enumerate(modes) if mode == "duplicate_uuid"}
        self.world.fields["f_143244_"] = Object(MANAGER, {
            "f_157491_": self.known_uuids, "f_157495_": Object(SECTION_STORAGE), "f_157492_": Object(CALLBACK),
        })

    @staticmethod
    def evaluate(method):
        if method.owner == INVENTORY:
            return method.name in ("m_36054_", "m_36040_", "m_36066_", "m_36047_", "m_36050_", "m_36014_",
                                   "m_36062_", "m_8020_")
        if method.owner == PLAYER:
            return method.name in ("m_36176_", "m_7197_")
        if method.owner == SERVER_PLAYER:
            return method == DROP_THREE
        if method.owner == SERVER_LEVEL:
            return method.name in ("m_7967_", "m_8872_")
        if method.owner == MANAGER:
            return method.name in ("m_157533_", "m_157538_", "addEntityWithoutEvent", "m_157557_")
        return ArmyWorld.evaluate(method)

    def static(self, owner, name, descriptor):
        if (owner, name) == (STACK, "f_41583_"):
            return self.empty
        return super().static(owner, name, descriptor)

    def instance_of(self, value, owner):
        if owner == NATIVE_LIST:
            return isinstance(value, list)
        if owner == ENTITY and isinstance(value, Object) and value.type_name == ITEM_ENTITY:
            return True
        return super().instance_of(value, owner)

    def invoke(self, method, receiver, args):
        owner, name = method.owner, method.name
        if owner == SERVER_PLAYER and name == "m_150109_":
            return self.inventory
        if owner == SERVER_PLAYER and name == "m_36176_":
            self.mode = self.modes[len(self.transfers)]
            payload = args[0]
            returned = self.vm.invoke(DROP, receiver, args)
            expect(self.created.fields.get("captured_before_event"), "ServerPlayer capture override did not run")
            self.transfers.append({"item": payload.fields["id"], "count": payload.fields["count"],
                                   "policy": self.mode, "uuid": str(self.created.fields["uuid"]),
                                   "returned_entity": returned is self.created,
                                   "in_world": self.created in self.section_entries,
                                   "marked_added": bool(self.created.fields.get("added")),
                                   "pickup_delay": self.created.fields["pickup_delay"],
                                   "position": self.created.fields["position"], "location": self.location})
            return returned
        if (owner, name) == (ARMY, "deliver"):
            raise ValueError("Army deliver should execute packaged code")
        if owner == INVENTORY and name == "m_6893_":
            return 64
        if owner == INVENTORY and name == "m_6836_":
            self.items[args[0]] = args[1]
            return None
        if owner in (PLAYER, SERVER_PLAYER):
            if name == "m_150110_":
                return Object(ABILITIES, {"f_35937_": False})
            if name in ("m_9236_", "m_20193_"):
                return self.world
            if name == "captureDrops":
                if not args:
                    return self.captured
                old, self.captured = self.captured, args[0]
                self.trace.append("capture_on" if self.captured is not None else "capture_off")
                return old
            if name == "m_20148_":
                return COMMANDER_ID
            if name in ("m_20188_", "m_20185_", "m_20189_", "m_146909_", "m_146908_"):
                return {"m_20188_": 83.0, "m_20185_": 5.5, "m_20189_": 7.5,
                        "m_146909_": 0.0, "m_146908_": 0.0}[name]
            if name in ("m_6278_", "m_36220_"):
                return None
        if owner == STACK:
            return self.stack_call(name, receiver, args)
        if owner in (NATIVE_LIST, "java/util/List") and name in ("get", "size"):
            return receiver[args[0]] if name == "get" else len(receiver)
        if (owner, name) == ("java/util/Set", "add"):
            if args[0] in receiver:
                return False
            receiver.add(args[0])
            return True
        if (owner, name) == ("java/util/Collection", "add") and receiver is self.captured:
            receiver.append(args[0])
            args[0].fields["captured_before_event"] = True
            self.trace.append("capture_add")
            return True
        if owner == ITEM_ENTITY:
            if name == "<init>":
                level, x, y, z, payload = args
                expect(level is self.world, "Unexpected drop level")
                receiver.fields.update(uuid=UUID(int=len(self.transfers) + 500), stack=payload, position=[x, y, z])
                self.created = receiver
                return None
            if name == "m_32010_":
                receiver.fields["pickup_delay"] = args[0]
                return None
            if name == "m_32052_":
                receiver.fields["thrower"] = args[0]
                return None
            if name == "m_20334_":
                receiver.fields["velocity"] = tuple(args)
                return None
        if owner == JOIN and name == "<init>":
            receiver.fields["entity"] = args[0]
            return None
        if (owner, name) == (EVENT_BUS, "post"):
            [event] = args
            expect(self.captured is None and event.fields["entity"] is self.created
                   and self.created.fields.get("captured_before_event"), "Wrong captured entity")
            if event.type_name == TOSS_EVENT:
                self.trace.append("toss_event")
                if self.reenter:
                    self.reenter = False
                    self.reentry_count += 1
                    receipt = self.custody()
                    self.vm.invoke(SETTLE, None, [self.player])
                    self.submit()
                    expect(self.custody() == receipt, "Re-entry replayed settlement or paid a duplicate kill")
                return self.mode == "toss_veto"
            expect(event.type_name == JOIN, "Unexpected Forge event")
            self.trace.append("join_event")
            return self.mode == "join_veto"
        if (owner, name) == (LEVEL, "m_7967_"):
            admitted = self.vm.run(ADD, receiver, args)
            self.trace.append("admitted" if admitted else "refused")
            return admitted
        if owner in (ENTITY, ACCESS):
            if name == "m_213877_":
                return False
            if name == "m_20148_":
                return receiver.fields["uuid"]
            if name == "m_9236_":
                return self.world
            if name == "m_20183_":
                return tuple(int(n) for n in receiver.fields["position"])
            if name == "m_141960_":
                return None
            if name == "onAddedToWorld":
                receiver.fields["added"] = True
                return None
        if owner == SECTION_STORAGE and name == "m_156893_":
            return Object(SECTION)
        if owner == SECTION:
            if name == "m_188346_":
                self.section_entries.append(args[0])
                return None
            if name == "m_156848_":
                return Object(VISIBILITY)
        if owner == VISIBILITY and name in ("m_157694_", "m_157691_"):
            return False
        if owner == MC + "core/SectionPos" and name == "m_175568_":
            return 0
        if owner == MANAGER and name == "m_157535_":
            return args[1]
        if (owner, name) in ((MANAGER + "$Callback", "<init>"), (CALLBACK, "m_141989_")):
            return None
        if (owner, name) == ("org/slf4j/Logger", "warn"):
            self.trace.append("duplicate_uuid")
            return None
        if owner == MC + "util/RandomSource" and name == "m_188501_":
            return 0.5
        if owner in (MC + "util/Mth", "java/lang/Math") and name in ("m_14031_", "m_14089_", "sin", "cos"):
            operation = sin if name in ("m_14031_", "sin") else cos
            result = operation(args[0])
            return float32(result) if owner != "java/lang/Math" else result
        return super().invoke(method, receiver, args)

    def stack_call(self, name, instance, args):
        if name == "m_41613_":
            return instance.fields["count"]
        if name == "m_41619_":
            return instance.fields["count"] == 0
        if name in ("m_41782_", "m_41768_"):
            return False
        if name == "m_41753_":
            return True
        if name == "m_41741_":
            return 64
        if name == "m_41720_":
            return instance.fields["id"]
        if name == "m_41764_":
            instance.fields["count"] = args[0]
            return None
        if name == "m_41769_":
            instance.fields["count"] += args[0]
            return None
        if name == "m_41754_":
            return None
        if name == "m_150942_":
            return args[0].fields["id"] == args[1].fields["id"]
        return ArmyWorld.stack_call(name, instance, args)

    def submit(self):
        victim = Object(LIVING, {"uuid": VICTIM_ID, "nbt": {"ArmyCommander": COMMANDER_ID,
                                                              "ArmyEncounter": ENCOUNTER_ID}})
        event = Object(DROPS, {"victim": victim,
                               "drops": [Object(ITEM_ENTITY, {"stack": stack(REWARD_STACK, 2)}),
                                         Object(ITEM_ENTITY, {"stack": stack(REWARD_OTHER, 3)})]})
        self.vm.invoke(LOOT, None, [event])
        expect(not event.fields["drops"], "Released ledger failed to assume custody of source drops")

    def custody(self):
        return {"inventory": {item: sum(x.fields["count"] for x in self.items if x.fields["id"] == item)
                              for item in (REWARD_STACK, REWARD_OTHER)},
                "bank": list(self.room.get("Loot", [])), "phase": self.room["Phase"],
                "receipts": dict(self.room.get("LootReceipts", {})), "trace": self.trace[:],
                "deliveries": self.transfers[:], "rewards": self.army_calls[:], "location": self.location}


def run_case(classes, name, modes, won, expected_missing, initial=63, reenter=False):
    fixture = NativeArmyWorld(classes, initial, modes, won, reenter)
    fixture.submit()
    before = fixture.custody()
    fixture.vm.invoke(SETTLE, None, [fixture.player])
    settled = fixture.custody()
    fixture.vm.invoke(SETTLE, None, [fixture.player])
    fixture.submit()
    expect(fixture.custody() == settled, f"Settlement or repeat modified custody: {name}")
    expect(fixture.reentry_count == int(reenter), f"Re-entry was not exercised: {name}")
    expect(before["bank"] == [{"id": REWARD_STACK, "count": 2}, {"id": REWARD_OTHER, "count": 3}],
           "Unexpected bank contents")
    prior = before["inventory"]
    accounted = {item: settled["inventory"][item] - prior[item] for item in prior}
    for delivery in settled["deliveries"]:
        if delivery["in_world"]:
            accounted[delivery["item"]] += delivery["count"]
        expect(delivery["marked_added"] == delivery["in_world"], "World admission disagrees with section record")
        expect(delivery["returned_entity"] == (delivery["policy"] != "toss_veto"),
               "Unexpected Forge toss result")
    missing = {record["id"]: record["count"] - accounted[record["id"]] for record in before["bank"]} if won else {}
    expect(missing == expected_missing, f"Wrong quantity delta in {name}: {missing}")
    if won:
        expect([d["count"] for d in settled["deliveries"]] == [2 - (64 - initial), 3] and settled["bank"] == []
               and settled["phase"] == "WON" and settled["inventory"][REWARD_STACK] == 64,
               "Native partial insertion or bank clearing drifted")
        expect(all(d["location"] == "arena" for d in settled["deliveries"]) and settled["location"] == "return",
               "Delivery/evacuation order changed")
        expect(settled["rewards"] == ["grantFirstKill", "creditKill", "award:army_clear_rebel_general",
                                      "evacuate_called"], "Victory award calls changed")
    else:
        expect(settled["phase"] == "LOST" and settled["bank"] == before["bank"] and settled["rewards"] == ["evacuate_called"]
               and settled["inventory"] == before["inventory"] and not settled["deliveries"],
               "Lost attempt unexpectedly awarded or destroyed prior inventory")
    return {"case": name, "status": "KNOWN_FAIL" if any(missing.values()) else "PASS",
            "before": before, "after": settled, "missing_by_item": missing, "synchronous_reentries": fixture.reentry_count,
            "executed": sorted(f"{owner}.{method}" for owner, method in fixture.vm.hits)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--strict", action="store_true", help="Fail on released custody defects as well")
    args = parser.parse_args()
    classes, binding = inputs({ARMY}, NATIVE)
    expect(binding["shared_executed_class_sha256"][ARMY] == ARMY_SHA, "Army release class drifted")
    cases = [
        run_case(classes, "native_partial_merge_and_two_accepted_drops", ("allow", "allow"), True,
                 {REWARD_STACK: 0, REWARD_OTHER: 0}),
        run_case(classes, "join_veto_first_stack_with_reentrant_duplicate", ("join_veto", "allow"), True,
                 {REWARD_STACK: 1, REWARD_OTHER: 0}, reenter=True),
        run_case(classes, "duplicate_entity_uuid_first_stack_only", ("duplicate_uuid", "allow"), True,
                 {REWARD_STACK: 1, REWARD_OTHER: 0}),
        run_case(classes, "no_capacity_join_veto_and_duplicate_entity_reject_both", ("join_veto", "duplicate_uuid"),
                 True, {REWARD_STACK: 2, REWARD_OTHER: 3}, initial=64),
        run_case(classes, "toss_veto_second_stack_only", ("allow", "toss_veto"), True,
                 {REWARD_STACK: 0, REWARD_OTHER: 3}),
        run_case(classes, "loss_preserves_existing_reward_stack_and_issues_no_new_reward", (), False, {}),
    ]
    print(json.dumps({
        "task": "COD6 6.11, 6.14 and 6.15 (cod6.txt lines 226 and 247-251)",
        "binding": binding, "cases": cases, "native_game_status": "NOT_RUN",
        "limits": [
            "Actual selected release and SRG instructions drive inventory slot choice, merge, toss, join event, "
            "UUID gate and server admission. Item primitives, listeners, modeled section/level storage, "
            "advancement recipients and teleport are fixture dependencies.",
            "A forced UUID collision or join veto demonstrates how a refusal is handled. Evidence does not "
            "establish spontaneous UUID collisions, default pack listener policy, item pickup or actual FTB rewards.",
        ],
    }, indent=2))
    return int(args.strict and any(case["status"] == "KNOWN_FAIL" for case in cases))


if __name__ == "__main__":
    raise SystemExit(main())
