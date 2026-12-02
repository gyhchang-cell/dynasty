"""Pair independently restored player and world-event reward snapshots."""

import argparse
from copy import deepcopy
import gzip
import json
from uuid import UUID
from zipfile import ZipFile

from audit_army_reusable_custody import EVENT, LOAD, MANAGER, SAVE, RewardTags, filtered_method
from deadline_loot_inputs import ROOT, SHARED, SHARED_SHA, body_hash, checked, expect, inputs, members
from release_program import CompiledClass, Evaluator, Method, Object, read_decoder
from run_army_lifecycle_order import (
    ENTITY_READ, ENTITY_SAVE_SLICES, FORGE_INPUTS, INVENTORY_READ, INVENTORY_WRITE, PLAYER_LIST, OrderWorld,
)
from run_army_native_loot import INVENTORY, stack
from run_army_relogin_research import DELIVER_EVENT
from run_army_settlement import COMMANDER_ID, COMPOUND, REWARD_STACK, SERVER_PLAYER, STACK
from run_fixture import AUDIT, PARSER, pin


FIXTURE_TAG = {"fixture_origin": "split-save quantity probe"}
STORES = ("player", "world_event")
ARMY_NATIVE_RECEIPT = "resume-20261129/cod6-army-native-reward-evidence-readback.json"
REFERENCE_GATE = "resume-20261129/program-army-custody-and-mercury-admission-mechanisms.json"
SELECT_PLAYER = Method(PLAYER_LIST, "m_11224_", f"(L{SERVER_PLAYER};)L{COMPOUND};")
PAIRS = {
    "both_before": ("before", "before", "recover_on_retry", 0),
    "player_after": ("after", "before", "extra_credit", 1),
    "world_after": ("before", "after", "missing_credit", -1),
    "both_after": ("after", "after", "resume_exact_remainder", 0),
}
PROBES = {"single": (0, 1), "partial": (63, 2)}
PRIOR = {
    "resume-20261202/cod6-army-lifecycle-order-readback.json":
        "e8c237c256ac337ea8a951c0a2b896353c487f425fb3b37b7dcdec522d8f3430",
    "resume-20261202/cod6-army-retained-custody-reuse-readback.json":
        "96af34a7349f4e4b3c52afefcff11ad6008404687996775643e43c2c19489b15",
    "resume-20261202/cod6-army-reference-custody-payment-03.json":
        "a5e4dacab18fdda790bfc6c7ad30e9bb21939428dcce870b205ee4ad02cb9568",
    ARMY_NATIVE_RECEIPT: "84569c578c056c98680e97c0d2380e4064f15aa19d2b230d7cfaaa644b09f132",
    REFERENCE_GATE: "a7f79596a14a9ae68ef22947b5407518be0db03daabeb71e01c7857f0c7784c9",
}


def item(quantity):
    return Object(STACK, {"id": REWARD_STACK, "count": quantity, "tag": deepcopy(FIXTURE_TAG)})


class SplitSave:
    def __init__(self, classes, owner=COMMANDER_ID):
        self.player_codec = OrderWorld(classes, {})
        self.player_codec.player.fields.update(persisted={}, uuid=owner)
        self.event_codec = RewardTags(classes)
        self.event = None
        self.connect()

    def connect(self):
        player = self.player_codec
        event = self.event_codec
        event.player = player.player
        event.inventory = player.inventory
        event.items = player.items
        event.visible_players = [player.player] if player.commander_alive else []

    def load_player(self, nbt):
        world = self.player_codec
        player, items, inventory = world.empty_player(world.player.fields["uuid"])
        world.bind_inventory_lists(inventory)
        world.run_nbt_slices(ENTITY_READ, player, deepcopy(nbt))
        player.fields["persisted"] = player.fields["persistentData"]
        world.player, world.items, world.inventory = player, items, inventory
        world.commander_alive = player.fields["loaded_health"] > 0
        self.connect()

    def load_world(self, nbt):
        fields = self.event_codec.load(deepcopy(nbt))
        self.event = Object(EVENT, fields | {"phase": self.event_codec.success})

    def snapshot(self):
        player = self.player_codec.memory_snapshot()["nbt"]
        fields = self.event.fields
        world_event = self.event_codec.save(fields["pendingRewards"], granted=fields["rewardGranted"])
        return {"player": player, "world_event": world_event}

    def custody(self):
        held = [s.fields for s in self.player_codec.items if s.fields.get("id") == REWARD_STACK]
        pending = self.event.fields["pendingRewards"]
        expect(not pending.keys() - {COMMANDER_ID}, "Pending ownership changed across restore")
        queued = [s.fields for s in pending.get(COMMANDER_ID, [])]
        expect(all(s["id"] == REWARD_STACK and s["tag"] == FIXTURE_TAG for s in held + queued),
               "Item or nested tag changed across restore")
        return {"inventory": sum(s["count"] for s in held), "pending": sum(s["count"] for s in queued),
                "reward_granted": bool(self.event.fields["rewardGranted"])}

    def retry(self):
        event = self.event_codec
        event.vm.invoke(DELIVER_EVENT, None, [event.world, self.event])
        expect(not event.transfers, "Pending delivery ejected a stack into the world")
        return self.custody()


