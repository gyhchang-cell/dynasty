"""Reconcile two Chensha claimants using independently selected save tags."""

import argparse
from copy import deepcopy
import gzip
from itertools import product
import json
from uuid import UUID
from zipfile import ZipFile

from audit_army_reusable_custody import filtered_method
from deadline_loot_inputs import ROOT, SHARED, SHARED_SHA, body_hash, checked, expect, inputs, members
from release_program import CompiledClass, Method, Object, read_decoder
from run_army_lifecycle_order import ENTITY_READ, FORGE_INPUTS, OrderWorld
from run_army_native_loot import INVENTORY, stack
from run_army_settlement import COMMANDER_ID, COMPOUND, MC, NBT_LIST, REWARD_STACK, SERVER_PLAYER, STACK
from run_chensha_claim_research import (
    ACTOR, ALLY, ATTEMPT, BOSS, DEFEAT, DUNGEON, ENCOUNTERS, JOIN, PHASE, PLAYER_KEY, RESOURCE,
    STATE, STORE, WORLD_KEY, CoffinWorld,
)
from run_army_relogin_research import ESCROW
from run_fixture import AUDIT, PARSER, Cursor, pin


INSTANCE = UUID(int=301)
STORE_SAVE = Method(STORE, "m_7176_", f"(L{COMPOUND};)L{COMPOUND};")
STORE_LOAD = Method(STORE, "load", f"(L{COMPOUND};)L{STORE};")
LOOKUP = Method(STORE, "encounter", f"(Ljava/util/UUID;Ljava/lang/String;Z)L{STATE};")
RESERVE = Method(STATE, "reserve", f"(L{RESOURCE};)Z")
ACTIVATE = Method(STATE, "activate", "(Ljava/util/UUID;)Z")
STRING_TAG = MC + "nbt/StringTag"
PLAYERS = (COMMANDER_ID, ALLY)
BUNDLES = ("world", "first_personal", "second_personal")
KEYS = dict(zip(BUNDLES, (WORLD_KEY, *(PLAYER_KEY + str(value) for value in PLAYERS)), strict=True))
SIZE = dict(zip(BUNDLES, (2, 1, 3), strict=True))
REFERENCE_GATE = "resume-20261129/program-army-custody-and-mercury-admission-mechanisms.json"
NATIVE_EVIDENCE = "resume-20261129/cod6-army-native-reward-evidence-readback.json"
PRIOR = {
    "resume-20261202/cod2-chensha-claim-escrow-readback.json":
        "e73a7fd52608877deea55fc61fb298793f523e2878eaf2da3a415287c5eea08b",
    "resume-20261202/cod6-army-split-save-readback.json":
        "4bbde96989d0b0af1d9465002a91d00be96375c32775d1c6fef8da1f805d6f2e",
    REFERENCE_GATE: "a7f79596a14a9ae68ef22947b5407518be0db03daabeb71e01c7857f0c7784c9",
    NATIVE_EVIDENCE: "84569c578c056c98680e97c0d2380e4064f15aa19d2b230d7cfaaa644b09f132",
}


def reward(source, count):
    return Object(STACK, {"id": REWARD_STACK, "count": count, "tag": {"fixture": {"bundle": source}}})


