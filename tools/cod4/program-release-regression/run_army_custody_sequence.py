"""Follow original Army drops through death capture, settlement, and respawn."""

from copy import deepcopy
from functools import cache
import json
from uuid import UUID

from deadline_loot_inputs import expect, inputs
from release_program import Method, Object
from run_army_first_kill_research import (
    BOSS, DAMAGE, FIRST, FLAG, POST_DEATH, FirstKillWorld, first_kill_table,
)
from run_army_native_loot import INVENTORY, LEVEL, NATIVE, PLAYER, REWARD_OTHER, stack
from run_army_relogin_research import CLONE, LOGIN, LOGOUT, PLAYER_LIST, RESPAWN, LifecycleEvaluator
from run_army_settlement import (
    ARMY, COMMANDER_ID, COMPOUND, DROPS, ENCOUNTER_ID, FORGE_HOOKS, ITEM_ENTITY, LIVING,
    LOOT, MC, REWARD_STACK, ROSTER, SERVER, SERVER_LEVEL, SERVER_PLAYER, SETTLE,
)
from run_gift_forge_toss import EVENT_BUS, TOSS_EVENT


COLLECT = Method(LIVING, "m_6668_", f"(L{DAMAGE};)V")
VANILLA_SPAWN = Method(LIVING, "lambda$dropAllDeathLoot$5", f"(L{ITEM_ENTITY};)V")
PLAYER_DROP_EQUIPMENT = Method(PLAYER, "m_5907_", "()V")
DROP_ALL = Method(INVENTORY, "m_36071_", "()V")
COPY_INVENTORY = Method(INVENTORY, "m_36006_", f"(L{INVENTORY};)V")
RESTORE = Method(SERVER_PLAYER, "m_9015_", f"(L{SERVER_PLAYER};Z)V")
TELEPORT = Method(SERVER_PLAYER, "m_8999_", f"(L{SERVER_LEVEL};DDDFF)V")
PICKUP = Method(ITEM_ENTITY, "m_6123_", f"(L{PLAYER};)V")
PLAYER_TICK_EVENT = "net/minecraftforge/event/TickEvent$PlayerTickEvent"
PLAYER_TICK = Method(ARMY, "tick", f"(L{PLAYER_TICK_EVENT};)V")
TICK_PHASE = "net/minecraftforge/event/TickEvent$Phase"
RESOURCE_KEY = MC + "resources/ResourceKey"
TRAVEL = Method(FORGE_HOOKS, "onTravelToDimension", f"(L{MC}world/entity/Entity;L{RESOURCE_KEY};)Z")
ENTITY = MC + "world/entity/Entity"
MOB = MC + "world/entity/Mob"
SERVER_CONNECTION = MC + "server/network/ServerGamePacketListenerImpl"
RULES = MC + "world/level/GameRules"
FORGE_FACTORY = "net/minecraftforge/event/ForgeEventFactory"
EQUIPMENT_DISPATCH = Method("fixture/ArmyDeath", "dropEquipment", f"(L{LIVING};)V")
EQUIPMENT_TOSS = Method("fixture/ArmyDeath", "captureEquipment",
                        f"(L{PLAYER};L{MC}world/item/ItemStack;ZZ)L{ITEM_ENTITY};")
FUTURE_ENCOUNTER = UUID(int=501)
LATE_SOURCE = UUID(int=502)
FORGE_INPUTS = NATIVE | {
    LIVING: "c94e3d005eda50b88fa4263659b047990fb951d2feb243b31230eb8a7db436b4",
    PLAYER_LIST: "d7f410a1fe9eb05185b9bd59b49bea8cf9cd24069730951b94b665b64e9b4653",
    SERVER: "b17048a491333101c19abc68b7b4a6094612b1a823d8d0590ca706892c873930",
    ENTITY: "4701eaf96a2590af14040385e0c90c0e8b3ef47d74c12c582cb3d489b5864f08",
    MOB: "691fc1bc8cf6278f41c05350bda909585e21d04cccdb47ef7faed8287d46feb3",
    ITEM_ENTITY: "b9ec70c30bc12a05a40a869c5527dd7e90006bd8d292b48697eef3e6460ff283",
    SERVER_CONNECTION: "8bcf74fa649eeec89b4f22726da82f64db2d7e6dbc05e96e300e349daca04649",
}


class InterruptedToss(Exception):
    """The fixture stops an external callback after an earlier stack was added."""