def make_epochs(classes, baseline, issued):
    world = SplitSave(classes)
    if baseline:
        world.player_codec.items[:] = [stack("minecraft:cobblestone", 64) for _ in range(36)]
        world.player_codec.items[0] = item(baseline)
    world.load_world(world.event_codec.save({COMMANDER_ID: [item(issued)]}, granted=True))
    before = world.snapshot()
    expect(world.retry() == {"inventory": baseline + 1, "pending": issued - 1, "reward_granted": True},
           "The original delivery must transfer exactly one unit")
    return {"before": before, "after": world.snapshot()}


def restore(classes, epochs, player_epoch, world_epoch):
    world = SplitSave(classes)
    world.load_player(epochs[player_epoch]["player"])
    world.load_world(epochs[world_epoch]["world_event"])
    return world


def replay_pair(classes, epochs, baseline, issued, pairing):
    player_epoch, world_epoch, outcome, expected_delta = PAIRS[pairing]
    world = restore(classes, epochs, player_epoch, world_epoch)
    initial = world.custody()
    expect(initial == {"inventory": baseline + (player_epoch == "after"),
                       "pending": issued - (world_epoch == "after"), "reward_granted": True},
           f"Wrong tags restored for {pairing}")
    if baseline:
        # Open a slot by moving only unrelated filler, preserving the quantity under observation.
        items = world.player_codec.items
        expect(items[1].fields == {"id": "minecraft:cobblestone", "count": 64}, "Wrong fixture filler")
        items[1] = world.player_codec.empty
    after = world.retry()
    expect(after["pending"] == 0 and after["inventory"] - initial["inventory"] == initial["pending"],
           f"Retry did not consume the selected snapshot's exact balance for {pairing}")
    expect(world.event_codec.broadcasts == bool(initial["pending"]), f"Unexpected delivery call for {pairing}")
    delta = after["inventory"] - baseline - issued
    expect(delta == expected_delta, f"Incorrect conservation for {pairing}: {delta}")
    expect(world.retry() == after, f"Immediate second retry changed {pairing}")
    reloaded = restore(classes, {"again": world.snapshot()}, "again", "again")
    expect(reloaded.retry() == after and not reloaded.event_codec.inventory_receivers,
           f"Coherent post-retry save changed after reload for {pairing}")
    expect(all((method.owner, method.name) in world.player_codec.vm.hits
               for method in (INVENTORY_READ, INVENTORY_WRITE)),
           "Selected player state bypassed its Forge inventory codec")
    return {
        "selected_snapshots": dict(zip(STORES, (player_epoch, world_epoch), strict=True)),
        "on_rejoin": initial, "after_one_retry": after, "after_coherent_resave_and_reload": reloaded.custody(),
        "new_units_this_retry": after["inventory"] - initial["inventory"],
        "net_vs_original_award": delta, "outcome": outcome, "fixture_status": "PASS",
    }


def compare_histories(classes):
    epochs = make_epochs(classes, *PROBES["single"])
    restored = restore(classes, epochs, "before", "after")
    completed = restore(classes, epochs, "after", "after")
    expect(completed.custody()["inventory"] == 1, "Missing accepted unit in the completed control")
    # The player consumes the award normally before making a later save.
    completed.player_codec.items[0] = completed.player_codec.empty
    expect(restored.snapshot() == completed.snapshot(),
           "Lost delivery differs observably from a delivery followed by legal consumption")
    expect(restored.retry() == completed.retry() ==
           {"inventory": 0, "pending": 0, "reward_granted": True},
           "The later file images changed handling of an empty queue")

    restored = restore(classes, epochs, "after", "before")
    preowned = restore(classes, epochs, "before", "before")
    # The otherwise indistinguishable existing item may be an unrelated legitimate acquisition.
    preowned.player_codec.items[0] = item(1)
    expect(restored.snapshot() == preowned.snapshot(),
           "A delivery receipt was inferred from an already owned matching stack")
    expect(restored.retry() == preowned.retry() ==
           {"inventory": 2, "pending": 0, "reward_granted": True},
           "Equal pre-retry images produced different inventory")
    return {
        "empty_inventory_and_queue": {
            "matching_snapshot_contents": True,
            "histories": ["award lost after player rollback", "award received and legitimately consumed"],
            "retry_units": 0, "delivery_needed_by_history": [1, 0],
        },
        "matching_item_and_one_pending": {
            "matching_snapshot_contents": True,
            "histories": ["award received before world rollback", "prior item owned independently of the award"],
            "retry_units": 1, "delivery_needed_by_history": [0, 1],
        },
    }