class ClaimReload(CoffinWorld):
    def __init__(self, classes):
        super().__init__(classes)
        self.phases.update({name: Object(PHASE) for name in ("READY", "STARTING")})
        self.players = {uuid: OrderWorld(classes, {}) for uuid in PLAYERS}
        for uuid, codec in self.players.items():
            codec.player.fields.update(uuid=uuid, persisted={})
            codec.items[:] = [stack("minecraft:cobblestone", 64) for _ in codec.items]
        self.players[COMMANDER_ID].items[0] = reward("world", 64)
        self.players[ALLY].items[0] = reward("second_personal", 64)
        self.bind_players()
        self.store = self.vm.new(STORE)
        self.vm.invoke(Method(STORE, "<init>", "()V"), self.store, [])
        self.state = self.vm.invoke(LOOKUP, self.store, [INSTANCE, DUNGEON, True])
        expect(self.vm.invoke(RESERVE, self.state, [BOSS]) and self.vm.invoke(ACTIVATE, self.state, [ACTOR]),
               "Encounter could not reach ACTIVE")
        expect(all(self.vm.invoke(JOIN, self.state, [uuid]) for uuid in PLAYERS), "Missing participant")
        expect(self.vm.invoke(DEFEAT, self.state, [ACTOR, BOSS, ATTEMPT]), "Encounter could not be defeated")
        self.dirty_calls = 0

    def bind_players(self):
        self.player, self.ally = (self.players[uuid].player for uuid in PLAYERS)
        for codec in self.players.values():
            codec.bind_inventory_lists(codec.inventory)

    @staticmethod
    def evaluate(method):
        return method.owner == STORE and method.name != "m_77762_" or CoffinWorld.evaluate(method)

    def new(self, owner):
        if owner in ("java/util/HashMap", "java/util/HashSet"):
            return {}
        return super().new(owner)

    def instance_of(self, value, owner):
        if owner == MC + "nbt/Tag" and isinstance(value, str):
            return True
        return super().instance_of(value, owner)

    def invoke(self, method, receiver, args):
        owner, name = method.owner, method.name
        if (owner, name) == (ENCOUNTERS, "loot"):
            uuid = args[2].fields["uuid"]
            personal = {COMMANDER_ID: "first_personal", ALLY: "second_personal"}
            source = "world" if args[1] == "world" else personal[uuid]
            self.generated[(source, str(uuid))] += 1
            return [reward(source, SIZE[source])]
        if (owner, name) == (SERVER_PLAYER, "m_150109_"):
            return receiver.fields["f_36093_"]
        if (owner, name) == (INVENTORY, "m_6836_"):
            receiver.fields["f_35974_"][args[0]] = args[1]
            return None
        if (owner, name) == (STACK, "m_41712_"):
            return Object(STACK, deepcopy(args[0]))
        if (owner, name) == (STACK, "m_41739_"):
            args[0].update(deepcopy(receiver.fields))
            return args[0]
        if name == "<init>" and owner in (COMPOUND, MC + "world/level/saveddata/SavedData",
                                         "java/util/HashMap", "java/util/HashSet"):
            return None
        if (owner, name) == ("java/util/Map", "forEach"):
            for key, value in receiver.items():
                args[0](key, value)
            return None
        if (owner, name) == ("java/util/Set", "forEach"):
            for value in receiver:
                args[0](value)
            return None
        if (owner, name) == ("java/util/Set", "iterator"):
            return Cursor(receiver)
        if (owner, name) == ("java/util/Set", "add"):
            fresh = args[0] not in receiver
            receiver[args[0]] = None
            return fresh
        if (owner, name) == (COMPOUND, "m_128431_"):
            return receiver.keys()
        if (owner, name) == (COMPOUND, "m_128362_"):
            receiver[args[0]] = args[1]
            return None
        if (owner, name) == (COMPOUND, "m_128405_"):
            receiver[args[0]] = args[1]
            return None
        if (owner, name) == (PHASE, "name"):
            return next(key for key, value in self.phases.items() if value is receiver)
        if (owner, name) == (PHASE, "valueOf"):
            return self.phases[args[0]]
        if owner == "java/util/UUID":
            if name == "randomUUID":
                return ATTEMPT
            if name == "fromString":
                return UUID(args[0])
        if (owner, name) == (RESOURCE, "m_135820_"):
            return args[0] or None
        if (owner, name) == (RESOURCE, "toString") or (owner, name) == (MC + "nbt/Tag", "m_7916_"):
            return receiver
        if (owner, name) == (STRING_TAG, "m_129297_"):
            return args[0]
        return super().invoke(method, receiver, args)

    def snapshot(self):
        return {"dungeon": self.vm.invoke(STORE_SAVE, self.store, [{}]),
                "players": [p.memory_snapshot()["nbt"] for p in self.players.values()]}

    def reload(self, dungeon, players):
        self.store = self.vm.invoke(STORE_LOAD, None, [deepcopy(dungeon)])
        self.state = self.vm.invoke(LOOKUP, self.store, [INSTANCE, DUNGEON, False])
        for (uuid, codec), nbt in zip(self.players.items(), players, strict=True):
            player, items, inventory = codec.empty_player(uuid)
            codec.bind_inventory_lists(inventory)
            codec.run_nbt_slices(ENTITY_READ, player, deepcopy(nbt))
            player.fields["persisted"] = player.fields["persistentData"]
            codec.player, codec.items, codec.inventory = player, items, inventory
        self.bind_players()

    def delivered_quantities(self):
        columns = {}
        for index, codec in enumerate(self.players.values()):
            counts = dict.fromkeys(BUNDLES, 0)
            for slot in codec.items:
                if slot.fields["id"] == REWARD_STACK:
                    data = slot.fields
                    source = data["tag"]["fixture"]["bundle"]
                    expect(data == reward(source, data["count"]).fields, "Incorrect inventory tag")
                    counts[source] += data["count"]
            if index == 0:
                counts["world"] -= 63
            else:
                counts["second_personal"] -= 63
            columns["first" if index == 0 else "second"] = list(counts.values())
        return columns

    def pending(self):
        rows = self.vm.invoke(STORE_SAVE, self.store, [{}])["Rewards"]
        result = {}
        for source, key in KEYS.items():
            if key in rows:
                row = rows[key]
                expect(all(data == reward(source, data["count"]).fields for data in row["Pending"]),
                       f"Reload lost weight or nested item data for {source}")
                result[source] = {"owner": row.get("Owner"), "units": sum(x["count"] for x in row["Pending"])}
        return result

    def open_slot(self, uuid, index=1):
        codec = self.players[uuid]
        expect(codec.items[index].fields == stack("minecraft:cobblestone", 64).fields, "Expected filler slot")
        codec.items[index] = codec.empty


