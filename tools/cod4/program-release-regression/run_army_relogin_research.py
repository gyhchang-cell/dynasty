"""Read existing army lifecycle and dungeon escrow behavior at the retry boundary."""

from copy import deepcopy
from functools import cache
import json
from uuid import UUID

from deadline_loot_inputs import expect, inputs
from release_program import Method, Object
from run_army_native_loot import NATIVE, NativeArmyWorld, NativeSettlement, PLAYER, stack
from run_army_settlement import (
    ARMY, ARMY_SHA, COMMANDER_ID, COMPOUND, DROPS, ENCOUNTER_ID, ITEM_ENTITY, LIVING, LOOT,
    MC, NBT_LIST, REWARD_STACK, ROSTER, SERVER, SERVER_LEVEL, SERVER_PLAYER, SETTLE, STACK,
)
from run_fixture import Cursor


EVENT = "net/minecraftforge/event/entity/player/PlayerEvent$"
LOGOUT = Method(ARMY, "logout", f"(L{EVENT}PlayerLoggedOutEvent;)V")
LOGIN = Method(ARMY, "login", f"(L{EVENT}PlayerLoggedInEvent;)V")
RESPAWN = Method(ARMY, "respawn", f"(L{EVENT}PlayerRespawnEvent;)V")
CLONE = Method(ROSTER, "clone", f"(L{EVENT}Clone;)V")
SESSION = Method(ARMY, "session", f"(L{SERVER_PLAYER};)L{COMPOUND};")
ESCROW = "com/dynasty/dungeon/DungeonRewardReceipt"
DELIVER = Method(ESCROW, "deliver", f"(L{SERVER_PLAYER};)Z")
ESCROW_SAVE = Method(ESCROW, "save", f"()L{COMPOUND};")
ESCROW_LOAD = Method(ESCROW, "load", f"(L{COMPOUND};)L{ESCROW};")
PLAYER_LIST = MC + "server/players/PlayerList"
PLAYER_STORAGE = MC + "world/level/storage/PlayerDataStorage"
ENTITY = MC + "world/entity/Entity"
WORLD_EVENT = "com/dynasty/worldevent/WorldEventInstance"
WORLD_EVENTS = "com/dynasty/worldevent/DynastyWorldEventManager"
DELIVER_EVENT = Method(WORLD_EVENTS, "deliverPending", f"(L{SERVER_LEVEL};L{WORLD_EVENT};)V")
RESOURCE = MC + "resources/ResourceLocation"
RESOURCE_KEY = MC + "resources/ResourceKey"
MENU = MC + "world/inventory/AbstractContainerMenu"
LIFECYCLE = "fixture/Lifecycle"
SOURCE_ID = UUID(int=19)


class PendingCursor(Cursor):
    def __init__(self, pending):
        super().__init__(tuple(pending))
        self.source = pending
        self.current = None

    def take(self):
        self.current = super().take()
        return self.current, self.source[self.current]

    def remove(self):
        del self.source[self.current]


class LifecycleEvaluator(NativeSettlement):
    @cache
    def program(self, method):
        return {pc: (0xB8, raw, f"{LIFECYCLE} / or / (II)I") if op == 0x80 else (op, raw, ref)
                for pc, (op, raw, ref) in super().program(method).items()}

    def invoke(self, method, receiver, values):
        if method.owner == LIFECYCLE:
            return values[0] | values[1]
        return super().invoke(method, receiver, values)

    def dynamic(self, cls, index, stack):
        entry, bootstrap, name_type = cls.scope["cp"][index]
        args = cls.scope["boot"][bootstrap]["arguments"]
        prefix = f"handle 5 {STACK} / "
        if entry == 18 and len(args) == 3 and args[1].startswith(prefix) and " / ()L" in cls.scope["sym"](name_type):
            delegate = Method.from_reference(args[1].removeprefix("handle 5 "))
            expect(not delegate.arguments, "Unexpected unbound escrow method parameters")
            return lambda receiver: self.invoke(delegate, receiver, [])
        return super().dynamic(cls, index, stack)