def full_rejoin_then_free_slot(classes):
    baseline, issued = PROBES["partial"]
    epochs = make_epochs(classes, baseline, issued)
    results = {}
    for world_epoch, expected_delta in (("before", 1), ("after", 0)):
        full = restore(classes, epochs, "after", world_epoch)
        on_login = full.custody()
        expect(full.retry() == on_login and full.event_codec.broadcasts == 1,
               "Full inventory altered the balance on its first login")
        saved_full = full.snapshot()
        later = restore(classes, {"new": saved_full}, "new", "new")
        expect(later.custody() == on_login, "A full-inventory save lost part of the balance")
        later.player_codec.items[1] = later.player_codec.empty
        actual = later.retry()
        delta = actual["inventory"] - baseline - issued
        expect(delta == expected_delta and not actual["pending"] and later.retry() == actual,
               "Capacity change did not reveal the expected stored balance")
        results[world_epoch] = {"inventory_at_full_login": on_login["inventory"],
                                "units_still_pending_after_full_login": on_login["pending"],
                                "menu_broadcasts_without_receiving": full.event_codec.broadcasts,
                                "inventory_after_opening_slot": actual["inventory"],
                                "net_vs_original_award": delta}
    return results


class TwoOwnerDelivery(RewardTags):
    def invoke(self, method, receiver, args):
        if (method.owner, method.name) == (SERVER_PLAYER, "m_150109_"):
            self.inventory_receivers.append(receiver)
            return receiver.fields["f_36093_"]
        if (method.owner, method.name) == (INVENTORY, "m_6836_"):
            receiver.fields["f_35974_"][args[0]] = args[1]
            return None
        return super().invoke(method, receiver, args)


def two_owner_mixed_cut(classes):
    second = UUID(int=1602)
    first_player, second_player = SplitSave(classes), SplitSave(classes, second)
    first_before = first_player.player_codec.memory_snapshot()["nbt"]
    delivery = TwoOwnerDelivery(classes)
    ledger = Object(EVENT, {"pendingRewards": {COMMANDER_ID: [item(1)], second: [item(1)]},
                            "rewardGranted": True, "phase": delivery.success})

    def tick(*players):
        delivery.visible_players = [fixture.player_codec.player for fixture in players]
        delivery.vm.invoke(DELIVER_EVENT, None, [delivery.world, ledger])

    tick(first_player)
    expect(list(ledger.fields["pendingRewards"]) == [second], "First delivery debited another UUID")
    middle_world = delivery.save(ledger.fields["pendingRewards"], granted=True)
    tick(second_player)
    expect(not ledger.fields["pendingRewards"], "Second delivery did not settle the second UUID")
    second_after = second_player.player_codec.memory_snapshot()["nbt"]
    expect(all(f.player_codec.items[0].fields == item(1).fields for f in (first_player, second_player)),
           "Original uninterrupted awards were not one per owner")

    first_player, second_player = SplitSave(classes), SplitSave(classes, second)
    first_player.load_player(first_before)
    second_player.load_player(second_after)
    ledger.fields.update(delivery.load(middle_world))
    delivery.inventory_receivers.clear()
    tick(first_player, second_player)
    tick(first_player, second_player)
    totals = [sum(s.fields["count"] for s in f.player_codec.items if s.fields["id"] == REWARD_STACK)
              for f in (first_player, second_player)]
    receivers = [p.fields["uuid"] for p in delivery.inventory_receivers]
    expect(totals == [0, 2] and receivers == [second] and not ledger.fields["pendingRewards"],
           "Mixed cut did not reproduce both loss and duplication")
    return {"loaded": {"first_player": "before_own_credit", "world_event": "between_credits",
                       "second_player": "after_own_credit"},
            "original_totals": [1, 1], "actual_totals_after_retry_and_repeat": totals,
            "aggregate_delta": sum(totals) - 2, "per_owner_delta": [totals[0] - 1, totals[1] - 1]}