def delivery_epochs(classes):
    starting = ClaimReload(classes)
    for uuid in PLAYERS:
        starting.claim(uuid, result="INVENTORY_FULL")
        starting.players[uuid].items[0].fields["count"] = 63
    expected_owners = dict(zip(BUNDLES, (COMMANDER_ID, COMMANDER_ID, ALLY), strict=True))
    expect(starting.pending() == {k: {"owner": expected_owners[k], "units": SIZE[k]} for k in BUNDLES},
           "Full-inventory reservation assigned a bundle to the wrong UUID")
    before = starting.snapshot()
    starting.claim(COMMANDER_ID, result="INVENTORY_FULL")
    middle = starting.snapshot()
    starting.claim(ALLY, result="INVENTORY_FULL")
    after = starting.snapshot()
    expect(starting.delivered_quantities() == {"first": [1, 0, 0], "second": [0, 0, 1]}
           and [v["units"] for v in starting.pending().values()] == [1, 1, 2], "Fixture did not partially deliver")
    expect(sum(starting.generated.values()) == 3 and starting.broadcasts == 2 and not starting.transfers,
           "Initial attempts regenerated or ejected an item")
    return {"before": before, "middle": middle, "after": after}


def finish_after_reload(classes, epochs, first, second, dungeon):
    fresh = ClaimReload(classes)
    fresh.reload(epochs[dungeon]["dungeon"], [epochs[first]["players"][0], epochs[second]["players"][1]])
    initial = {"inventory": fresh.delivered_quantities(), "pending": fresh.pending()}
    # One free slot per bundle, so a real capacity limit never hides a duplicate here.
    fresh.open_slot(COMMANDER_ID, 1)
    fresh.open_slot(COMMANDER_ID, 2)
    fresh.open_slot(ALLY, 1)
    for uuid in (ALLY, COMMANDER_ID):
        fresh.claim(uuid, result="CLAIMED")
    finished = fresh.snapshot()
    actual = fresh.delivered_quantities()
    fresh.reload(finished["dungeon"], finished["players"])
    for uuid in PLAYERS:
        fresh.claim(uuid, result="ALREADY_CLAIMED")
    expect(not fresh.transfers and not fresh.generated and fresh.delivered_quantities() == actual
           and fresh.snapshot() == finished, "Completed nested receipts did not survive a coherent reload")
    expected = {"first": [2 + (first != "before") - (dungeon != "before"), 1, 0],
                "second": [0, 0, 3 + (second == "after") - (dungeon == "after")]}
    expect(actual == expected, "Incorrect per-owner and per-bundle restored quantity")
    return {"snapshots": {"first": first, "second": second, "dungeon": dungeon},
            "on_rejoin": initial, "final_inventory": actual, "final_pending": fresh.pending(),
            "loot_regenerations": sum(fresh.generated.values()), "ground_drop_attempts": len(fresh.transfers)}