class Reconnect(NativeArmyWorld):
    def __init__(self, classes, *, online=True, alive=True, inventory=64, modes=()):
        super().__init__(classes, inventory, modes, True, False)
        self.vm = LifecycleEvaluator(classes, self)
        self.player.fields.update(persisted={"DynastyArmyV1": {"Encounter": self.room}},
                                  f_36096_=Object(MENU), uuid=COMMANDER_ID)
        self.room.update(ReturnDimension="minecraft:overworld", ReturnX=12.5, ReturnY=81.0,
                         ReturnZ=-3.5, ReturnYaw=6.0)
        self.online = online
        self.commander_alive = alive
        self.teleports = []
        self.broadcasts = 0
        self.visible_players = []
        self.success = Object(WORLD_EVENT + "$Phase")

    @staticmethod
    def evaluate(method):
        return (method in (LOGOUT, LOGIN, RESPAWN, CLONE, SESSION)
                or (method.owner == ARMY and method.name in {"evacuate", "commander"})
                or (method.owner == ROSTER and method.name == "data")
                or method.owner == ESCROW
                or (method.owner == WORLD_EVENTS and
                    (method == DELIVER_EVENT or method.name.startswith("lambda$deliverPending$")))
                or NativeArmyWorld.evaluate(method))

    def new(self, owner):
        if owner in (NBT_LIST, "java/util/ArrayList"):
            return []
        return super().new(owner)

    def static(self, owner, name, descriptor):
        if (owner, name) == (WORLD_EVENT + "$Phase", "SUCCESS"):
            return self.success
        return super().static(owner, name, descriptor)

    def instance_of(self, value, owner):
        if owner == "java/util/Map$Entry":
            return isinstance(value, tuple) and len(value) == 2
        if owner == "java/util/List":
            return isinstance(value, list)
        return super().instance_of(value, owner)

    def invoke(self, method, receiver, args):
        owner, name = method.owner, method.name
        if owner.startswith(EVENT):
            return receiver.fields[{"getEntity": "player", "getOriginal": "original"}[name]]
        if (owner, name) == ("java/lang/Object", "<init>"):
            return None
        if (owner, name) == (PLAYER, "getPersistentData"):
            return receiver.fields["persisted"]
        if owner == RESOURCE and name == "<init>" and len(args) == 1:
            receiver.fields["path"] = args[0]
            return None
        if (owner, name) == (RESOURCE_KEY, "m_135785_"):
            return args[1]
        if owner == SERVER:
            if name == "m_6846_":
                return Object(PLAYER_LIST)
            if name == "m_129785_":
                return [self.world]
            if name == "m_129783_":
                return self.world
        if (owner, name) in ((PLAYER_LIST, "m_11259_"), (SERVER_LEVEL, "m_46003_"),
                             (SERVER_LEVEL, "m_5788_")):
            return self.player if self.online and args == [COMMANDER_ID] else None
        if owner in (SERVER_LEVEL, MC + "world/level/Level") and name == "m_7654_":
            return self.player.fields["f_8924_"]
        if (owner, name) == (SERVER_PLAYER, "m_8999_"):
            self.army_calls.append("evacuate_called")
            self.location = "return"
            self.teleports.append(list(args[1:]))
            return None
        if (owner, name) == (SERVER_PLAYER, "m_20148_"):
            return receiver.fields["uuid"]
        if (owner, name) == (SERVER_PLAYER, "m_5833_"):
            return receiver.fields.get("spectator", False)
        if (owner, name) == (SERVER_LEVEL, "m_6907_"):
            return self.visible_players
        if (owner, name) == (MENU, "m_38946_"):
            self.broadcasts += 1
            return None
        if (owner, name) == ("java/lang/Iterable", "iterator"):
            return Cursor(receiver)
        if owner == COMPOUND:
            if name == "m_128425_":
                key, typ = args
                expect(typ == 10, "Unexpected Army tag type")
                return isinstance(receiver.get(key), dict)
            if name == "m_6426_":
                return deepcopy(receiver)
            if name == "m_128362_":
                receiver[args[0]] = args[1]
                return None
            if name in ("m_128459_", "m_128457_"):
                return receiver[args[0]]
        if (owner, name) == (STACK, "m_150942_"):
            left, right = (s.fields for s in args)
            return (left["id"], left.get("tag")) == (right["id"], right.get("tag"))
        if name == "removeIf" and owner == "java/util/List":
            before = len(receiver)
            receiver[:] = [x for x in receiver if not args[0](x)]
            return len(receiver) != before
        if owner in (NBT_LIST, "java/util/ArrayList") and name == "<init>" and not args:
            return None
        if name == "forEach" and owner == "java/util/List":
            for item in receiver:
                args[0](item)
            return None
        if owner == "java/util/ArrayList" and name in ("add", "size"):
            return super().invoke(Method("java/util/List", name, method.descriptor), receiver, args)
        if owner == "java/util/List" and name == "stream":
            return list(receiver)
        if owner == "java/util/stream/Stream":
            if name == "filter":
                return [item for item in receiver if args[0](item)]
            if name == "map":
                return [args[0](item) for item in receiver]
            if name == "toList":
                return receiver
            if name == "findFirst":
                return receiver[0] if receiver else None
        if (owner, name) == ("java/util/Optional", "orElse"):
            return receiver if receiver is not None else args[0]
        if (owner, name) == ("java/util/Map", "entrySet"):
            return receiver
        if (owner, name) == ("java/util/Set", "iterator"):
            return PendingCursor(receiver)
        if owner == "java/util/Map$Entry" and name in ("getKey", "getValue"):
            return receiver[0 if name == "getKey" else 1]
        if (owner, name) == ("java/util/Iterator", "remove"):
            receiver.remove()
            return None
        if owner == "java/util/ArrayList" and name == "<init>":
            receiver.extend(args[0])
            return None
        return super().invoke(method, receiver, args)

    def event(self, method, **extra):
        event = Object(method.descriptor[2:-3], {"player": self.player, **extra})
        self.vm.invoke(method, None, [event])

    def submit_one(self, victim_id=SOURCE_ID):
        victim = Object(LIVING, {"uuid": victim_id, "nbt": {"ArmyCommander": COMMANDER_ID,
                                                              "ArmyEncounter": ENCOUNTER_ID}})
        drop = Object(ITEM_ENTITY, {"stack": stack(REWARD_STACK, 2)})
        event = Object(DROPS, {"victim": victim, "drops": [drop]})
        self.vm.invoke(LOOT, None, [event])
        expect(not event.fields["drops"], "Unexpected unprocessed loot event")

    def checkpoint(self):
        return {"forge_data": deepcopy(self.player.fields["persisted"]), "inventory": self.custody()["inventory"],
                "transfers": deepcopy(self.transfers), "rewards": self.army_calls[:], "teleports": self.teleports[:]}


