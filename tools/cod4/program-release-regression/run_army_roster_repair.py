"""Replay the released desk, payment, roster and post-repair deployment."""

import argparse
from copy import deepcopy
from functools import cache
import json
import math
from uuid import UUID

from deadline_loot_inputs import expect, inputs
from release_program import Method, Object, OPCODES
from run_army_lifecycle_order import ENTITY_READ, FORGE_INPUTS, OrderVM, OrderWorld
from run_army_native_loot import INVENTORY, stack
from run_army_settlement import ARMY, COMPOUND, MC, NBT_LIST, ROSTER, SERVER, SERVER_LEVEL, SERVER_PLAYER, STACK
from run_fixture import Cursor


MENU = "com/dynasty/army/ArmyMenu"
CONTENT = "com/dynasty/army/ArmyContent"
TRINKETS = "com/dynasty/DynastyTrinkets"
CURIOS = "com/dynasty/DynastyCuriosSetup"
SOLDIER = "com/dynasty/entity/ImperialSoldier"
PLAYER = MC + "world/entity/player/Player"
LEVEL = MC + "world/level/Level"
POS = MC + "core/BlockPos"
VEC = MC + "world/phys/Vec3"
KEY = MC + "resources/ResourceKey"
LOCATION = MC + "resources/ResourceLocation"
ENTITY = MC + "world/entity/Entity"
ETYPE = ENTITY + "Type"
BLOCK = MC + "world/level/block/state/BlockState"
FLUID = MC + "world/level/material/FluidState"
REGOBJ = "net/minecraftforge/registries/RegistryObject"
REGISTRY = "net/minecraftforge/registries/IForgeRegistry"
COLLECTION = "net/minecraft/core/NonNullList"
CONTAINER = MC + "world/inventory/"
DESK = (4, 64, 4)
COIN = "dynasty:silver_coin"
TALLY = "dynasty:tiger_tally"
CHARM = "imperial_seal_charm"
ARMY_KEY = "DynastyArmyV1"
OPS = "fixture/RosterInstructions"
WORLD = "minecraft:overworld"
CLICK = Method(MENU, "m_6366_", f"(L{PLAYER};I)Z")
REPAIR = Method(ROSTER, "repair", f"(L{SERVER_PLAYER};I)Z")
DEPLOY = Method(ROSTER, "deploy", f"(L{SERVER_PLAYER};II)I")
VALID = Method(ROSTER, "valid", f"(L{SOLDIER};L{SERVER_PLAYER};)Z")
ACTIVE_IDS = Method(TRINKETS, "activeIds", f"(L{PLAYER};)Ljava/util/Set;")