def restart_before_reservation(classes):
    original = ClaimReload(classes)
    for uuid in PLAYERS:
        original.players[uuid].items[0].fields["count"] = 63
    before = original.snapshot()
    original.claim(COMMANDER_ID, result="INVENTORY_FULL")
    after = original.snapshot()
    expect(original.delivered_quantities()["first"] == [1, 0, 0] and not before["dungeon"]["Rewards"],
           "Reservation rollback fixture needs an already received unit and an earlier unreserved save")
    results = {}
    for owner in PLAYERS:
        reloaded = ClaimReload(classes)
        reloaded.reload(before["dungeon"], after["players"])
        for uid in PLAYERS:
            reloaded.open_slot(uid)
            reloaded.open_slot(uid, 2)
        reloaded.claim(owner, result="CLAIMED")
        other, = (uid for uid in PLAYERS if uid != owner)
        reloaded.claim(other, result="CLAIMED")
        amounts = reloaded.delivered_quantities()
        expect(amounts == ({"first": [3, 1, 0], "second": [0, 0, 3]} if owner == COMMANDER_ID
                           else {"first": [1, 1, 0], "second": [2, 0, 3]}),
               "Recreated world reward did not follow the first click after restart")
        world = reloaded.pending()["world"]
        expect(world == {"owner": owner, "units": 0} and reloaded.generated[("world", str(owner))] == 1,
               "Rerolled world reward saved an incorrect owner")
        saved = reloaded.snapshot()
        reloaded.reload(saved["dungeon"], saved["players"])
        for uid in PLAYERS:
            reloaded.claim(uid, result="ALREADY_CLAIMED")
        expect(reloaded.delivered_quantities() == amounts and reloaded.snapshot() == saved,
               "Recreated world receipt did not persist")
        results["same_first_click" if owner == COMMANDER_ID else "other_first_click"] = {
            "retained_first_owner_old_units": 1, "new_world_units": 2, "expected_total_world_units": 2,
            "final_total_world_units": 3, "new_world_owner": owner, "final_inventory": amounts,
        }
    return results


def malformed_owner_controls(classes, epochs):
    results = {}
    for source, uuid, expected_status in (("world", COMMANDER_ID, "ALREADY_CLAIMED"),
                                          ("second_personal", ALLY, "INVENTORY_FULL")):
        damaged = deepcopy(epochs["before"]["dungeon"])
        row = damaged["Rewards"][KEYS[source]]
        row.pop("Owner")
        if source == "world":
            damaged["Rewards"][KEYS["first_personal"]]["Pending"] = []
        fresh = ClaimReload(classes)
        fresh.reload(damaged, epochs["before"]["players"])
        fresh.open_slot(uuid)
        fresh.open_slot(uuid, 2)
        before = fresh.pending()[source]
        for _ in range(2):
            fresh.claim(uuid, result=expected_status)
            expect(fresh.pending()[source] == before and not fresh.generated and fresh.dirty_calls == 0,
                   "Invalid owner should retain the key and exact remaining stack")
        expect(fresh.delivered_quantities() == {"first": [0, 0, 0], "second": [0, 0, 0]},
               "An unreadable owner paid a claimant")
        results[source] = {"receipt_owner": before["owner"], "remaining": before["units"],
                           "two_results_with_room": [expected_status, expected_status],
                           "received": 0, "loot_regenerations": 0}
    return results


PAIRS = {
    "all_before": ("before", "before", "before"),
    "all_after": ("after", "after", "after"),
    "players_after": ("after", "after", "before"),
    "dungeon_after": ("before", "before", "after"),
    "mixed_owners": ("before", "after", "middle"),
}
for first, second, dungeon in product(("before", "after"), ("before", "after"), ("before", "middle", "after")):
    if (first, second, dungeon) not in PAIRS.values():
        PAIRS[f"first_{first}_second_{second}_dungeon_{dungeon}"] = first, second, dungeon


