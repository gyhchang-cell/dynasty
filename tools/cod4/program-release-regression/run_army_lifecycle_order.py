"""Replay the shipped Army callbacks at server END, logout save, and dimension change."""

from copy import deepcopy
from functools import cache
import json
from uuid import UUID

from deadline_loot_inputs import checked, expect, inputs
from release_program import Method, Object, OPCODES
from run_army_custody_sequence import (
    ARMY, BOSS, ENTITY, FIRST, FORGE_FACTORY, FORGE_INPUTS, INVENTORY, PLAYER, CustodyEvaluator, CustodyWorld, FLAG,
    LEVEL, LOGOUT, LOGIN, MC, PLAYER_LIST, PLAYER_TICK, PLAYER_TICK_EVENT, RESOURCE_KEY,
    RESPAWN, ROSTER, SERVER, SERVER_CONNECTION, SERVER_LEVEL, SERVER_PLAYER, TELEPORT, TICK_PHASE, TRAVEL,
    first_kill_table,
)
from run_army_settlement import COMMANDER_ID, COMPOUND, LIVING, NBT_LIST, REWARD_STACK, STACK
from run_fixture import AUDIT, Cursor


SERVER_TICK_EVENT = "net/minecraftforge/event/TickEvent$ServerTickEvent"
SERVER_TICK = Method(ARMY, "settle", f"(L{SERVER_TICK_EVENT};)V")
REMOVE_PLAYER = Method(PLAYER_LIST, "m_11286_", f"(L{SERVER_PLAYER};)V")
SAVE_PLAYER = Method(PLAYER_LIST, "m_6765_", f"(L{SERVER_PLAYER};)V")
STORAGE = MC + "world/level/storage/PlayerDataStorage"
CHANGED_DIMENSION_EVENT = "net/minecraftforge/event/entity/player/PlayerEvent$PlayerChangedDimensionEvent"
ROSTER_DIMENSION = Method(ROSTER, "dimension", f"(L{CHANGED_DIMENSION_EVENT};)V")
PREPARE = Method(ARMY, "prepare", f"(L{SERVER_PLAYER};I)Z")
PREPARE_TAG_START, PREPARE_TAG_END = 696, 846
ENTITY_WRITE = Method(ENTITY, "m_20240_", f"(L{COMPOUND};)L{COMPOUND};")
ENTITY_READ = Method(ENTITY, "m_20258_", f"(L{COMPOUND};)V")
HEALTH_WRITE = Method(LIVING, "m_7380_", f"(L{COMPOUND};)V")
HEALTH_READ = Method(LIVING, "m_7378_", f"(L{COMPOUND};)V")
PLAYER_WRITE = Method(PLAYER, "m_7380_", f"(L{COMPOUND};)V")
PLAYER_READ = Method(PLAYER, "m_7378_", f"(L{COMPOUND};)V")
INVENTORY_WRITE = Method(INVENTORY, "m_36026_", f"(L{NBT_LIST};)L{NBT_LIST};")
INVENTORY_READ = Method(INVENTORY, "m_36035_", f"(L{NBT_LIST};)V")
ENTITY_SAVE_SLICES = {
    ENTITY_WRITE: ((475, 502),), ENTITY_READ: ((490, 513), (637, 642)),
    HEALTH_WRITE: ((0, 11),), HEALTH_READ: ((130, 153),),
    PLAYER_WRITE: ((10, 46),), PLAYER_READ: ((16, 48),),
    PREPARE: ((PREPARE_TAG_START, PREPARE_TAG_END),),
}
NATIVE_LIST = MC + "core/NonNullList"
NBT_SCALAR = "fixture/ArmyNbtScalar"
POSITION = MC + "core/BlockPos"
RESOURCE = MC + "resources/ResourceLocation"
LIFECYCLE_HOOKS = "net/minecraftforge/server/ServerLifecycleHooks"
GAME_MODE = MC + "server/level/ServerPlayerGameMode"
LEVEL_DATA = MC + "world/level/storage/LevelData"
PACKET_PREFIX = MC + "network/protocol/game/Clientbound"
MECHANISMS = "resume-20261129/program-army-custody-and-mercury-admission-mechanisms.json"
PREVIOUS = {
    "resume-20261202/cod6-army-custody-sequence-readback.json":
        "57ad8c0cbef0b1d44a48bb1fad267978f5af348affbd505c865f88955b1440ba",
    "resume-20261202/cod6-army-retained-custody-reuse-readback.json":
        "96af34a7349f4e4b3c52afefcff11ad6008404687996775643e43c2c19489b15",
    MECHANISMS: "a7f79596a14a9ae68ef22947b5407518be0db03daabeb71e01c7857f0c7784c9",
}