class CustodyEvaluator(LifecycleEvaluator):
    @cache
    def program(self, method):
        body = super().program(method)
        if method == PLAYER_TICK:
            # The bounded replay supplies a positive tick counter. The VM
            # already implements remainder for integral long operands.
            return {pc: (0x71 if op == 0x70 else op, raw, ref) for pc, (op, raw, ref) in body.items()}
        # The base evaluator invokes by the declared class. Resolve the
        # two virtual dispatch sites at the actor boundary explicitly.
        sources = {
            COLLECT: (f"{LIVING} / m_5907_ / ()V", EQUIPMENT_DISPATCH),
            DROP_ALL: (f"{PLAYER} / m_7197_ / ", EQUIPMENT_TOSS),
        }
        if method not in sources:
            return body
        source, target = sources[method]
        pc, = [pc for pc, (op, _, ref) in body.items() if op == 0xB6 and source in str(ref)]
        return body | {pc: (0xB8, body[pc][1], f"{target.owner} / {target.name} / {target.descriptor}")}


class CustodyWorld(FirstKillWorld):
    def __init__(self, classes, rewards, *, initial=63, keep=False, modes=()):
        super().__init__(classes, first_records=rewards, inventory=initial, modes=modes)
        self.keep = keep
        self.vm = CustodyEvaluator(classes, self)
        self.player.fields.update(f_36093_=self.inventory, f_20889_=0, f_36078_=0,
                                  f_36079_=0, f_36080_=0.0, nbt={})
        self.victim.fields.update(f_20889_=100)
        self.drop_payload = []
        self.source_veto = None
        self.world_from_death = []
        self.steps = []
        self.level_visible = True
        self.tick = 1400
        self.return_policy = None
        self.return_world = Object(SERVER_LEVEL)
        self.return_attempts = 0
        self.interrupt_toss = False
        self.phase_end = Object(TICK_PHASE)
        self.arena_key = Object(RESOURCE_KEY)
        self.return_key = Object(RESOURCE_KEY)
        self.pickup_policy = 0

    @staticmethod
    def evaluate(method):
        if method == TRAVEL or method.owner == FORGE_HOOKS and method.name == "getLootingLevel":
            return False
        return (method in (COLLECT, VANILLA_SPAWN, PLAYER_DROP_EQUIPMENT, DROP_ALL, COPY_INVENTORY, PLAYER_TICK)
                or FirstKillWorld.evaluate(method))

    def static(self, owner, name, descriptor):
        if (owner, name) == (TICK_PHASE, "END"):
            return self.phase_end
        if (owner, name) == (ARMY, "DIM"):
            return self.arena_key
        return super().static(owner, name, descriptor)

    def checkpoint_items(self):
        return self.custody()["inventory"][REWARD_STACK]

    def tick_step(self, event, **data):
        self.steps.append({"event": event, "tick": self.tick, "location": self.location,
                           "phase": self.room["Phase"], "inventory": self.checkpoint_items(), **data})

    def invoke(self, method, receiver, args):
        owner, name = method.owner, method.name
        if (owner, name) == (LIVING, "captureDrops"):
            old = self.captured
            self.captured = args[0]
            return old
        if owner == LIVING and name in ("m_6125_", "m_7625_", "m_7472_", "m_21226_", "m_5907_"):
            if name == "m_6125_":
                return receiver is not self.player
            if name == "m_7472_":
                self.captured.extend(self.drop_payload)
            return None
        if method == EQUIPMENT_DISPATCH:
            if args[0] is self.player:
                self.vm.invoke(PLAYER_DROP_EQUIPMENT, args[0], [])
            return None
        if owner == PLAYER and name == "m_36345_":
            return None
        if method == EQUIPMENT_TOSS:
            expect(args[0] is self.player and self.captured is not None, "Equipment had no death capture")
            original = args[1]
            dropped = Object(ITEM_ENTITY, {"stack": deepcopy(original), "vanilla_equipment": True})
            self.captured.append(dropped)
            return dropped
        if owner in (PLAYER, SERVER_PLAYER) and name == "m_150109_":
            return receiver.fields["f_36093_"]
        if owner == PLAYER and name == "m_20148_":
            return receiver.fields["uuid"]
        if owner == ITEM_ENTITY and name == "m_9236_":
            return self.world
        if (owner, name) == (FORGE_FACTORY, "onItemPickup"):
            return self.pickup_policy
        if owner == SERVER_PLAYER and name == "m_36344_":
            return 0
        if owner == SERVER_PLAYER and name == "m_36397_":
            return None
        if method == TELEPORT and self.return_policy is not None:
            self.return_attempts += 1
            return self.vm.run(TELEPORT, receiver, args)
        if owner == SERVER_PLAYER and name in ("m_9213_", "m_8127_"):
            return None
        if method == TRAVEL:
            expect(args == [self.player, self.return_key], "Unexpected dimension request")
            return self.return_policy
        if owner == SERVER and name == "m_129880_" and self.return_policy is not None:
            return self.return_world
        if owner in (LEVEL, SERVER_LEVEL) and name == "m_46472_":
            return self.arena_key if receiver is self.world and self.location == "arena" else self.return_key
        if (owner, name) == (COMPOUND, "m_128423_"):
            return receiver.get(args[0])
        if (owner, name) == (FORGE_FACTORY, "onPlayerClone"):
            new, original, death = args
            expect(death, "Restore did not flag the death Clone callback")
            self.vm.invoke(CLONE, None, [Object(CLONE.descriptor[2:-3], {"player": new, "original": original})])
            return None
        if owner == INVENTORY and name == "m_6643_":
            return sum(map(len, receiver.fields["f_35979_"]))
        if owner == INVENTORY and name == "m_6836_":
            pos, item = args
            for slots in receiver.fields["f_35979_"]:
                if pos < len(slots):
                    slots[pos] = item
                    return None
                pos -= len(slots)
            raise ValueError("Inventory copy outside fixture")
        if owner == "java/util/List" and name == "set":
            old = receiver[args[0]]
            receiver[args[0]] = args[1]
            return old
        if (owner, name) == (LIVING, "m_9236_") and receiver is self.player:
            return self.world
        if (owner, name) == (LEVEL, "m_46469_"):
            return Object(RULES)
        if (owner, name) == (RULES, "m_46207_"):
            return self.keep if args[0] == "f_46133_" else True
        if (owner, name) == (LEVEL, "m_7967_") and not args[0].fields.get("captured_before_event"):
            value = args[0].fields["stack"]
            self.world_from_death.append({"item": value.fields["id"], "count": value.fields["count"]})
            return True
        if (owner, name) == (FORGE_HOOKS, "getLootingLevel"):
            return 0
        if (owner, name) == (DAMAGE, "m_7639_"):
            return None
        if (owner, name) == (EVENT_BUS, "post") and args[0].type_name == DROPS:
            event = args[0]
            offered = event.fields["drops"]
            self.tick_step("drops_offered", count=sum(e.fields["stack"].fields["count"] for e in offered))
            ran = self.source_veto != "before_army"
            if ran:
                self.vm.invoke(LOOT, None, [event])
            self.tick_step("drops_after_army", count=len(offered), army_listener_ran=ran,
                           receipt_count=len(self.room.get("LootReceipts", {})),
                           bank_count=sum(s["count"] for s in self.room.get("Loot", [])))
            return self.source_veto is not None
        if (owner, name) == (EVENT_BUS, "post") and args[0].type_name == TOSS_EVENT and self.interrupt_toss:
            raise InterruptedToss()
        if (owner, name) == ("java/util/Collection", "forEach"):
            for element in receiver:
                args[0](element)
            return None
        if (owner, name) == (SERVER_LEVEL, "m_46003_") and args == [COMMANDER_ID]:
            return self.player if self.level_visible else None
        return super().invoke(method, receiver, args)

    def death(self, actor):
        expect(not self.vm.invoke(POST_DEATH, None, [actor, Object(DAMAGE)]), "Fixture death unexpectedly cancelled")
        self.tick_step("commander_death_receipt" if actor is self.player else "boss_death_receipt")

    def collect(self, actor, quantity=0, *, tag=None):
        offered = stack(REWARD_STACK, quantity)
        if tag is not None:
            offered.fields["tag"] = deepcopy(tag)
        self.collect_stacks(actor, [offered] if quantity else [])

    def collect_stacks(self, actor, stacks):
        self.drop_payload = [Object(ITEM_ENTITY, {"stack": value}) for value in stacks]
        self.vm.invoke(COLLECT, actor, [Object(DAMAGE)])

    def empty_player(self, uuid):
        old = self.player
        new = Object(SERVER_PLAYER, old.fields | {"persisted": {}, "uuid": uuid})
        new_items = [self.empty] * 36
        new_inv = Object(INVENTORY, self.inventory.fields | {
            "f_35974_": new_items, "f_35979_": [new_items, [self.empty] * 4, [self.empty]], "f_35978_": new,
        })
        new.fields["f_36093_"] = new_inv
        return new, new_items, new_inv

    def reload_dead_snapshot(self):
        self.event(LOGOUT)
        new, items, inventory = self.empty_player(self.player.fields["uuid"])
        new.fields["persisted"] = deepcopy(self.player.fields["persisted"])
        for before, after in zip(self.inventory.fields["f_35979_"], inventory.fields["f_35979_"], strict=True):
            after[:] = deepcopy(before)
        self.player, self.items, self.inventory = new, items, inventory
        self.room = new.fields["persisted"]["DynastyArmyV1"]["Encounter"]
        self.tick += 1
        self.event(LOGIN)
        self.tick_step("dead_snapshot_login_before_respawn")
        expect(self.checkpoint_items() == 3 and not self.room.get("Returned") and not self.transfers,
               "Reloading a dead won snapshot changed custody before respawn")

    def clone_inventory(self):
        old = self.player
        new, new_items, new_inv = self.empty_player(old.fields["uuid"])
        # Bound the death-specific inventory branch and the Forge persistent
        # data / Clone branch. Other player restoration is outside this replay.
        self.vm.execute(RESTORE, {0: new, 1: old, 2: False}, 123, stop_before=189)
        self.vm.execute(RESTORE, {0: new, 1: old, 2: False}, 296, stop_before=343)
        self.player, self.items, self.inventory = new, new_items, new_inv
        self.room = new.fields["persisted"]["DynastyArmyV1"]["Encounter"]
        self.commander_alive = True
        self.tick += 1
        self.event(RESPAWN)
        self.tick_step("respawn_after_clone")


