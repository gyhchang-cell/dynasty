"""Exercise a proposed offline evidence contract for recovering a paid soldier."""

from copy import deepcopy
from dataclasses import asdict, dataclass, replace
import json
from math import isfinite
from uuid import UUID

from deadline_loot_inputs import expect, inputs
from run_army_lifecycle_order import FORGE_INPUTS
from run_army_recall_storage_edges import (
    ARMY, END, MENU, NETHER_LOCK, RITUAL, ROSTER, SOLDIER, SYMBOLS, TRINKETS, WORLD, OriginalRoster, load_purchase,
    tag_payload,
)
from run_army_roster_recovery import COMPLETE, RECALL


@dataclass(frozen=True)
class Identity:
    owner: UUID
    paid: UUID
    carrier: UUID
    generation: int


@dataclass(frozen=True)
class Evidence:
    identity: Identity
    operation: str
    phase: str
    source: str
    target: str | None = None
    durably_read: bool = False
    retired: bool = False
    payload: dict | None = None
    final: bool = False
    custody_epoch: int = 1


def terminal_valid(evidence):
    """Treat the escrow schema as an input contract, never infer it from a missing UUID."""
    if not evidence.retired or evidence.payload is None:
        return False
    p = evidence.payload
    tag = p.get("ForgeData", {})
    expected = evidence.identity
    return (p.get("UUID") == expected.carrier and p.get("DynastyOwner") == expected.owner
            and p.get("Dimension", evidence.source) == evidence.source
            and tag.get("ArmySoldier") == expected.paid and tag.get("ArmyGeneration") == expected.generation
            and isinstance(p.get("HandItems"), list) and isinstance(p.get("ArmorItems"), list)
            and type(tag.get("ArmyAttackCooldown")) is int
            and type(p.get("Health")) in (int, float) and isfinite(p["Health"])
            and (p["Health"] > 0 if evidence.phase == "returned" else p["Health"] == 0))


def reconcile(player, evidence, *, owner_online):
    """Test-only policy over immutable observations. The result is a new player image."""
    if not owner_online:
        return player, "owner_offline"
    row = player["row"]
    if row["State"] != "DEPLOYED":
        return player, "no_pending_transition"
    current = Identity(player["owner"], row["Id"], row["Entity"], row["Generation"])
    matching = [e for e in evidence if e.durably_read and e.identity == current and e.source == row["Dimension"]
                and e.custody_epoch == player["custody_epoch"]
                and e.operation not in player["consumed"]]
    completed = []
    for e in matching:
        terminal = e.phase in ("returned", "died") and terminal_valid(e)
        transfer = e.phase == "destination_admitted" and e.target and e.target != e.source and e.retired and any(
            released.operation == e.operation and released.phase == "source_released"
            and released.target == e.target and released.retired for released in matching
        )
        if e.final and (terminal or transfer) and e not in completed:
            completed.append(e)
    if len(completed) != 1:
        return player, "ambiguous_completion" if completed else "waiting_for_evidence"
    chosen, = completed
    result = deepcopy(player)
    row = result["row"]
    if chosen.phase == "destination_admitted":
        row["Dimension"] = chosen.target
    else:
        row.update(State="RESERVE" if chosen.phase == "returned" else "WOUNDED",
                   Health=chosen.payload["Health"], EntityData=deepcopy(chosen.payload))
        for name in ("Entity", "RecallAt", "RecallRequested", "RecallForced"):
            row.pop(name, None)
    result["consumed"].append(chosen.operation)
    result["custody_epoch"] += 1
    return result, chosen.phase


def start(classes, profile):
    world = OriginalRoster(classes, profile)
    carrier = world.buy_record_to_active_carrier()
    carrier.fields["health"] = 223.0
    carrier.fields["tag"]["ArmyAttackCooldown"] = 17
    carrier.fields["loaded"].update(
        HandItems=[{"id": "minecraft:diamond_sword", "count": 1, "tag": {"Damage": 13, "custom": {"audit": 27}}}, {}],
        ArmorItems=[{}, {}, {"id": "minecraft:iron_chestplate", "count": 1, "tag": {"Damage": 19}}, {}],
    )
    expect(world.vm.invoke(RECALL, None, [world.player]) == 1, "Could not prepare native recall payload")
    before = tag_payload(world)
    pending_row = deepcopy(world.roster["Soldiers"][0])
    world.world_tick = pending_row["RecallAt"]
    expect(world.vm.invoke(COMPLETE, None, [world.player, carrier]), "Native recall failed")
    payload = deepcopy(world.roster["Soldiers"][0]["EntityData"])
    player = {"owner": world.player.fields["uuid"], "silver": world.balance(), "row": pending_row, "consumed": [],
              "custody_epoch": 1}
    issued = Identity(player["owner"], pending_row["Id"], pending_row["Entity"], pending_row["Generation"])
    return player, issued, payload, before