class OrderVM(CustodyEvaluator):
    @cache
    def program(self, method):
        if method in ENTITY_SAVE_SLICES:
            # Decode only the pinned NBT slices. Unrelated terrain and entity tags are excluded.
            return {row["offset"]: (
                OPCODES[row["op"]] if row["op"] in OPCODES else int(row["op"][3:], 16),
                bytes.fromhex(row["operands_hex"]), row.get("constant"),
            ) for row in self.classes[method.owner].method_body(method)
                if any(start <= row["offset"] < end for start, end in ENTITY_SAVE_SLICES[method])}
        body = super().program(method)
        if method == INVENTORY_WRITE:
            return {pc: (0xB8, raw, f"{NBT_SCALAR} / toSignedByte / (I)B") if opcode == 0x91
                    else (opcode, raw, ref) for pc, (opcode, raw, ref) in body.items()}
        return body

    def invoke(self, method, receiver, values):
        if method.owner == ARMY and method.name == "settleOutcome":
            self.adapter.visits += 1
        return super().invoke(method, receiver, values)


class OrderWorld(CustodyWorld):
    def __init__(self, classes, rewards):
        super().__init__(classes, rewards, initial=0)
        self.items[:] = [self.empty] * len(self.items)
        self.vm = OrderVM(classes, self)
        self.server = self.player.fields["f_8924_"]
        self.player.fields.update(f_8906_=Object(SERVER_CONNECTION), f_8941_=Object(GAME_MODE), level=self.world)
        self.player_list = Object(PLAYER_LIST, {"f_11204_": Object(STORAGE), "f_11202_": {}, "f_11203_": {}})
        self.external_world = Object(SERVER_LEVEL)
        self.external_key = Object(RESOURCE_KEY)
        self.levels = {self.world: [self.player], self.external_world: [], self.return_world: []}
        self.fixture_names = {self.world: "arena", self.external_world: "external", self.return_world: "return"}
        self.dimension_keys = {self.world: self.arena_key, self.external_world: self.external_key,
                               self.return_world: self.return_key}
        self.travel_policy = True
        self.visits = 0
        self.storage_requests = []
        self.route = []
        self.troops_alive = True
        self.next_encounter = UUID(int=601)

    @staticmethod
    def evaluate(method):
        return method in (SERVER_TICK, SAVE_PLAYER, ROSTER_DIMENSION, INVENTORY_WRITE, INVENTORY_READ) or CustodyWorld.evaluate(method)

    def new(self, owner):
        return {} if owner == "java/util/HashSet" else super().new(owner)

    def invoke(self, method, receiver, args):
        owner, name = method.owner, method.name
        if (owner, name) == (LIFECYCLE_HOOKS, "getCurrentServer"):
            return self.server
        if owner == NBT_SCALAR:
            return (args[0] + 128) % 256 - 128
        if (owner, name) == (ENTITY, "m_7380_"):
            self.run_nbt_slices(HEALTH_WRITE, receiver, args[0])
            self.run_nbt_slices(PLAYER_WRITE, receiver, args[0])
            return None
        if (owner, name) == (ENTITY, "m_7378_"):
            self.run_nbt_slices(HEALTH_READ, receiver, args[0])
            self.run_nbt_slices(PLAYER_READ, receiver, args[0])
            return None
        if (owner, name) == (LIVING, "m_21223_"):
            return 20.0 if self.commander_alive else 0.0
        if (owner, name) == (LIVING, "m_21153_"):
            receiver.fields["loaded_health"] = args[0]
            return None
        if (owner, name) == (NATIVE_LIST, "clear"):
            receiver[:] = [self.empty] * len(receiver)
            return None
        if (owner, name) == (NATIVE_LIST, "set"):
            old = receiver[args[0]]
            receiver[args[0]] = args[1]
            return old
        if (owner, name) == (NBT_LIST, "m_128728_"):
            return receiver[args[0]]
        if owner == STACK and name == "m_41712_":
            value = deepcopy(args[0])
            value.pop("Slot", None)
            return Object(STACK, value)
        if (owner, name) == ("java/util/UUID", "randomUUID"):
            return self.next_encounter
        if owner == COMPOUND and name == "<init>":
            return None
        if owner == COMPOUND and name in ("m_128347_", "m_128344_"):
            receiver[args[0]] = args[1]
            return None
        if (owner, name) == (COMPOUND, "m_128445_"):
            return receiver.get(args[0], 0)
        if (owner, name) == (COMPOUND, "m_128425_") and args[1] == 99:
            return isinstance(receiver.get(args[0]), (int, float))
        if (owner, name) == (POSITION, "m_121878_"):
            return 0
        if (owner, name) == (RESOURCE_KEY, "m_135782_"):
            expect(receiver is self.return_key, "The next encounter did not start at the saved return destination")
            return "minecraft:overworld"
        if (owner, name) == (RESOURCE, "toString"):
            return receiver
        if owner == "java/util/HashSet":
            if name == "addAll":
                size = len(receiver)
                receiver.update(dict.fromkeys(args[0]))
                return size != len(receiver)
            if name == "iterator":
                return Cursor(list(receiver))
            if name == "<init>":
                return None
        if (owner, name) == (ARMY, "troops"):
            return [Object(MC + "world/entity/Mob")] if self.troops_alive else []
        if owner == SERVER:
            if name == "m_129785_":
                return list(self.levels)
            if name == "m_6846_":
                return self.player_list
            if name == "m_129880_":
                [target] = args
                if target is self.arena_key:
                    return self.world
                expect(isinstance(target, Object) and target.fields.get("path") == "minecraft:overworld",
                       "Unrecognized return dimension")
                return self.return_world
        if owner in (LEVEL, SERVER_LEVEL) and name == "m_46472_":
            return self.dimension_keys[receiver]
        if owner == SERVER_LEVEL:
            if name == "m_6907_":
                return self.levels[receiver]
            if name in ("m_46003_", "m_5788_"):
                return next((player for player in self.levels[receiver] if player.fields["uuid"] == args[0]), None)
            if name == "m_143261_":
                self.levels[receiver].remove(args[0])
                self.route.append("removed_from_" + self.fixture_names[receiver])
                return None
            if name == "m_8622_":
                self.levels[receiver].append(args[0])
                self.route.append("added_to_" + self.fixture_names[receiver])
                return None
            if name == "m_6106_":
                return Object(LEVEL_DATA)
            if name == "m_220362_":
                return self.dimension_keys[receiver]
            if name in ("m_7328_", "m_46659_", "m_8584_"):
                return 0
        if owner == SERVER_PLAYER:
            if name in ("m_284548_", "m_9236_"):
                return receiver.fields["level"]
            if name == "m_284127_":
                receiver.fields["level"] = args[0]
                self.location = self.fixture_names[args[0]]
                return None
            if name in ("revive", "m_7678_", "m_9209_", "m_36220_", "m_219759_"):
                return None
            if name == "m_287157_":
                return 0
        if method == TELEPORT:
            return self.vm.run(TELEPORT, receiver, args)
        if method == TRAVEL:
            expect(args[0] is self.player, "Wrong player in dimension hook")
            self.route.append("forge_travel_allowed" if self.travel_policy else "forge_travel_denied")
            return self.travel_policy
        if owner == FORGE_FACTORY and name == "firePlayerChangedDimensionEvent":
            player, old, dest = args
            expect(player in self.levels[player.fields["level"]] and dest == self.dimension_keys[player.fields["level"]]
                   and dest != old, "Dimension event preceded destination membership")
            self.route.append("published_dimension_event")
            self.vm.invoke(ROSTER_DIMENSION, None, [Object(CHANGED_DIMENSION_EVENT, {"player": player})])
            return None
        if owner == FORGE_FACTORY and name == "firePlayerLoggedOut":
            expect(args[0] is self.player and self.online, "Logout ran after owner removal")
            self.event(LOGOUT)
            return None
        if owner == PLAYER_LIST and name in ("m_11289_", "m_11229_", "m_11292_"):
            return None
        if owner == STORAGE and name == "m_78433_":
            expect(args[0] is self.player, "Wrong player at storage call")
            self.storage_requests.append(self.memory_snapshot())
            return None
        if owner in (GAME_MODE, SERVER_CONNECTION) or owner.startswith(PACKET_PREFIX):
            return None  # Packet transport and game mode hooks are fixture seams.
        if owner == LEVEL_DATA:
            return False
        if (owner, name) == (MC + "world/level/biome/BiomeManager", "m_47877_"):
            return args[0]
        return super().invoke(method, receiver, args)

    def memory_snapshot(self):
        self.player.fields["persistentData"] = self.player.fields["persisted"]
        self.bind_inventory_lists(self.inventory)
        nbt = {}
        self.run_nbt_slices(ENTITY_WRITE, self.player, nbt)
        expect(set(nbt) == {"ForgeData", "Health", "Inventory", "SelectedItemSlot"}, "Player codec changed custody fields")
        return {"uuid": self.player.fields["uuid"], "level": self.player.fields["level"], "nbt": nbt}

    def run_nbt_slices(self, method, entity, data):
        for start, end in ENTITY_SAVE_SLICES[method]:
            self.vm.execute(method, {0: entity, 1: data}, start, stop_before=end)

    @staticmethod
    def bind_inventory_lists(inventory):
        for name, contents in zip(("f_35974_", "f_35975_", "f_35976_"), inventory.fields["f_35979_"], strict=True):
            inventory.fields[name] = contents

    def logout_to_storage(self):
        # Execute native removal through the call to save(). Physical removal is controlled below.
        before = len(self.storage_requests)
        self.vm.execute(REMOVE_PLAYER, {0: self.player_list, 1: self.player}, 0, stop_before=21)
        self.levels[self.player.fields["level"]].remove(self.player)
        self.online = False
        expect(len(self.storage_requests) == before + 1, "Connected player did not reach storage exactly once")
        self.record("logout_storage_called")
        return self.storage_requests[-1]

    def login_loaded(self, saved):
        replacement, items, inventory = self.empty_player(saved["uuid"])
        self.bind_inventory_lists(inventory)
        replacement.fields.update(level=saved["level"])
        self.run_nbt_slices(ENTITY_READ, replacement, deepcopy(saved["nbt"]))
        replacement.fields["persisted"] = replacement.fields["persistentData"]
        self.player, self.items, self.inventory = replacement, items, inventory
        self.levels[saved["level"]].append(replacement)
        self.location = self.fixture_names[saved["level"]]
        self.room = replacement.fields["persisted"]["DynastyArmyV1"]["Encounter"]
        self.online, self.commander_alive = True, replacement.fields["loaded_health"] > 0
        self.event(LOGIN)
        self.record("injected_loaded_snapshot_login")

    def event(self, method, **extra):
        if method == RESPAWN:
            # Model the upstream PlayerList substitution before publishing respawn.
            members = self.levels[self.player.fields["level"]]
            [index] = [i for i, player in enumerate(members) if player.fields["uuid"] == self.player.fields["uuid"]]
            members[index] = self.player
        return super().event(method, **extra)

    def server_tick(self, *, end=True):
        phase = self.phase_end if end else Object(TICK_PHASE)
        self.vm.invoke(SERVER_TICK, None, [Object(SERVER_TICK_EVENT, {"phase": phase})])
        self.record("server_end" if end else "server_start")
        self.tick += end

    def player_tick(self, tick_count):
        self.player.fields["f_19797_"] = tick_count
        self.vm.invoke(PLAYER_TICK, None, [Object(PLAYER_TICK_EVENT, {"player": self.player, "phase": self.phase_end})])
        self.record("player_end", player_tick_count=tick_count)

    def leave(self, *, allowed):
        self.travel_policy = allowed
        self.vm.run(TELEPORT, self.player, [self.external_world, 1, 80, 1, 0, 0])
        self.travel_policy = True
        self.record("cross_dimension" if allowed else "cross_dimension_denied")

    def kill_owner(self):
        self.death(self.player)
        self.commander_alive = False
        self.collect(self.player)
        self.record("owner_death_drop_dispatch_finished")

    def kill_boss(self):
        self.death(self.victim)
        self.collect(self.victim, 2)
        self.record("boss_drop_dispatch_finished")

    def record(self, event, **details):
        self.tick_step(event, boss=self.room.get("BossDefeated", False),
                       commander_dead=self.room.get("CommanderDefeated", False),
                       first_kill=bool(self.player.fields["persisted"].get("PlayerPersisted", {}).get(FLAG)),
                       advance_count=self.army_calls.count("award:army_clear_rebel_general"),
                       bank_units=sum(row["count"] for row in self.room.get("Loot", [])), visits=self.visits, **details)

    def result(self, name, phase, units, awards, *, first_kills=None):
        first_kills = awards if first_kills is None else first_kills
        credit_kill_calls = self.army_calls.count("creditKill")
        expect(self.room["Phase"] == phase and self.checkpoint_items() == units
               and self.army_calls.count("award:army_clear_rebel_general") == credit_kill_calls == awards
               and self.merit == 240 * first_kills and not self.transfers, f"Lifecycle regression: {name}")
        return {"case": name, "phase": phase, "trophy_inventory": units, "army_clear_award_calls": awards,
                "credit_kill_calls": credit_kill_calls,
                "final_location": self.location, "returned": bool(self.room.get("Returned")),
                "first_kill_merit": self.merit, "ordinary_world_drops": self.world_from_death,
                "dimension_route": self.route, "steps": self.steps}