def simultaneous_deaths(classes, rewards):
    for boss_first, keep, relog_before_respawn, expected in (
        (True, False, False, 0), (False, False, False, 0),
        (False, True, False, 3), (False, False, True, 0),
    ):
        w = CustodyWorld(classes, rewards, initial=0, keep=keep)
        w.items[:] = [stack("minecraft:stick", 1), *([w.empty] * 35)]
        for actor in ((w.victim, w.player) if boss_first else (w.player, w.victim)):
            w.death(actor)
            if actor is w.player:
                w.commander_alive = False
            w.collect(actor, 2 if actor is w.victim else 0)
        expect(w.room["Phase"] == "ACTIVE" and w.room["CommanderDefeated"] and w.room["BossDefeated"],
               "Dual death did not preserve both receipts until settlement")
        expect(w.world_from_death == ([] if keep else [{"item": "minecraft:stick", "count": 1}]),
               "Ordinary cleanup of preexisting inventory changed")
        w.vm.invoke(SETTLE, None, [w.player])
        w.tick_step("end_tick_settled")
        expect(w.room["Phase"] == "WON" and not w.room.get("Returned")
               and w.checkpoint_items() == 3 and not w.room.get("Loot") and not w.transfers,
               "Dead player's original inventory did not receive both trophy routes")
        if relog_before_respawn:
            w.reload_dead_snapshot()
        w.clone_inventory()
        w.event(LOGIN)
        expect(w.checkpoint_items() == expected and w.room["Returned"] and not w.room.get("Loot")
               and "award:army_clear_rebel_general" in w.army_calls and not w.transfers
               and w.player.fields["persisted"]["PlayerPersisted"][FLAG],
               "Respawn or login retained an unexpected trophy balance")
        yield {"boss_first": boss_first, "keep_inventory": keep, "old_inventory_after_settle": 3,
               "new_inventory_after_login": expected, "original_equipment_drops": w.world_from_death,
               "first_kill_flag_in_replacement_player": True, "dead_snapshot_login_injected": relog_before_respawn,
               "steps": w.steps}