def replay(profile, classes):
    state, issued, original_payload, before = start(classes, profile)
    transport = Evidence(issued, "transit-1", "source_released", WORLD, END, True, True)
    arrival = replace(transport, phase="destination_admitted", final=True)
    returned = Evidence(issued, "recall-1", "returned", WORLD, durably_read=True, retired=True,
                        payload=original_payload, final=True)
    death_payload = deepcopy(original_payload)
    death_payload["Health"] = 0.0
    died = replace(returned, phase="died", operation="death-1", payload=death_payload)
    saved = deepcopy(state)
    observations = {
        "unloaded_for_any_duration": ([replace(transport, phase="unloaded")], True, "waiting_for_evidence"),
        "unload_and_repeated_discard_callback": ([replace(transport, phase="unloaded"),
                                                   replace(returned, durably_read=False)], True, "waiting_for_evidence"),
        "source_removed_destination_vetoed": ([transport], True, "waiting_for_evidence"),
        "destination_seen_with_same_uuid_older_generation": (
            [transport, replace(arrival, identity=replace(issued, generation=issued.generation - 1))],
            True, "waiting_for_evidence"),
        "destination_seen_with_same_uuid_newer_generation": (
            [transport, replace(arrival, identity=replace(issued, generation=issued.generation + 1))],
            True, "waiting_for_evidence"),
        "destination_seen_for_another_owner": (
            [transport, replace(arrival, identity=replace(issued, owner=UUID(int=818)))], True, "waiting_for_evidence"),
        "destination_seen_with_different_carrier": (
            [transport, replace(arrival, identity=replace(issued, carrier=UUID(int=900)))], True, "waiting_for_evidence"),
        "matching_owner_dimension_uuid_and_generation_with_older_custody_epoch": (
            [replace(transport, custody_epoch=0), replace(arrival, custody_epoch=0)], True, "waiting_for_evidence"),
        "arrival_matches_but_different_operation": (
            [transport, replace(arrival, operation="transit-2")], True, "waiting_for_evidence"),
        "arrival_matches_but_wrong_dimension": (
            [transport, replace(arrival, target="minecraft:the_nether")], True, "waiting_for_evidence"),
        "arrival_before_source_receipt": ([arrival], True, "waiting_for_evidence"),
        "source_then_arrival": ([transport, arrival], True, "destination_admitted"),
        "arrival_then_source": ([arrival, transport], True, "destination_admitted"),
        "source_and_arrival_only_in_memory": ([replace(transport, durably_read=False),
                                               replace(arrival, durably_read=False)], True, "waiting_for_evidence"),
        "arrival_record_saved_but_not_final": ([transport, replace(arrival, final=False)], True, "waiting_for_evidence"),
        "owner_offline": ([returned], False, "owner_offline"),
        "terminal_missing_retirement_fence": ([replace(returned, retired=False)], True, "waiting_for_evidence"),
        "terminal_record_saved_but_not_final": ([replace(returned, final=False)], True, "waiting_for_evidence"),
        "terminal_missing_payload": ([replace(returned, payload=None)], True, "waiting_for_evidence"),
        "terminal_payload_wrong_owner": (
            [replace(returned, payload=original_payload | {"DynastyOwner": UUID(int=818)})], True, "waiting_for_evidence"),
        "terminal_payload_missing_equipment": (
            [replace(returned, payload={k: v for k, v in original_payload.items() if k != "HandItems"})],
            True, "waiting_for_evidence"),
        "direct_return_receipt": ([returned], True, "returned"),
        "same_return_receipt_replayed": ([returned, returned], True, "returned"),
        "terminal_death_escrow": ([died], True, "died"),
        "conflicting_completion": ([returned, transport, arrival], True, "ambiguous_completion"),
        "same_operation_conflicting_terminal_new_order": (
            [replace(died, operation=returned.operation), returned], True, "ambiguous_completion"),
        "same_operation_conflicting_terminal_reverse_order": (
            [returned, replace(died, operation=returned.operation)], True, "ambiguous_completion"),
        "same_operation_conflicting_destinations": (
            [transport, arrival, replace(transport, target="dynasty:underworld"),
             replace(arrival, target="dynasty:underworld")], True, "ambiguous_completion"),
    }
    rows = {}
    for name, (evidence, online, expected) in observations.items():
        result, seen = reconcile(state, evidence, owner_online=online)
        expect(seen == expected and result["silver"] == 52 and result["row"]["Id"] == issued.paid and state == saved,
               f"Incorrect reconciliation result for {name}")
        if seen in ("returned", "died", "destination_admitted"):
            expect(len(result["consumed"]) == 1 and reconcile(result, evidence, owner_online=True)[0] == result,
                   f"Recovery could debit, duplicate or consume twice: {name}")
        else:
            expect(result == saved, f"Inconclusive evidence changed a paid soldier: {name}")
        if seen == "returned":
            expect(result["row"]["Health"] == 223.0
                   and result["row"]["EntityData"] == original_payload, "Turned recovery into a heal or gear reset")
        if seen == "destination_admitted":
            expect(result["row"]["State"] == "DEPLOYED" and result["row"]["Dimension"] == END
                   and result["row"]["Entity"] == issued.carrier, "Transfer created a second carrier")
        rows[name] = {"result": seen, "state": result["row"]["State"], "dimension": result["row"]["Dimension"],
                      "silver": result["silver"], "consumed": result["consumed"]}

    # An applied marker and the restored row occupy a single player image.
    # A previous image may be selected on rejoin, in which case its committed
    # marker and row both roll back and the same input is safe to apply again.
    once, _ = reconcile(state, [returned], owner_online=True)
    retried, _ = reconcile(deepcopy(state), [returned], owner_online=True)
    expect(once == retried and len(retried["consumed"]) == 1 and "Entity" not in retried["row"],
           "Rollback did not converge to a single reserve record")
    transferred, _ = reconcile(state, [arrival, transport], owner_online=True)
    stale_source, _ = reconcile(transferred, [returned], owner_online=True)
    expect(stale_source == transferred, "Outdated source receipt overwrote a committed transfer")
    end_payload = original_payload | {"Dimension": END}
    returned_from_end = replace(returned, operation="return-2", source=END, payload=end_payload, custody_epoch=2)
    final, result = reconcile(transferred, [returned_from_end, returned], owner_online=True)
    expect(result == "returned" and final["row"]["EntityData"] == end_payload
           and final["silver"] == 52 and final["consumed"] == ["transit-1", "return-2"],
           "Properly fenced destination return should restore the same paid record")
    back = replace(transport, operation="transit-2", source=END, target=WORLD, custody_epoch=2)
    back_arrival = replace(back, phase="destination_admitted", final=True)
    round_trip, result = reconcile(transferred, [back_arrival, back], owner_online=True)
    expect(result == "destination_admitted" and round_trip["row"]["Dimension"] == WORLD
           and round_trip["row"]["Entity"] == issued.carrier and round_trip["custody_epoch"] == 3,
           "Same physical carrier could not make a second legal transfer")
    expect(reconcile(round_trip, [returned], owner_online=True) == (round_trip, "waiting_for_evidence"),
           "An old never-consumed receipt committed after a dimension round trip")
    expect(before["ForgeData"]["DynastyArmyV1"]["Soldiers"][0] == state["row"],
           "Proposed recovery mutated the captured player tag")
    return {"identity": asdict(issued), "cases": rows, "player_image_rollback": "same reserve plus the same consumed marker",
            "stale_source_after_transfer": "no change to the destination record",
            "correct_destination_return": "the same paid record and equipment after one transfer and one recall",
            "same_carrier_dimension_round_trip": "the old unconsumed terminal for the earlier epoch was rejected"}


def main():
    source, archived = load_purchase()
    classes, binding = inputs({ARMY, MENU, ROSTER, TRINKETS, SOLDIER, NETHER_LOCK, RITUAL}, FORGE_INPUTS | SYMBOLS)
    outcome = replay(archived, classes)
    print(json.dumps({"scope": "Proposed receipt sufficiency and replay semantics, not a shipped mechanic",
                      "binding": binding, "archived_input": source, **outcome,
                      "native_game_status": "NOT_RUN", "production_writes": 0, "formal_reference_credit": 0,
                      "limits": ["Original buy/recall use released methods and archived Survival input. The surviving "
                                 "payload contains test gear. Receipts are test-only observations.",
                                 "Durable reads, a unique final outcome per operation, retirement fences and an "
                                 "authenticated issuer are preconditions in this model. No storage protocol "
                                 "or delayed-arrival check for a contradictory final receipt is implemented.",
                                 "Application changes only a synthetic player image. No entity or currency operations."]},
                     default=str, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