def death_orders(classes, rewards):
    for name, boss_first in (("boss_first", True), ("owner_first", False)):
        w = OrderWorld(classes, rewards)
        (w.kill_boss if boss_first else w.kill_owner)()
        w.server_tick(end=False)
        expect(w.visits == 0 and w.room["Phase"] == "ACTIVE", "START fired settlement")
        w.server_tick()
        (w.kill_owner if boss_first else w.kill_boss)()
        w.server_tick()
        w.clone_inventory()
        w.server_tick()
        expected_drops = [{"item": REWARD_STACK, "count": 3}] if boss_first else []
        expect(w.world_from_death == expected_drops, f"Ordinary death-drop boundary shifted for {name}")
        yield w.result(name + "_separated_by_end", "WON" if boss_first else "LOST", 0, int(boss_first))


def logout_orders(classes, rewards):
    for name in ("boss_then_logout_before_end", "boss_then_end_before_logout", "logout_before_boss",
                 "owner_then_boss_then_logout_before_end", "boss_then_owner_then_logout_before_end"):
        w = OrderWorld(classes, rewards)
        if name == "owner_then_boss_then_logout_before_end":
            w.kill_owner()
        if name != "logout_before_boss":
            w.kill_boss()
        if name == "boss_then_owner_then_logout_before_end":
            w.kill_owner()
        if name == "boss_then_end_before_logout":
            w.server_tick()
        saved = w.logout_to_storage()
        if name == "logout_before_boss":
            w.kill_boss()  # Inject a late actor death after removal, after the defeat cleanup would run.
        visits = w.visits
        w.server_tick()
        expect(w.visits == visits, "Offline player appeared in server level iteration")
        w.login_loaded(saved)
        if saved["nbt"]["Health"] == 0:
            expect(w.checkpoint_items() == 3, "The save boundary missed the dead-object payout")
            w.clone_inventory()
        w.server_tick()
        w.server_tick()
        won = name != "logout_before_boss"
        held = 3 if won and saved["nbt"]["Health"] > 0 else 0
        row = w.result(name, "WON" if won else "LOST", held, int(won))
        stored_encounter = saved["nbt"]["ForgeData"]["DynastyArmyV1"]["Encounter"]
        row["storage_call_phase"] = stored_encounter["Phase"]
        row["storage_call_returned"] = bool(stored_encounter.get("Returned"))
        row["storage_call_health"] = saved["nbt"]["Health"]
        row["storage_call_trophy_units"] = sum(item["count"] for item in saved["nbt"]["Inventory"]
                                              if item["id"] == REWARD_STACK)
        yield row