def late_callbacks(classes):
    sequences = {
        "ordinary_untagged": (True, True, False, True, "arena", 0, 1),
        "won_online_same_encounter": (True, True, False, False, "return", 1, 0),
        "won_fallback_lookup_same_encounter": (False, True, False, False, "return", 1, 0),
        "won_removed_owner": (False, False, False, False, "return", 0, 0),
        "won_new_encounter_same_owner": (True, True, True, False, "return", 0, 0),
    }
    for name, (online, visible, changed, ordinary, location, transported, world_drop) in sequences.items():
        w = CustodyWorld(classes, {}, initial=64, modes=("allow",))
        if not ordinary:
            w.death(w.victim)
            w.event(LOGOUT)
        w.online, w.level_visible = online, visible
        if changed:
            w.room.update(Id=FUTURE_ENCOUNTER, Phase="PREPARE")
        payload = {} if ordinary else {"ArmyCommander": COMMANDER_ID, "ArmyEncounter": ENCOUNTER_ID}
        late = Object(LIVING, {"uuid": LATE_SOURCE, "nbt": payload, "f_20889_": 100})
        w.collect(late, 1)
        expect(w.location == location and len(w.transfers) == transported and len(w.world_from_death) == world_drop
               and (str(LATE_SOURCE) in w.room.get("LootReceipts", {})) == bool(transported),
               f"Unexpected ownership boundary: {name}")
        if transported:
            expect(w.transfers[0]["in_world"] and w.transfers[0]["location"] == "return",
                   "Late same-encounter reward did not follow the current player")
            expect("thrower" not in w.created.fields, "Late toss unexpectedly recorded a thrower")
        if not online and not visible:
            w.online = w.level_visible = True
            w.event(LOGIN)
            expect(not w.transfers and w.checkpoint_items() == 64, "Login recovered a destroyed source")
        yield {"case": name, "steps": w.steps, "tosses": w.transfers,
               "thrower_tagged": bool(transported and w.created.fields.get("thrower")),
               "ordinary_world_spawns": w.world_from_death}