class RosterVM(OrderVM):
    @cache
    def program(self, method):
        if method == Method(ROSTER, "<clinit>", "()V"):
            opcodes = OPCODES | {"anewarray": 0xBD, "putstatic": 0xB3}
            body = {i["offset"]: (opcodes[i["op"]] if i["op"] in opcodes else int(i["op"][3:], 16),
                                 bytes.fromhex(i["operands_hex"]), i.get("constant"))
                    for i in self.classes[ROSTER].method_body(method)}
        else:
            body = super().program(method)
        scalar = {
            0x2E: "arrayGet / (Ljava/lang/Object;I)I",
            0x30: "arrayGet / (Ljava/lang/Object;I)F",
            0x4F: "arraySet / (Ljava/lang/Object;II)V",
            0x51: "arraySet / (Ljava/lang/Object;IF)V",
            0x53: "arraySet / (Ljava/lang/Object;ILjava/lang/Object;)V",
            0x68: "multiply / (II)I",
            0x6C: "idiv / (II)I",
            0x70: "irem / (II)I",
            0x7C: "unsignedShift / (II)I",
            0x8E: "d2i / (D)I",
            0xBC: "arrayNew / (I)Ljava/lang/Object;",
            0xBD: "arrayNew / (I)Ljava/lang/Object;",
            0xBE: "arrayLength / (Ljava/lang/Object;)I",
        }
        output = {}
        for pc, (op, raw, ref) in body.items():
            if method.owner in (MENU, ROSTER) and op in scalar:
                op, ref = 0xB8, f"{OPS} / {scalar[op]}"
            if method.owner == ROSTER and op == 0xB3:
                field = ref.split(" / ")[1]
                op, ref = 0xB8, f"{OPS} / {field} / (Ljava/lang/Object;)V"
            if method.owner == ROSTER and op == 0x96:
                op = 0x98
            if method.owner in (MENU, ROSTER) and op == 0x61:
                op = 0x60
            if method.owner == ROSTER and op == 0xAD:
                op = 0xAC
            output[pc] = op, raw, ref
        return output

    def invoke(self, method, receiver, values):
        if method.owner != OPS:
            return super().invoke(method, receiver, values)
        name = method.name
        if name in ("ROLES", "PRICE", "HEALTH"):
            self.adapter.roster_statics[name], = values
            return None
        if name == "arraySet":
            items, pos, value = values
            items[pos] = value
            return None
        operators = {"arrayNew": lambda n: [None] * n, "arrayLength": len, "arrayGet": lambda xs, i: xs[i],
                     "multiply": lambda a, b: a * b, "idiv": lambda a, b: math.trunc(a / b),
                     "irem": lambda a, b: a - math.trunc(a / b) * b,
                     "unsignedShift": lambda a, b: (a & 0xFFFFFFFF) >> (b & 31), "d2i": int}
        return operators[name](*values)

    def dynamic(self, cls, index, stack):
        entry, bootstrap, signature = cls.scope["cp"][index]
        spec = cls.scope["boot"][bootstrap]["arguments"] if entry == 18 else []
        if len(spec) == 3 and spec[1] == f"handle 5 {ENTITY} / m_146870_ / ()V":
            expect(cls.scope["sym"](signature) == "accept / ()Ljava/util/function/Consumer;",
                   "Changed deployment cleanup consumer")
            return lambda entity: self.invoke(Method(ENTITY, "m_146870_", "()V"), entity, [])
        return super().dynamic(cls, index, stack)


def row(index, *, role=1, wounded=True):
    paid, old = UUID(int=4400 + index), UUID(int=4500 + index)
    health = 0.0 if wounded else 371.0
    equipment = [{"id": "minecraft:crossbow", "count": 1, "tag": {"Damage": 13, "audit_mark": index}},
                 {"id": "minecraft:shield", "count": 1, "tag": {"Damage": 27}}]
    return {"Id": paid, "Role": role, "Slot": index, "State": "WOUNDED" if wounded else "RESERVE",
            "Health": health, "Generation": 9 + index, "Dimension": WORLD,
            "EntityData": {"UUID": old, "Health": health, "DeathTime": 18 if wounded else 0, "HurtTime": 7,
                           "ForgeData": {"ArmyAttackCooldown": 19 + index, "ArmySoldier": paid,
                                         "ArmyGeneration": 9 + index},
                           "Attributes": [{"Name": "minecraft:generic.max_health", "Base": (1800, 1300, 2600)[role]}],
                           "HandItems": equipment, "ArmorItems": [{"id": "minecraft:diamond_helmet", "count": 1}]}}