def dimension_orders(classes, rewards):
    for name, allowed, order, expected_phase in (
        ("travel_then_eligible_player_end_then_server_end", True, ("player", "server"), "LOST"),
        ("travel_then_throttled_player_end_then_server_end", True, ("skip", "server"), "WON"),
        ("travel_then_server_end_then_eligible_player_end", True, ("server", "player"), "WON"),
        ("travel_then_logout_then_server_end", True, ("logout", "server"), "WON"),
        ("travel_veto_then_server_end", False, ("server",), "WON"),
    ):
        w = OrderWorld(classes, rewards)
        w.kill_boss()
        w.leave(allowed=allowed)
        expect(w.room["Phase"] == "ACTIVE" and w.location == ("external" if allowed else "arena"),
               "The dimension event or Forge veto changed encounter phase")
        saved = None
        for callback in order:
            if callback == "server":
                w.server_tick()
            elif callback == "logout":
                saved = w.logout_to_storage()
            else:
                w.player_tick(10 if callback == "player" else 11)
        if saved is not None:
            w.login_loaded(saved)
        w.server_tick()
        w.server_tick()
        won = expected_phase == "WON"
        expect(w.location == "return" and w.room["Returned"], "Accepted evacuation did not reach its saved destination")
        expect(sum(row["count"] for row in w.room.get("Loot", [])) == (0 if won else 2),
               "Exit precedence changed the banked but unclaimed quantity")
        yield w.result(name, expected_phase, 3 if won else 0, int(won))