def late_refused_and_repeated(classes):
    for policy in ("toss_veto", "join_veto"):
        w = CustodyWorld(classes, {}, initial=64, modes=(policy,))
        w.death(w.victim)
        w.event(LOGOUT)
        w.collect(w.victim, 1)
        expect(w.room["Phase"] == "WON" and str(w.victim.fields["uuid"]) in w.room["LootReceipts"]
               and not w.room.get("Loot") and len(w.transfers) == 1 and not w.transfers[0]["in_world"],
               "Late refusal did not leave an already-seen source")
        w.items[0].fields["count"] = 63
        w.collect(w.victim, 1)
        w.event(LOGIN)
        expect(w.checkpoint_items() == 63 and len(w.transfers) == 1 and not w.world_from_death,
               "Freed capacity replayed a late refused source")
        yield {"injected_policy": policy, "source_marked_seen": True, "remaining_escrow": 0,
               "delivered_after_repeat": 0, "tosses": w.transfers, "steps": w.steps}


def drop_veto_orders(classes):
    for order in ("before_army", "after_army"):
        w = CustodyWorld(classes, {}, initial=63)
        w.death(w.victim)
        w.source_veto = order
        w.collect(w.victim, 1)
        expected = 64 if order == "after_army" else 63
        w.vm.invoke(SETTLE, None, [w.player])
        w.tick_step("end_tick_settled")
        expect(w.checkpoint_items() == expected and w.room["Phase"] == "WON"
               and not w.world_from_death and not w.transfers, "Forge drop veto order drifted")
        yield {"modeled_veto_order": order, "inventory_after_settle": expected, "steps": w.steps}


def exit_orders(classes):
    for source in ("logout", "throttled_player_tick", "eligible_out_of_dimension_player_tick"):
        w = CustodyWorld(classes, {}, initial=63)
        w.death(w.victim)
        w.collect(w.victim, 1)
        if source == "logout":
            w.event(LOGOUT)
        else:
            # The controlled dimension change is observed before ServerTick.END.
            w.player.fields["f_19797_"] = 10 if source == "eligible_out_of_dimension_player_tick" else 11
            w.location = "external"
            w.vm.invoke(PLAYER_TICK, None, [Object(PLAYER_TICK_EVENT, {"player": w.player, "phase": w.phase_end})])
        w.tick_step("exit_callback_returned")
        w.vm.invoke(SETTLE, None, [w.player])
        w.tick_step("end_tick_settled")
        w.event(LOGIN)
        lost = source == "eligible_out_of_dimension_player_tick"
        expect(w.room["Phase"] == ("LOST" if lost else "WON") and w.checkpoint_items() == (63 if lost else 64)
               and bool(w.room.get("Loot")) == lost and not w.transfers, f"Exit priority changed: {source}")
        yield {"case": source, "steps": w.steps, "bank_after_login": w.room.get("Loot", [])}


def vetoed_return(classes):
    w = CustodyWorld(classes, {}, initial=63)
    w.death(w.victim)
    w.collect(w.victim, 1)
    w.return_policy = False
    w.event(LOGOUT)
    w.tick_step("native_travel_rejected")
    expect(w.return_attempts == 1 and w.room["Returned"] and w.location == "arena"
           and w.checkpoint_items() == 64, "Returned flag did not expose denied dimension transfer")
    w.event(LOGIN)
    w.event(RESPAWN)
    expect(w.return_attempts == 1, "A marked return was retried unexpectedly")
    return {"injected_forge_policy": "deny", "returned_flag": w.room["Returned"],
            "location_after_login_and_respawn": w.location, "return_attempts": w.return_attempts,
            "inventory_after_settle": w.checkpoint_items(), "steps": w.steps}