class PlayerImageSelector:
    def __init__(self, classes, is_host, embedded, by_uuid):
        self.vm = Evaluator(classes, self)
        self.is_host, self.embedded, self.by_uuid = is_host, embedded, by_uuid
        self.selected = []

    @staticmethod
    def evaluate(method):
        return False

    @staticmethod
    def static(owner, name, descriptor):
        expect((owner, name) == (PLAYER_LIST, "f_11188_"), "Unknown load static")
        return Object("org/slf4j/Logger")

    def invoke(self, method, receiver, args):
        name = method.name
        if name == "m_129910_":
            return Object("net/minecraft/world/level/storage/WorldData")
        if name == "m_6614_":
            return self.embedded
        if name == "m_36316_":
            return Object("com/mojang/authlib/GameProfile")
        if name == "m_7779_":
            return self.is_host
        if name == "m_20148_":
            return COMMANDER_ID
        if (method.owner, name) == ("java/util/UUID", "toString"):
            return str(receiver)
        if name in ("debug", "firePlayerLoadingEvent"):
            return None
        if (method.owner, name) == (SERVER_PLAYER, "m_20258_"):
            self.selected.append("level.dat Data.Player")
            expect(args == [self.embedded], "Host load passed a different tag")
            return None
        if name == "m_78435_":
            self.selected.append("playerdata UUID.dat")
            return self.by_uuid
        raise ValueError(f"Unmodeled PlayerList load call {method}")

    def select(self, player):
        values = {"f_11195_": Object("net/minecraft/server/MinecraftServer"),
                  "f_11204_": Object("net/minecraft/world/level/storage/PlayerDataStorage")}
        nbt = self.vm.run(SELECT_PLAYER, Object(PLAYER_LIST, values), [player])
        [source] = self.selected
        expect(nbt is (self.embedded if source.startswith("level.dat") else self.by_uuid),
               "PlayerList returned a tag from a different source")
        return source, nbt


def load_source_controls(classes):
    epochs = make_epochs(classes, *PROBES["single"])
    cases = (
        ("host_embedded_old_uuid_new", True, "before", "after", "after", 0),
        ("host_embedded_new_uuid_old", True, "after", "before", "before", 2),
        ("guest_uses_uuid", False, "before", "after", "after", 1),
        ("host_without_embedded_uses_uuid", True, None, "after", "after", 1),
    )
    results = {}
    for label, host, embedded, by_uuid, world_epoch, expected in cases:
        world = SplitSave(classes)
        selector = PlayerImageSelector(classes, host, None if embedded is None else epochs[embedded]["player"],
                                       epochs[by_uuid]["player"])
        source, nbt = selector.select(world.player_codec.player)
        world.load_player(nbt)
        world.load_world(epochs[world_epoch]["world_event"])
        received = world.retry()
        expect(received == {"inventory": expected, "pending": 0, "reward_granted": True}
               and world.retry() == received, f"Wrong actual source or delivery for {label}")
        results[label] = {"embedded": embedded, "uuid_file": by_uuid, "world_event": world_epoch,
                          "selected_player_input": source, "post_retry_inventory": received["inventory"]}
    return {"method": {"owner": SELECT_PLAYER.owner, "name": SELECT_PLAYER.name},
            "modeled_file_read": True, "cases": results}