class RosterWorld(OrderWorld):
    def __init__(self, classes):
        super().__init__(classes, {})
        self.vm = RosterVM(classes, self)
        self.roster_statics = {}
        self.vm.run(Method(ROSTER, "<clinit>", "()V"), None, [])
        self.player.fields["f_19797_"] = 10
        self.room.update(Phase="WON", Returned=True)
        self.roster = self.player.fields["persisted"][ARMY_KEY]
        self.roster.update(Soldiers=[row(0, role=0, wounded=False), row(1)], Revision=70, MenuRevision=100)
        self.items[3] = stack(TALLY, 1)
        self.inventory.fields["f_35977_"] = 3
        self.curios = True
        self.equipped = set()
        self.trinket_stamps, self.trinket_cache = {}, {}
        self.inventory_changes = 0
        self.menu = None
        self.created = []
        self.admitted = []
        self.admission_limit = None
        self.floor_supported = True

    @staticmethod
    def evaluate(method):
        if (method.owner, method.name) == (SERVER_LEVEL, "m_7967_"):
            return False
        if method.owner == MENU:
            return method.name not in ("m_38884_",)
        if method.owner == ROSTER:
            return method.name != "equip"
        return method.owner == TRINKETS or OrderWorld.evaluate(method)

    def static(self, owner, name, descriptor):
        if owner == ROSTER:
            return self.roster_statics[name]
        if owner == TRINKETS:
            return {"SCAN_STAMP": self.trinket_stamps, "SCAN_CACHE": self.trinket_cache, "ID_SET": {CHARM}}[name]
        if owner in (CONTENT, "com/dynasty/DynastyItems", "com/dynasty/entity/DynastyEntities"):
            values = {"MENU": Object(CONTAINER + "MenuType"), "DESK": "fixture:desk",
                      "SILVER_COIN": COIN, "TIGER_TALLY": TALLY, "IMPERIAL_SOLDIER": Object(ETYPE)}
            return Object(REGOBJ, {"value": values[name]})
        return super().static(owner, name, descriptor)

    def new(self, owner):
        if owner == CONTAINER + "SimpleContainerData":
            return Object(owner)
        if owner in ("java/util/HashSet", "java/util/LinkedHashSet"):
            return set()
        return super().new(owner)

    def instance_of(self, value, owner):
        if owner == "java/lang/Integer":
            return isinstance(value, int)
        if owner == "java/util/Set":
            return isinstance(value, set)
        if owner in (MC + "world/item/Item", MC + "world/level/block/Block"):
            return isinstance(value, str)
        return super().instance_of(value, owner)

    def invoke(self, method, receiver, args):
        owner, name = method.owner, method.name
        token = owner, name
        if token == (ROSTER, "equip"):
            raise ValueError("This fixture requires persisted equipment")
        if owner in (PLAYER, SERVER_PLAYER) and name == "m_20148_":
            return receiver.fields["uuid"]
        if token == (PLAYER, "getPersistentData"):
            return receiver.fields["persisted"]
        if token == (PLAYER, "m_6084_"):
            return True
        if owner == PLAYER and name in ("m_21205_", "m_21206_"):
            return (self.items[self.inventory.fields["f_35977_"]] if name == "m_21205_"
                    else self.inventory.fields["f_35979_"][2][0])
        if token == (PLAYER, "m_20275_"):
            return 0.0
        if token == (SERVER_PLAYER, "m_20182_"):
            return self.vector(4.0, 65.0, 4.0)
        if token == (REGOBJ, "get"):
            return receiver.fields["value"]
        if token == (REGISTRY, "getKey"):
            return args[0]
        if owner == LOCATION and name in ("m_135827_", "m_135815_"):
            return receiver.split(":")[0 if name == "m_135827_" else 1]
        if token in ((LOCATION, "toString"), (KEY, "m_135782_")):
            return receiver
        if owner == INVENTORY and name == "m_6596_":
            self.inventory_changes += 1
            return None
        if token == (STACK, "m_150930_"):
            return receiver.fields["count"] > 0 and receiver.fields["id"] == args[0]
        if token == (STACK, "m_41774_"):
            receiver.fields["count"] -= args[0]
            return None
        if token == (CURIOS, "isLoaded"):
            return self.curios
        if token == (CURIOS, "collectEquipped"):
            if self.curios:
                args[1].update(self.equipped)
            return None
        if owner in ("java/util/Map",):
            if name == "get":
                return receiver.get(args[0])
            if name == "put":
                previous = receiver.get(args[0])
                receiver[args[0]] = args[1]
                return previous
        if (owner, name) in (("java/util/Set", "add"), ("java/util/HashSet", "add")):
            fresh = args[0] not in receiver
            receiver.add(args[0])
            return fresh
        if owner in ("java/util/Set", "java/util/HashSet") and name == "contains":
            return args[0] in receiver
        if token == ("java/util/Set", "retainAll"):
            size = len(receiver)
            receiver.intersection_update(args[0])
            return len(receiver) != size
        if owner in ("java/lang/Integer", "java/lang/Float"):
            return receiver if name == "intValue" else math.isfinite(args[0]) if name == "isFinite" else args[0]
        if name == "<init>" and owner in {"java/util/HashSet", "java/util/LinkedHashSet", COMPOUND,
                                         CONTAINER + "AbstractContainerMenu"}:
            return None
        if owner == "java/lang/Math" and name in ("min", "max", "abs", "ceil", "sin", "cos", "toRadians"):
            return {"min": min, "max": max, "abs": abs, "ceil": math.ceil,
                    "sin": math.sin, "cos": math.cos, "toRadians": math.radians}[name](*args)
        if token == (COLLECTION, "iterator") or token == ("java/util/ArrayList", "iterator"):
            return Cursor(receiver)
        if owner == "java/util/ArrayList" and name in ("isEmpty", "get"):
            return not receiver if name == "isEmpty" else receiver[args[0]]
        if token == ("java/util/ArrayList", "forEach"):
            for value in receiver:
                args[0](value)
            return None
        if token == (NBT_LIST, "m_128728_"):
            return receiver[args[0]] if 0 <= args[0] < len(receiver) else {}
        if owner == COMPOUND:
            if name in ("m_128405_", "m_128376_", "m_128356_", "m_128362_"):
                receiver[args[0]] = args[1]
                return None
            if name in ("m_128451_", "m_128454_", "m_128457_"):
                return receiver.get(args[0], 0)
            if name == "m_128425_" and args[1] != 10:
                kind = {8: str, 99: (int, float)}[args[1]]
                return isinstance(receiver.get(args[0]), kind)
        if owner == CONTAINER + "SimpleContainerData" and name == "<init>":
            receiver.fields["values"] = [0] * args[0]
            return None
        if owner == CONTAINER + "ContainerData":
            if name == "m_6413_":
                return receiver.fields["values"][args[0]]
            receiver.fields["values"][args[0]] = args[1]
            return None
        if token in ((MENU, "m_38884_"), (CONTAINER + "AbstractContainerMenu", "m_38946_")):
            return None
        if owner in (LEVEL, SERVER_LEVEL):
            if name == "m_46472_":
                return WORLD
            if name == "m_46805_":
                return True
            if name == "m_8055_":
                return Object(BLOCK)
            if name == "m_45786_":
                return True
            if name == "m_6425_":
                return Object(FLUID)
            if name == "m_7967_":
                if self.admission_limit is not None and len(self.admitted) >= self.admission_limit:
                    return False
                self.admitted.append(args[0])
                return True
        if token == (BLOCK, "m_60713_"):
            return args == ["fixture:desk"]
        if token == (BLOCK, "m_60783_"):
            return self.floor_supported
        if token == (FLUID, "m_76178_"):
            return True
        if owner == POS and name in ("m_123341_", "m_123342_", "m_123343_"):
            return receiver[("m_123341_", "m_123342_", "m_123343_").index(name)]
        if token == (POS, "m_274446_"):
            return self.block_pos(args[0])
        if token == (POS, "m_7495_"):
            x, y, z = receiver
            return x, y - 1, z
        if token == (VEC, "m_82520_"):
            return self.vector(*(a + b for a, b in zip(receiver.fields.values(), args, strict=True)))
        if token == (ETYPE, "m_20615_"):
            soldier = Object(SOLDIER, {"uuid": UUID(int=4700 + len(self.created)), "loaded": {},
                                       "tag": {}, "owner": None, "discarded": False})
            self.created.append(soldier)
            return soldier
        if owner == SOLDIER:
            return self.carrier(receiver, name, args)
        if token == (ENTITY, "m_146870_"):
            receiver.fields["discarded"] = True
            return None
        if token == (MC + "server/ServerAdvancementManager", "m_136041_"):
            return None
        return super().invoke(method, receiver, args)

    def carrier(self, soldier, name, args):
        fields = soldier.fields
        if name == "m_20258_":
            expect("UUID" not in args[0], "Entity.load was handed the old carrier UUID")
            fields["loaded"] = deepcopy(args[0])
            fields["tag"] = deepcopy(args[0]["ForgeData"])
            return None
        if name == "setOwner":
            fields["owner"] = args[0]
        elif name == "m_21153_":
            fields["health"] = args[0]
        elif name == "m_7678_":
            fields["pos"] = args[:3]
        elif name in ("m_21530_", "m_21553_"):
            return None
        else:
            return {"getOwner": lambda: fields["owner"], "getPersistentData": lambda: fields["tag"],
                    "m_20148_": lambda: fields["uuid"], "m_9236_": lambda: self.world,
                    "m_21233_": lambda: next(row["Base"] for row in fields["loaded"]["Attributes"]
                                            if row["Name"] == "minecraft:generic.max_health"),
                    "m_20183_": lambda: tuple(map(math.floor, fields["pos"]))}[name]()
        return None

    @staticmethod
    def vector(x, y, z):
        return Object(VEC, {"f_82479_": x, "f_82480_": y, "f_82481_": z})

    @staticmethod
    def block_pos(vector):
        return tuple(map(math.floor, vector.fields.values()))

    def balance(self):
        return self.vm.invoke(Method(ROSTER, "coins", f"(L{PLAYER};)I"), None, [self.player])

    def command(self, action, *, code=None):
        if code is None:
            code = (self.menu.fields["view"].fields["values"][2] << 8) | action
        return code, bool(self.vm.invoke(CLICK, self.menu, [self.player, code]))

    def open_desk(self, position=DESK):
        self.menu = self.vm.new(MENU)
        self.vm.invoke(Method(MENU, "<init>", f"(IL{INVENTORY};L{POS};)V"),
                       self.menu, [42, self.inventory, position])

    def load_tags(self, tag):
        player, items, inv = self.empty_player(self.player.fields["uuid"])
        self.bind_inventory_lists(inv)
        self.run_nbt_slices(ENTITY_READ, player, deepcopy(tag))
        player.fields["persisted"] = player.fields["persistentData"]
        self.player, self.items, self.inventory = player, items, inv
        self.roster = player.fields["persisted"][ARMY_KEY]
        self.room = self.roster["Encounter"]
        self.menu = None