def current_cases(classes):
    logout = Reconnect(classes, modes=("toss_veto",))
    logout.submit_one()
    active = logout.checkpoint()
    logout.event(LOGOUT)
    won = logout.checkpoint()
    expect(logout.room["Phase"] == "WON" and logout.room["Returned"] and "Loot" not in logout.room,
           "Victory-on-logout failed to settle")
    expect(not logout.transfers[0]["in_world"] and won["inventory"] == active["inventory"],
           "Cancellation control delivered rejected items")
    original = logout.player
    clone = Object(SERVER_PLAYER, original.fields | {"persisted": {}})
    logout.player = clone
    logout.event(CLONE, original=original)
    expect(clone.fields["persisted"] == original.fields["persisted"] and
           clone.fields["persisted"]["DynastyArmyV1"] is not original.fields["persisted"]["DynastyArmyV1"],
           "Clone lost state or aliases the old tag")
    logout.event(LOGIN)
    logout.event(RESPAWN)
    expect(logout.checkpoint() == won, "Relogin or respawn unexpectedly replayed the reward")
    yield {"case": "cancelled_logout_victory_stays_consumed_after_clone_login_and_respawn",
           "status": "KNOWN_FAIL", "before": active, "after": won}

    abrupt = Reconnect(classes)
    abrupt.submit_one()
    saved = abrupt.checkpoint()
    abrupt.event(LOGIN)
    expect(abrupt.room["Phase"] == "LOST" and abrupt.room["BossDefeated"]
           and abrupt.room["Loot"] == saved["forge_data"]["DynastyArmyV1"]["Encounter"]["Loot"]
           and abrupt.army_calls == ["evacuate_called"] and not abrupt.transfers,
           "Interrupted ACTIVE recovery drifted")
    yield {"case": "abrupt_restore_of_active_with_boss_receipt_evacuates_without_paying",
           "status": "OBSERVED_POLICY", "before": saved, "after": abrupt.checkpoint()}

    pending = Reconnect(classes)
    pending.submit_one()
    pending.room["Phase"] = "WON"
    record = pending.checkpoint()
    pending.event(LOGIN)
    pending.vm.invoke(SETTLE, None, [pending.player])
    pending.event(RESPAWN)
    expect(pending.room["Returned"] and pending.room["Loot"] and not pending.transfers
           and pending.army_calls == ["evacuate_called"], "WON pending state unexpectedly retries loot")
    yield {"case": "persisted_won_bank_has_no_consumer_even_if_teleport_retried", "status": "KNOWN_FAIL",
           "synthetic_old_won_tag": True, "before": record, "after": pending.checkpoint()}

    offline = Reconnect(classes, online=False)
    offline.room.update(Phase="WON", Returned=True)
    old = offline.checkpoint()
    offline.submit_one()
    expect(offline.checkpoint() == old, "Offline drop mutated inaccessible ledger")
    yield {"case": "offline_commander_has_no_ledger_recipient_and_source_is_cleared",
           "status": "KNOWN_FAIL", "before": old, "after": offline.checkpoint()}

    capped = Reconnect(classes)
    full = [{"id": REWARD_STACK, "count": 1, "tag": {"slot": n}} for n in range(128)]
    capped.room["Loot"] = deepcopy(full)
    capped.submit_one()
    expect(capped.room["Loot"] == full and capped.room["LootReceipts"] == {str(SOURCE_ID): True},
           "Army bank cap no longer marks an unreserved source as consumed")
    capped.room["Loot"].pop()
    capped.submit_one()
    expect(len(capped.room["Loot"]) == 127, "Duplicate event retried a receipt after capacity became free")
    yield {"case": "bank_cap_marks_source_consumed_without_reservation", "status": "KNOWN_FAIL",
           "cap": len(full), "reserved_from_source": 0, "after_freed_slot_and_retry": 127,
           "source_seen": capped.room["LootReceipts"]}