def historical_evidence():
    prior = json.loads(checked(AUDIT / ARMY_NATIVE_RECEIPT, PRIOR[ARMY_NATIVE_RECEIPT]).read_text())
    historic = prior["historic_690"]
    log = historic["compressed_log"]
    with gzip.open(checked(ROOT / log["path"], log["sha256"]), "rb") as source:
        raw_log = source.read()
    expect(body_hash(raw_log) == historic["decompressed_log_sha256"], "Historical log body changed")
    markers = {
        1064: "Running test batch 'cod2_event_escrow:1' (1 tests)",
        1585: "Running test batch 'cod2_event_lifecycle:1' (4 tests)",
        1606: "All 690 required tests passed",
    }
    lines = raw_log.decode().splitlines()
    log_rows = [{"line": number, "text": lines[number - 1]} for number in markers]
    expect(all(markers[row["line"]] in row["text"] for row in log_rows), "Missing historical batch")

    archived = historic["tested_jar"]
    test = "com/dynasty/worldevent/WorldEventGameTests"
    names = {test, EVENT, MANAGER, "com/dynasty/worldevent/WorldEventStore"}
    with ZipFile(checked(ROOT / archived["path"], archived["sha256"])) as jar:
        fixed = members(jar, names)
    with ZipFile(checked(SHARED, SHARED_SHA)) as jar:
        expect(fixed == members(jar, names), "Historical WorldEvent classes differ from the project install")
    code = CompiledClass.read(read_decoder(PARSER), fixed[test])
    routes = {
        "fullInventoryKeepsRewardEscrowAndRestoresOnlyOwnedTerrain":
            ("Full inventory leaves exact fixture items", "/ save /", "/ load /", "/ deliverPending /",
             "Restored reward delivers its remaining bundle exactly once"),
        "deadPlayersCannotJoinOrDrainPendingRewards":
            ("/ deliverPending /", "Dead inventory cannot drain persistent escrow",
             "Living participant receives only the exact remaining reward"),
        "nativeCompressedFileRetainsOfflineRewardAndCleanupReservations":
            ("/ createTempFile /", "WorldEventStore / m_77757_", "NbtIo / m_128937_", "WorldEventStore / load /",
             "Offline player's exact undelivered reward and cooldown survive file recovery"),
    }
    return {"log": log, "log_rows": log_rows, "historical_jar": archived,
            "four_matching_installed_classes": {name: body_hash(raw) for name, raw in fixed.items()},
            "test_bytecode": [filtered_method(code, name, spans) for name, spans in routes.items()],
            "evidence_level": "Historical native aggregate with batch rows and byte-matching authored tests. "
                              "No per-case success row, interrupted paired saves or Army private delivery proof."}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--probe", choices=PROBES, help="Run only one award/inventory setup")
    parser.add_argument("--pair", choices=PAIRS, help="Run only one save pairing in each selected setup")
    parser.add_argument("--historical", action="store_true", help="Check the archived native WorldEvent batches")
    args = parser.parse_args()
    prior = [pin(checked(AUDIT / path, digest)) for path, digest in PRIOR.items()]
    classes, binding = inputs({EVENT, MANAGER}, FORGE_INPUTS)
    results = {}
    for name in (args.probe,) if args.probe else PROBES:
        baseline, issued = PROBES[name]
        epochs = make_epochs(classes, baseline, issued)
        frozen = deepcopy(epochs)
        cases = {pairing: replay_pair(classes, epochs, baseline, issued, pairing)
                 for pairing in ((args.pair,) if args.pair else PAIRS)}
        expect(epochs == frozen, f"Restoring {name} mutated its recorded snapshots")
        results[name] = {"baseline_owned": baseline, "original_award": issued, "cases": cases}
    controls = {} if args.probe or args.pair else {
        "indistinguishable_history_controls": compare_histories(classes),
        "two_owner_control": two_owner_mixed_cut(classes),
        "full_rejoin_then_free_slot_controls": full_rejoin_then_free_slot(classes),
        "player_load_source_controls": load_source_controls(classes),
    }
    history = {"historical_native": historical_evidence()} if args.historical else {}
    reference = json.loads((AUDIT / REFERENCE_GATE).read_text())["gate"]
    print(json.dumps({
        "scope": "COD6 6.14 split save analysis using released WorldEvent as a comparison for Army",
        "binding": binding, "supporting_receipts": prior,
        "player_codec_bytecode_intervals": [
            {"owner": method.owner, "name": method.name, "intervals_closed_open": ranges}
            for method, ranges in ENTITY_SAVE_SLICES.items() if method.owner != "com/dynasty/army/ArmyEncounters"
        ],
        "world_event_methods": [method.name for method in (SAVE, LOAD, DELIVER_EVENT)],
        "world_event_codec_bytecode_intervals": {"save": [[127, 137], [250, None]],
                                                 "load": [[131, 141], [502, None]]},
        "cases": results, **controls, **history,
        "scope_limits": [
            "WorldEvent is an existing separate-store comparison. ArmyEncounters does not use this pending map.",
            "Player and world event custody fields are evaluated using fixed class instructions. NBT scalars, "
            "live eligibility, successful file-image selection and unrelated inventory are fixture inputs.",
            "The tag only measures inventory quantity. It provides no transactional receipt or replay guard.",
            "Both-after means the first attempted insert was reflected in both snapshots; a legitimate remainder may persist.",
            "File writes, failure detection, transaction durability and native player reconnect were not run.",
        ],
        "applicable_1000_reference_gate_verified": reference["applicable_1000_reference_gate_verified"],
        "native_game_status": "NOT_RUN", "production_writes": 0, "formal_reference_credit": 0,
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