def tag_payload(world):
    return world.memory_snapshot()["nbt"]


def expected_restored(soldier, health):
    expected = deepcopy(soldier)
    expected.update(Health=health, State="RESERVE")
    expected["EntityData"].update(Health=health, DeathTime=0, HurtTime=0)
    for key in ("RecallAt", "RecallForced", "RecallRequested"):
        expected.pop(key, None)
    return expected


PAYMENT_CASES = {
    "exact_without_charm": (1, False, True, False, 4, True),
    "short_without_charm": (1, False, True, False, 3, False),
    "exact_equipped": (1, True, True, False, 3, True),
    "short_even_equipped": (1, True, True, False, 2, False),
    "inventory_only_with_curios": (1, False, True, True, 3, False),
    "inventory_only_without_curios": (1, False, False, True, 3, True),
    "sword_exact_discounted": (0, True, True, False, 2, True),
    "shield_exact_regular": (2, False, True, False, 5, True),
}


def payment_case(classes, role, equipped, curios, carry, coins, accepted):
    w = RosterWorld(classes)
    w.roster["Soldiers"][1] = row(1, role=role)
    w.roster["Soldiers"][1].update(RecallRequested=True, RecallForced=True, RecallAt=100)
    w.curios = curios
    if equipped:
        w.equipped.add(CHARM)
    if carry:
        w.items[18] = stack("dynasty:" + CHARM, 1)
    # Split the amount across normal inventory slots and include two coins in
    # off hand, which must not affect the payable balance.
    w.items[5] = stack(COIN, 1)
    w.items[24] = stack(COIN, coins - 1)
    offhand = w.inventory.fields["f_35979_"][2]
    offhand[0] = stack(COIN, 2)
    w.open_desk()
    expect(w.command(151)[1] and w.menu.fields["selected"] == 1, "The released select button missed row 2")
    first, second = deepcopy(w.roster["Soldiers"])
    revision_before = w.roster["Revision"]
    _, actual = w.command(41)
    expect(actual == accepted and w.roster["Soldiers"][0] == first, "Repair targeted a wrong row or price")
    price = w.roster_statics["PRICE"][role] // 4 - int(equipped or (carry and not curios))
    expected = expected_restored(second, w.roster_statics["HEALTH"][role]) if accepted else second
    expect(w.roster["Soldiers"][1] == expected and w.balance() == coins - (price if accepted else 0)
           and offhand[0].fields["count"] == 2 and w.inventory_changes == int(accepted)
           and w.roster["Revision"] - revision_before == 2 * int(accepted),
           "Paid amount, equipment, cooldown, formation slot or identity changed unexpectedly")
    return {"role": role, "curios_loaded": curios, "equipped": equipped, "carried_in_inventory": carry,
            "quote_from_released_role_array": price, "payable_before": coins, "payable_after": w.balance(),
            "offhand_coins": 2, "succeeded": actual, "second_before": second, "second_after": expected}