def repeated_membership(classes, rewards):
    w = OrderWorld(classes, rewards)
    w.kill_boss()
    w.levels[w.external_world].append(w.player)  # Same object twice, not two live owners with the same UUID.
    w.server_tick()
    expect(w.visits == 1, "Same player object was visited twice in one server snapshot")
    w.levels[w.external_world].clear()
    w.server_tick()
    return w.result("duplicated_level_membership_same_object", "WON", 3, 1)


def new_encounter_same_owner(classes, rewards):
    w = OrderWorld(classes, rewards)
    previous_victim = w.victim
    w.kill_boss()
    w.server_tick()
    original = w.room
    saved = w.logout_to_storage()
    w.login_loaded(saved)
    w.vm.execute(PREPARE, {0: w.player, 1: 0, 5: Object(POSITION)}, PREPARE_TAG_START, stop_before=PREPARE_TAG_END)
    w.room = w.player.fields["persisted"]["DynastyArmyV1"]["Encounter"]
    expect(w.room["Phase"] == "PREPARE" and w.room["Id"] == w.next_encounter and w.room["Id"] != original["Id"]
           and "LootReceipts" not in w.room and "Loot" not in w.room, "New prepare reused previous custody state")
    w.record("native_prepare_tag_installed")
    # Arena construction and the new boss admission are fixture seams; the old tag is left unmodified.
    w.vm.run(TELEPORT, w.player, [w.world, 1, 80, 1, 0, 0])
    new_id = UUID(int=602)
    w.room.update(Phase="ACTIVE", Boss=new_id)
    w.victim = Object(LIVING, {"uuid": new_id, "nbt": {"ArmyCommander": COMMANDER_ID,
                      "ArmyEncounter": w.next_encounter}, "f_20889_": 100})
    w.death(previous_victim)
    w.collect(previous_victim, 2)
    expect(not w.room.get("BossDefeated") and "LootReceipts" not in w.room and "Loot" not in w.room,
           "An old actor wrote into the next encounter")
    w.record("stale_source_did_not_credit_next_encounter")
    w.kill_boss()
    w.collect(w.victim, 2)
    expect(sum(v["count"] for v in w.room["Loot"]) == 2, "Equivalent new source was credited twice")
    w.server_tick()
    w.collect(w.victim, 2)
    w.server_tick()
    w.login_loaded(w.logout_to_storage())
    w.server_tick()
    row = w.result("second_encounter_same_owner_and_boss_type", "WON", 5, 2, first_kills=1)
    row["previous_boss_credited_to_new_encounter"] = False
    row["current_source_entries"] = list(w.room["LootReceipts"])
    return row