def offhand_capacity_cases(classes):
    for case, same_tag, quantity, modes, remaining, admitted in (
        ("full_main_slots_compatible_offhand", True, 1, (), 0, 0),
        ("full_main_slots_incompatible_offhand", False, 1, ("allow",), 1, 1),
        ("full_main_slots_partial_offhand_join_declined", True, 2, ("join_veto",), 1, 0),
    ):
        w = CustodyWorld(classes, {}, initial=64, modes=modes)
        offhand = stack(REWARD_STACK, 63)
        offhand_tag = {"origin": "existing"}
        offhand.fields["tag"] = offhand_tag
        w.inventory.fields["f_35979_"][2][0] = offhand
        w.death(w.victim)
        w.collect(w.victim, quantity, tag=offhand_tag if same_tag else {"origin": "new"})
        w.vm.invoke(SETTLE, None, [w.player])
        inserted = offhand.fields["count"] - 63
        admitted_count = sum(t["count"] for t in w.transfers if t["in_world"])
        thrown_count = sum(t["count"] for t in w.transfers)
        expect(w.room["Phase"] == "WON" and inserted == quantity - remaining and thrown_count == remaining
               and admitted_count == admitted and offhand.fields["tag"] == offhand_tag,
               f"Unexpected stack capacity result: {case}")
        yield {"case": case, "offered": quantity, "merged": inserted, "tossed": thrown_count,
               "admitted": admitted_count, "unaccounted": quantity - inserted - admitted_count,
               "steps": w.steps, "deliveries": w.transfers}


def partial_bank_receipt(classes):
    w = CustodyWorld(classes, {}, initial=63)
    w.room["Loot"] = [{"id": "minecraft:cobblestone", "count": 1, "tag": {"seed": i}} for i in range(127)]
    accepted = stack(REWARD_STACK, 1)
    rejected = stack(REWARD_STACK, 2)
    w.collect_stacks(w.victim, [accepted, rejected])
    saved = w.room["Loot"][-1]
    expect(len(w.room["Loot"]) == 128 and saved == accepted.fields
           and w.room["LootReceipts"] == {str(w.victim.fields["uuid"]): True}
           and not w.world_from_death, "A partially banked source was not consumed")
    w.room["Loot"].pop(0)
    w.collect_stacks(w.victim, [rejected])
    expect(len(w.room["Loot"]) == 127 and w.room["Loot"][-1] == accepted.fields and not w.world_from_death,
           "Space becoming available replayed a consumed source")
    return {"offered": 3, "banked": saved["count"], "unaccounted": rejected.fields["count"],
            "bank_slots_after_free_and_same_source_retry": len(w.room["Loot"]), "steps": w.steps}


def interrupted_after_first_stack(classes):
    w = CustodyWorld(classes, {}, initial=63, modes=("allow",))
    w.death(w.victim)
    w.collect_stacks(w.victim, [stack(REWARD_STACK, 1), stack(REWARD_OTHER, 2)])
    before = deepcopy(w.room["Loot"])
    w.interrupt_toss = True
    try:
        w.vm.invoke(SETTLE, None, [w.player])
    except InterruptedToss:
        w.tick_step("external_callback_interrupted_second_stack")
    else:
        raise ValueError("Fixture did not reach the second stack's callback")
    expect(w.room["Phase"] == "WON" and w.room["Loot"] == before and w.checkpoint_items() == 64
           and not w.room.get("Returned") and "award:army_clear_rebel_general" not in w.army_calls,
           "Interrupted settlement no longer leaves ambiguous credit")
    w.interrupt_toss = False
    w.event(LOGIN)
    w.vm.invoke(SETTLE, None, [w.player])
    w.tick_step("relogin_did_not_retry")
    expect(w.room["Returned"] and w.room["Loot"] == before and w.checkpoint_items() == 64
           and not w.transfers and not w.section_entries, "Closed settlement was replayed")
    return {"bank_before_and_after": before, "first_item_already_in_inventory": 1, "second_item_admitted": 0,
            "success_advancement_called": "award:army_clear_rebel_general" in w.army_calls, "steps": w.steps}