def cache_case(classes, start_equipped):
    w = RosterWorld(classes)
    w.equipped = {CHARM} if start_equipped else set()
    first_check = set(w.vm.invoke(ACTIVE_IDS, None, [w.player]))
    w.equipped = set() if start_equipped else {CHARM}
    same_tick = set(w.vm.invoke(ACTIVE_IDS, None, [w.player]))
    expect(first_check == same_tick, "Same-tick Curios cache drift")
    w.items[5] = stack(COIN, 4)
    w.roster["Soldiers"][0] = row(0)
    w.open_desk()
    expect(w.command(40)[1], "Same-tick treatment was rejected")
    old_cost = 4 - int(start_equipped)
    expect(w.balance() == 4 - old_cost, "Repair ignored same-tick activeIds")
    w.player.fields["f_19797_"] += 1
    next_tick = set(w.vm.invoke(ACTIVE_IDS, None, [w.player]))
    expect((CHARM in next_tick) != start_equipped, "Next tick did not rescan equipped Curios")
    w.items[5] = stack(COIN, 4)
    expect(w.command(41)[1], "Next-tick treatment was rejected")
    new_cost = 4 - int(not start_equipped)
    expect(w.balance() == 4 - new_cost, "Repair missed the new discount state")
    return {"started_equipped": start_equipped, "same_tick_charge": old_cost, "following_tick_charge": new_cost}