def reference_case(classes):
    world = Reconnect(classes)
    tag = {"fixture_origin": "same original trophy"}
    saved = {"Owner": COMMANDER_ID, "Pending": [{"id": REWARD_STACK, "count": 2, "tag": tag}]}
    world.items[0].fields["tag"] = {"fixture_origin": "different original trophy"}
    receipt = world.vm.invoke(ESCROW_LOAD, None, [saved])
    expect(not world.vm.invoke(DELIVER, receipt, [world.player]), "Full inventory consumed escrow")
    expect(world.vm.invoke(ESCROW_SAVE, receipt, []) == saved, "Full escrow drift")
    other = Object(SERVER_PLAYER, world.player.fields | {"uuid": UUID(int=999)})
    expect(not world.vm.invoke(DELIVER, receipt, [other]), "Wrong owner received escrow")
    world.items[0].fields["count"] = 63
    expect(not world.vm.invoke(DELIVER, receipt, [world.player]), "Unequal NBT merged into the existing trophy")
    world.items[0].fields["tag"] = deepcopy(tag)
    before = world.items[0].fields["count"]
    expect(world.vm.invoke(DELIVER, receipt, [world.player]), "Partial space did not receive escrow")
    held = world.vm.invoke(ESCROW_SAVE, receipt, [])
    added = world.items[0].fields["count"] - before
    expect(held["Pending"] == [{"id": REWARD_STACK, "count": 1, "tag": tag}], "Escrow lost the remaining item")
    restored = world.vm.invoke(ESCROW_LOAD, None, [held])
    world.items[0].fields["count"] = 63
    expect(world.vm.invoke(DELIVER, restored, [world.player]) and not world.vm.invoke(DELIVER, restored, [world.player]),
           "Restored escrow did not deliver exactly once")
    expect(world.vm.invoke(ESCROW_SAVE, restored, []) == {"Owner": COMMANDER_ID, "Pending": []}
           and world.broadcasts == 2 and not world.transfers, "Escrow finish had side effects")
    return {"case": "dungeon_existing_escrow_full_partial_reconnect_repeated_and_wrong_owner",
            "status": "PASS", "initial": saved, "partial": held,
            "final": world.vm.invoke(ESCROW_SAVE, restored, []), "broadcasts": world.broadcasts,
            "inventory_delta_at_partial": added}


def offline_pool_reference(classes):
    world = Reconnect(classes, inventory=63)
    player = world.player
    other = Object(SERVER_PLAYER, player.fields | {"uuid": UUID(int=999)})
    escrow = {COMMANDER_ID: [stack(REWARD_STACK, 2)]}
    event = Object(WORLD_EVENT, {"phase": world.success, "rewardGranted": True, "pendingRewards": escrow})
    samples = {}
    for case, level_players, spectator, alive, remaining in (
        ("owner_absent_from_event_dimension", [other], False, True, 2),
        ("owner_is_spectator", [player], True, True, 2),
        ("owner_not_alive", [player], False, False, 2),
        ("owner_returns_to_event_dimension", [player], False, True, 1),
        ("owner_frees_slot_and_claim_finishes", [player], False, True, 0),
        ("repeat_after_completion", [player], False, True, 0),
    ):
        if case == "owner_frees_slot_and_claim_finishes":
            world.items[0].fields["count"] = 63
        world.visible_players = level_players
        player.fields["spectator"] = spectator
        world.commander_alive = alive
        world.vm.invoke(DELIVER_EVENT, None, [world.world, event])
        actual = sum(s.fields["count"] for s in escrow.get(COMMANDER_ID, []))
        expect(actual == remaining, f"Offline escrow consumption mismatch: {case}")
        samples[case] = {"remaining": actual, "owner_still_indexed": COMMANDER_ID in escrow,
                         "menu_broadcasts_so_far": world.broadcasts}
    expect(not escrow and world.broadcasts == 2 and not world.transfers, "Offline pool replayed or tossed items")
    return {"status": "PASS", "samples": samples,
            "sources": ["DynastyWorldEventManager.deliverPending", "DynastyWorldEventManager.lambda$deliverPending$15"]}