def pickup_eligibility(classes):
    for case, delay, owner, decision, expected in (
        ("pickup_delay_blocks_other_player", 40, None, 0, 0),
        ("unowned_late_toss_reaches_other_players_inventory", 0, None, 0, 1),
        ("targeted_item_denies_the_other_player", 0, COMMANDER_ID, 0, 0),
        ("pickup_event_veto_denies_the_other_player", 0, None, -1, 0),
    ):
        w = CustodyWorld(classes, {}, initial=64, modes=("allow",))
        w.death(w.victim)
        w.event(LOGOUT)
        w.collect(w.victim, 1)
        original = w.created
        expect(w.transfers[0]["in_world"] and original.fields["f_265881_"] is None,
               "Original admitted reward unexpectedly targets a particular player")
        if owner is not None:
            original.fields["f_265881_"] = owner
        original.fields["f_31986_"] = delay
        other, other_items, _ = w.empty_player(UUID(int=503))
        other_items[0] = stack(REWARD_STACK, 63)
        w.pickup_policy = decision
        w.vm.execute(PICKUP, {0: original, 1: other}, 0, stop_before=103)
        inserted = other_items[0].fields["count"] - 63
        expect(inserted == expected and original.fields["stack"].fields["count"] == 1 - expected,
               f"Physical pickup eligibility changed: {case}")
        yield {"case": case, "delay": delay, "target": str(owner) if owner else None,
               "injected_forge_pickup_result": decision, "other_player_inserted": inserted}


def static_order(classes):
    def method(owner, name, descriptor=None):
        [row] = [m for m in classes[owner].scope["methods"] if m["name"] == name
                 and (descriptor is None or m["descriptor"] == descriptor)]
        return row["instructions"]

    def row_at(rows, pc, *fragments):
        [row] = [row for row in rows if row["offset"] == pc]
        expect(all(fragment in row.get("constant", "") for fragment in fragments),
               f"Instruction drift at {pc}: {fragments}")
        return {"offset": pc, "op": row["op"], "target": row.get("constant", ""), "operand": row["operands_hex"]}

    def anchors(owner, name, locations, descriptor=None):
        return [row_at(method(owner, name, descriptor), pc, *fragments) for pc, *fragments in locations]

    discard = method(ENTITY, "m_146870_")
    expect(len(discard) == 4 and discard[-1]["op"] == "return", "Changed discard body")
    expect(not any(m["name"] in ("m_146870_", "m_142687_") for m in classes[MOB].scope["methods"]),
           "Mob override must be examined before classifying discard")
    restore = method(SERVER_PLAYER, RESTORE.name, RESTORE.descriptor)
    [skip_copy] = [r for r in restore if r["offset"] == 143]
    expect(skip_copy["op"] == "op_99" and skip_copy["operands_hex"] == "002e", "Changed respawn-copy guard")
    item_constructors = [row for m in classes[ITEM_ENTITY].scope["methods"] if m["name"] == "<init>"
                         and m["descriptor"] != f"(L{ITEM_ENTITY};)V" for row in m["instructions"]]
    expect(not any("f_265881_" in row.get("constant", "") for row in item_constructors), "Item constructor targets an owner")
    return {
        "ordinary_living_death": anchors(LIVING, "m_6667_", [(2, "onLivingDeath"), (162, "m_6668_")]),
        "player_death": anchors(SERVER_PLAYER, "m_6667_", [(9, "onLivingDeath"), (214, "m_6668_")]),
        "loot_collection_before_world_publication": anchors(
            LIVING, COLLECT.name, [(20, "captureDrops"), (77, "m_5907_"), (86, "captureDrops"),
                                   (108, "onLivingDrops"), (122, "forEach")]),
        "server_end_after_world_ticks": anchors(SERVER, "m_5705_", [(21, "m_5703_"), (202, "onPostServerTick")]),
        "logout_before_save_and_removal": anchors(PLAYER_LIST, "m_11286_", [
            (1, "firePlayerLoggedOut"), (18, "m_6765_"), (78, "m_143261_"), (141, "Map / remove")]),
        "load_before_login_reannounce": anchors(PLAYER_LIST, "m_11261_", [
            (69, "m_11224_"), (1164, "firePlayerLoggedIn")]),
        "death_respawn_packet": anchors(SERVER_CONNECTION, "m_6272_", [
            (120, "m_21223_"), (125,), (141,), (142, "m_11236_")]),
        "player_inventory_write": anchors(PLAYER, "m_7380_", [(11, "Inventory"), (25, "m_36026_")]),
        "player_inventory_read": anchors(PLAYER, "m_7378_", [(17, "Inventory"), (31, "m_36035_")]),
        "living_health_read": anchors(LIVING, "m_7378_", [(144, "Health"), (150, "m_21153_")]),
        "phase_closed_before_discard_before_payout": anchors(ARMY, "finish", [
            (41, "m_128359_"), (94, "m_146870_"), (187, "m_146870_"), (330, "grantFirstKill"),
            (404, "deliver"), (411, "Loot"), (414, "m_128473_"), (643, "evacuate")]),
        "cleanup_removal_instead_of_death": [row_at(discard, 1, "DISCARDED"), row_at(discard, 4, "m_142687_")],
        "receipt_before_bank_or_delivery_and_global_clear": anchors(ARMY, "loot", [
            (134, "m_128379_"), (144, "m_128365_"), (206, "deliver"), (272,), (309, "m_128365_"),
            (317, "Collection / clear")]),
        "delivery_ignores_toss_result": anchors(ARMY, "deliver", [(5, "m_36054_"), (14, "m_36176_"), (17,)]),
        "forge_toss_ignores_world_result": anchors(FORGE_HOOKS, "onPlayerTossEvent", [
            (52,), (73, "m_7967_"), (76,), (82,)]),
        "pickup_delay_event_and_owner_gate": anchors(ITEM_ENTITY, PICKUP.name, [
            (11, "f_31986_"), (36, "onItemPickup"), (61, "f_265881_"), (97, "m_36054_")]),
        "pickup_owner_distinct_from_thrower": anchors(ITEM_ENTITY, "m_7380_", [
            (48, "f_31988_"), (55, "Thrower"), (66, "f_265881_"), (73, "Owner")]),
        "prepare_replaces_encounter": anchors(ARMY, "prepare", [(838, "Encounter"), (842, "m_128365_")]),
        "dead_commander_inventory_gate_and_clone_paths": anchors(SERVER_PLAYER, RESTORE.name, [
            (130, "f_46133_"), (140, "m_5833_"), (143,), (154, "Inventory / m_36006_"),
            (302, "PlayerPersisted"), (340, "onPlayerClone")]),
        "evacuation_return_unchecked": {
            "dynasty": anchors(ARMY, "evacuate", [(1, "m_6084_"), (81, "m_8999_"), (85, "Returned")]),
            "forge": anchors(SERVER_PLAYER, TELEPORT.name, [(41, "onTravelToDimension"), (44,)]),
        },
    }