def restart_and_deploy(classes):
    w = RosterWorld(classes)
    w.items[5] = stack(COIN, 7)
    w.open_desk()
    before = tag_payload(w)
    code, accepted = w.command(41)
    expect(accepted and w.balance() == 3, "First lawful treatment did not spend four coins")
    after = tag_payload(w)
    expect(not w.command(41, code=code)[1] and tag_payload(w) == after, "Old button replay mutated the paid roster")
    # A fresh click repeats the overloaded row action, not a second charge.
    expect(w.command(41)[1] and w.roster["Soldiers"][1]["Slot"] == -1 and w.balance() == 3,
           "Fresh click after repair did not take the formation toggle")
    reserve_toggle = {"slot": -1, "balance": 3, "repair_button_code": code}
    w.load_tags(before)
    expect(w.balance() == 7 and w.roster["Soldiers"][1]["State"] == "WOUNDED", "Pre-repair tag was mixed")
    w.open_desk()
    expect(not w.command(41, code=code)[1] and w.command(41)[1] and w.balance() == 3,
           "Pre-click restoration did not allow one new revision's payment")

    w.load_tags(after)
    expect(tag_payload(w) == after, "Native player codec did not restore the post-repair inventory plus roster")
    w.open_desk()
    expect(not w.command(41, code=code)[1] and w.balance() == 3 and w.roster["Soldiers"][1]["Slot"] == 1,
           "Reopened post-repair desk accepted a stale treatment action")
    original_rows = deepcopy(w.roster["Soldiers"])
    expect(w.command(10)[1] and len(w.admitted) == 2 and w.balance() == 3, "First deployment after reload failed")
    checks = []
    for before_row, current, carrier in zip(original_rows, w.roster["Soldiers"], w.admitted, strict=True):
        uid = carrier.fields["uuid"]
        expect(uid != before_row["EntityData"]["UUID"] and current == before_row | {
            "Entity": uid, "Generation": before_row["Generation"] + 1, "State": "DEPLOYED",
        }, "First deployment changed the paid asset instead of replacing just the carrier")
        fields = carrier.fields
        expect(fields["loaded"] == {k: v for k, v in before_row["EntityData"].items() if k != "UUID"}
               and fields["health"] == before_row["Health"] and fields["tag"]["ArmySlot"] == before_row["Slot"]
               and fields["tag"]["ArmyAttackCooldown"] == before_row["EntityData"]["ForgeData"]["ArmyAttackCooldown"],
               "Spawn input omitted surviving gear, cooldown or health")
        expect(w.vm.invoke(VALID, None, [carrier, w.player]), "Actual post-repair carrier not recognized")
        stale = Object(SOLDIER, fields | {"tag": fields["tag"] | {"ArmyGeneration": before_row["Generation"]}})
        expect(not w.vm.invoke(VALID, None, [stale, w.player]), "Stale generation with matching UUID was recognized")
        checks.append({"paid_id": current["Id"], "old_carrier": before_row["EntityData"]["UUID"],
                       "new_carrier": uid, "generation": current["Generation"], "health": fields["health"],
                       "slot": current["Slot"], "loaded_entity_payload": fields["loaded"]})
    expect(not w.command(10)[1] and len(w.admitted) == 2, "Repeated fresh deployment spawned additional carriers")
    return {"old_revision_rejected_after_reopen": True, "fresh_second_click": reserve_toggle,
            "pre_repair_balance": 7, "reloaded_post_repair_balance": 3,
            "first_deployment": checks, "later_deploy_rejected": True}