def historical_evidence():
    historic = json.loads(checked(AUDIT / NATIVE_EVIDENCE, PRIOR[NATIVE_EVIDENCE]).read_text())["historic_690"]
    log = historic["compressed_log"]
    with gzip.open(checked(ROOT / log["path"], log["sha256"]), "rb") as file:
        raw = file.read()
    expect(body_hash(raw) == historic["decompressed_log_sha256"], "Historical native log body drift")
    lines = raw.decode().splitlines()
    markers = {1151: "Running test batch 'cod2_encounter:1' (6 tests)", 1606: "All 690 required tests passed"}
    expect(all(text in lines[num - 1] for num, text in markers.items()), "Missing archived encounter batch")
    archived = historic["tested_jar"]
    game_test = "com/dynasty/dungeon/DungeonEncounterGameTests"
    names = {game_test, STATE, ENCOUNTERS, STORE, ESCROW}
    with ZipFile(checked(ROOT / archived["path"], archived["sha256"])) as jar:
        loaded = members(jar, names)
    with ZipFile(checked(SHARED, SHARED_SHA)) as jar:
        expect(loaded == members(jar, names), "Historical dungeon classes differ from the project install")
    test = CompiledClass.read(read_decoder(PARSER), loaded[game_test])
    method = filtered_method(test, "twoPlayersAndTwoInstancesShareUniqueReceiptsAndFullInventoryEscrow", (
        "DungeonStateStore / m_7176_", "DungeonStateStore / load", "Same owner resumes persisted delivery",
        "World fixture loot and personal fixture loot both delivered exactly once",
        "Second participant receives only their personal bundle", "Nonparticipant cannot steal a reward",
        "A second structure instance cannot duplicate world or player rewards", "Consumed key persists",
    ))
    return {"log": log, "rows": [{"line": num, "text": lines[num - 1]} for num in markers], "jar": archived,
            "matching_installed_classes": {name: body_hash(code) for name, code in loaded.items()},
            "case_code": method, "scope": "Historical batch and aggregate pass. The test restores only the dungeon "
                                         "tag while keeping the same Player objects. It uses a test binding."}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case", choices=PAIRS)
    parser.add_argument("--historical", action="store_true", help="Verify the archived native encounter batch")
    args = parser.parse_args()
    source = [pin(checked(AUDIT / path, sha)) for path, sha in PRIOR.items()]
    classes, binding = inputs({STATE, ENCOUNTERS, STORE, ESCROW}, FORGE_INPUTS)
    epochs = delivery_epochs(classes)
    saved = deepcopy(epochs)
    cases = {label: finish_after_reload(classes, epochs, *PAIRS[label])
             for label in ((args.case,) if args.case else PAIRS)}
    controls = {} if args.case else {"reservation_rollback": restart_before_reservation(classes),
                                    "malformed_owner": malformed_owner_controls(classes, epochs)}
    historic = {"historical_native": historical_evidence()} if args.historical else {}
    expect(saved == epochs, "Replays mutated their source tags")
    print(json.dumps({"scope": "COD2-DUN-01 Chensha claim via complete dungeon and two player custody tags",
                      "binding": binding, "prior": source, "inventory_columns": BUNDLES, "cases": cases,
                      **controls, **historic,
                      "example_dungeon_snapshots": {k: v["dungeon"] for k, v in epochs.items()},
                      "native_game_status": "NOT_RUN", "production_writes": 0, "formal_reference_credit": 0,
                      "prior_applicable_1000_reference_gate_verified":
                          json.loads((AUDIT / REFERENCE_GATE).read_text())["gate"]["applicable_1000_reference_gate_verified"],
                      "limits": ["Injected encounter binding, test-only loot, player eligibility and file images.",
                                 "Complete DungeonStateStore save/load for empty Rooms with encounter/reward data.",
                                 "Selected native player NBT and inventory instructions. No physical write or reboot."]},
                     default=str, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