def main():
    classes, binding = inputs({ARMY, ROSTER, BOSS, FIRST}, FORGE_INPUTS)
    rewards = {"rebel_general": first_kill_table(classes)}
    print(json.dumps({
        "scope": "COD6 6.14 first loss of custody after same-tick settlement",
        "binding": binding,
        "static_order": static_order(classes),
        "simultaneous_commander_and_boss_death": list(simultaneous_deaths(classes, rewards)),
        "late_forge_drop_callback": list(late_callbacks(classes)),
        "late_refused_even_with_live_matching_owner": list(late_refused_and_repeated(classes)),
        "forge_drop_veto_order": list(drop_veto_orders(classes)),
        "exit_and_server_settlement_orders": list(exit_orders(classes)),
        "return_acknowledgement_after_veto": vetoed_return(classes),
        "offhand_stack_capacity": list(offhand_capacity_cases(classes)),
        "partial_source_at_bank_capacity": partial_bank_receipt(classes),
        "callback_interruption_after_partial_settlement": interrupted_after_first_stack(classes),
        "after_world_admission_pickup_eligibility": list(pickup_eligibility(classes)),
        "limits": [
            "Selected release bytecode runs against fixture actors, drop generation, inventory primitives, "
            "configuration and world/entity storage. Respawn replays bounded inventory and Forge Clone branches.",
            "Same-tick labels belong to the fixture. Late callbacks, policy/order and owner visibility "
            "are controlled inputs and are not observations of live scheduler interleaving.",
            "The untargeted-death control lacks other mods' death handlers. The separate pickup slice "
            "measures actual inventory admission instructions with fixture contact, delay and policy. "
            "No live collision, picker identity, notification or chunk persistence was exercised.",
            "A callback interruption is injected. This is not an OS crash or a guarantee that the combined "
            "in-memory state was flushed to disk. The pre-respawn relogin control injects a loaded snapshot "
            "of a still-dead player with an inventory; the disconnect transport and NBT rehydration were not run.",
        ],
        "java_starts": 0, "production_writes": 0, "native_game_status": "NOT_RUN",
    }, indent=2))


if __name__ == "__main__":
    main()