def repair_locks(classes):
    out = {}
    for kind in ("active_encounter", "deployed_colleague", "tally_instead_of_desk", "absent_index"):
        w = RosterWorld(classes)
        w.items[5] = stack(COIN, 8)
        position = None if kind == "tally_instead_of_desk" else DESK
        if kind == "active_encounter":
            w.room["Phase"] = "ACTIVE"
        if kind == "deployed_colleague":
            w.roster["Soldiers"][0]["State"] = "DEPLOYED"
        w.open_desk(position)
        before = deepcopy(w.roster["Soldiers"])
        action = 42 if kind == "absent_index" else 41
        _, result = w.command(action)
        target = w.roster["Soldiers"][1]
        expect(w.balance() == 8 and target["State"] == "WOUNDED" and target["Health"] == 0.0,
               "Ineligible repair changed payment or health")
        if kind == "tally_instead_of_desk":
            expect(result and target == before[1] | {"Slot": -1}, "Tally-only row action did not toggle the saved slot")
        else:
            expect(not result and w.roster["Soldiers"] == before, "Ineligible treatment modified the roster")
        if kind in ("active_encounter", "absent_index"):
            expect(not w.vm.invoke(REPAIR, None, [w.player, 2 if kind == "absent_index" else 1]),
                   "Bottom-level repair did not enforce the same applicable guard")
        out[kind] = {"button_accepted": result, "silver_spent": 0, "still_wounded": True, "slot": target["Slot"]}
    return out


def older_health_attribute(classes):
    w = RosterWorld(classes)
    second = w.roster["Soldiers"][1]
    second["EntityData"]["Attributes"][0]["Base"] = 1024.0
    w.items[5] = stack(COIN, 4)
    w.open_desk()
    expect(w.command(41)[1] and second["Health"] == 1300.0, "Role-based treatment changed")
    after = tag_payload(w)
    w.load_tags(after)
    expect(w.vm.invoke(DEPLOY, None, [w.player, 0, 2]) == 2, "Deployment failed on preserved older attribute")
    carrier = w.admitted[1]
    expect(carrier.fields["health"] == 1024.0 and w.roster["Soldiers"][1]["Health"] == 1300.0,
           "Deployment did not clamp the treated row to the carrier's loaded max health")
    return {"restored_row_health": 1300.0, "older_saved_max_health": 1024.0, "first_carrier_health": 1024.0}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case", choices=[*PAYMENT_CASES, "cache", "deploy", "locks", "old_attribute"])
    args = parser.parse_args()
    classes, binding = inputs({ARMY, MENU, ROSTER, TRINKETS}, FORGE_INPUTS)
    results = {key: payment_case(classes, *case) for key, case in PAYMENT_CASES.items()
               if not args.case or args.case == key}
    if args.case in (None, "cache"):
        results["cache"] = [cache_case(classes, equipped) for equipped in (False, True)]
    if args.case in (None, "deploy"):
        results["deploy"] = restart_and_deploy(classes)
    if args.case in (None, "locks"):
        results["locks"] = repair_locks(classes)
    if args.case in (None, "old_attribute"):
        results["old_attribute"] = older_health_attribute(classes)
    print(json.dumps({"scope": "COD6 second-row treatment, same-player save and first deployment",
                      "binding": binding, "cases": results, "native_game_status": "NOT_RUN",
                      "production_writes": 0, "formal_reference_credit": 0,
                      "limits": ["Executes released menu, roster, trinket scan and fixed native player save fields.",
                                 "Curios presence and filled slots are supplied to the scan. No client packets.",
                                 "Soldier factory, world insertion, collision environment and the entity.load consumer "
                                 "are controlled. The exact payload passed to entity.load is recorded."]},
                     default=str, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