def main():
    previous = {name: checked(AUDIT / name, digest) for name, digest in PREVIOUS.items()}
    gate = json.loads(previous[MECHANISMS].read_text())["gate"]
    classes, binding = inputs({ARMY, ROSTER, BOSS, FIRST}, FORGE_INPUTS)
    rewards = {"rebel_general": first_kill_table(classes)}
    print(json.dumps({
        "scope": "COD6 6.14 server END, logout save boundary, owner/boss ordering and cross-world custody",
        "binding": binding, "previous_receipts": PREVIOUS,
        "death_orders": list(death_orders(classes, rewards)),
        "logout_orders": list(logout_orders(classes, rewards)),
        "dimension_orders": list(dimension_orders(classes, rewards)),
        "duplicate_membership": repeated_membership(classes, rewards),
        "separate_encounters_same_owner": new_encounter_same_owner(classes, rewards),
        "gate": {"verified_by_pinned_research": gate["applicable_1000_reference_gate_verified"],
                 "formal_credit_added": 0, "production_ready": False},
        "limits": [
            "Event schedules, server levels, packet handlers and world mutations are injected or modeled. "
            "The release teleport method, dimension event order and Forge/Dynasty boundary are executed, "
            "but no native transport, chunk or network loop is exercised.",
            "PlayerList native logout runs through its save call. Storage collects an in-memory boundary "
            "snapshot using Entity ForgeData, LivingEntity Health, and Player Inventory read/write slices plus native slot loops. "
            "ItemStack/NBT primitives are modeled. Disk writing or reading, login transport and process crashes are not tested.",
            "Boss death after logout/cleanup is an injected stale callback, not a claim that a discarded boss keeps ticking. "
            "Boss-first trophies released by ordinary owner death reach a fixture drop sink; live ownership and pickup are untested.",
            "The re-entry check executes the prepare method's tag-write slice. New arena construction, admission and boss startup are controlled.",
            "Advancement, merit and kill-credit calls are observed at their interfaces. Their own stores, FTB progression and real actor cleanup are untested.",
        ],
        "java_starts": 0, "production_writes": 0, "native_runs": 0,
    }, indent=2))


if __name__ == "__main__":
    main()