def persisted_boundaries(classes, reference):
    def offset(method, term, exact=False):
        [row] = [ins["offset"] for ins in classes[method.owner].method_body(method)
                 if (ins.get("constant") == term if exact else term in ins.get("constant", ""))]
        return row

    leave = Method(PLAYER_LIST, "m_11286_", f"(L{SERVER_PLAYER};)V")
    save = Method(PLAYER_LIST, "m_6765_", f"(L{SERVER_PLAYER};)V")
    storage = Method(PLAYER_STORAGE, "m_78433_", f"(L{PLAYER};)V")
    entity = Method(ENTITY, "m_20240_", f"(L{COMPOUND};)L{COMPOUND};")
    player = Method(PLAYER, "m_7380_", f"(L{COMPOUND};)V")
    logout_pc = offset(leave, " / firePlayerLoggedOut / ")
    save_pc = offset(leave, f"{PLAYER_LIST} / m_6765_ / ")
    expect(logout_pc < save_pc, "Forge PlayerList no longer posts logout before invoking save")
    initial, partial = (reference[k]["Pending"][0]["count"] for k in ("initial", "partial"))
    credited = reference["inventory_delta_at_partial"]
    conservation = {}
    for inv, delta in (("old", 0), ("new", credited)):
        for pending_state, remainder in (("old", initial), ("new", partial)):
            conservation[f"{inv}_inventory_{pending_state}_pending"] = delta + remainder - initial
    expect(conservation == {"old_inventory_old_pending": 0, "old_inventory_new_pending": -1,
                           "new_inventory_old_pending": 1, "new_inventory_new_pending": 0},
           "Unexpected custody balance at simulated save boundaries")
    return {"logout_then_player_save_pc": [logout_pc, save_pc],
            "player_data_and_advancement_separate_calls_pc": [
                offset(save, f"{PLAYER_STORAGE} / m_78433_ / "), offset(save, " / m_135991_ / ")],
            "compressed_write_and_file_replace_pc": [offset(storage, " / m_128944_ / "),
                                                     offset(storage, " / m_137462_ / ")],
            "player_nbt_serialization": {"forge_data_pc": offset(entity, "ForgeData"),
                                         "entity_calls_additional_player_nbt_pc": offset(entity, " / m_7380_ / "),
                                         "inventory_key_pc": offset(player, "Inventory", exact=True)},
            "synthetic_split_snapshot_net_quantity_delta": conservation}


def main():
    native = NATIVE | {
        PLAYER_LIST: "d7f410a1fe9eb05185b9bd59b49bea8cf9cd24069730951b94b665b64e9b4653",
        PLAYER_STORAGE: "1edb232239c15ab67c84c0a893d82fd8e240838ecd0c65933e74b82b3a618df2",
        ENTITY: "4701eaf96a2590af14040385e0c90c0e8b3ef47d74c12c582cb3d489b5864f08",
    }
    classes, binding = inputs({ARMY, ROSTER, ESCROW, WORLD_EVENTS, WORLD_EVENT}, native)
    expect(binding["shared_executed_class_sha256"][ARMY] == ARMY_SHA, "Army class drift")
    current = list(current_cases(classes))
    reference = reference_case(classes)
    print(json.dumps({
        "scope": "COD6 6.14 persistent reward custody and relogin boundaries",
        "binding": binding, "persistence": persisted_boundaries(classes, reference),
        "army": current, "reference": reference, "event_dimension_and_offline_pool_reference": offline_pool_reference(classes),
        "native_game_status": "NOT_RUN", "production_writes": 0, "formal_reference_credit": 0,
        "limits": [
            "Packaged Army and Dungeon methods run in an isolated instruction evaluator. World/listener policy, "
            "player persisted-tag snapshots and teleport targets are modeled.",
            "This does not exercise disk writes or abrupt power-loss atomicity across save files.",
        ],
    }, indent=2, default=str))


if __name__ == "__main__":
    main()
