"""Replay the shipped End admission and subsequent formation and recall decisions."""

from copy import deepcopy
import json

from deadline_loot_inputs import checked, expect, inputs
from release_program import Method, Object
from run_army_carrier_native_signals import DestinationAdmission, NATIVE
from run_army_lifecycle_order import FORGE_INPUTS
from run_army_recall_storage_edges import (
    ARMY, END, MENU, NETHER_LOCK, RITUAL, ROSTER, SOLDIER, SYMBOLS, TRAVEL, TRINKETS, WORLD,
    load_purchase, tag_payload,
)
from run_army_roster_recovery import GOAL, GOAL_TICK, RECALL, goal_inputs, method_signature
from run_army_settlement import SERVER
from run_fixture import AUDIT, SERVER_PLAYER, pin


FIRST_POSITION_LOOKUP = 129
LOGOUT_EVENT = "net/minecraftforge/event/entity/player/PlayerEvent$PlayerLoggedOutEvent"
LOGOUT = Method(ROSTER, "logout", f"(L{LOGOUT_EVENT};)V")
PRIOR = {
    "cod6-army-carrier-native-signals.json": "ebb2fb69844ca0d074753a4f9c0f888b1da6db71e2a6ec3d070058a31b2eebdb",
    "cod6-army-carrier-evidence-contract.json": "3e5e8a69dfbf6a405aea593f77a92ac22da9040a4718d4e3e294224b5309c5d0",
}


class HandoffWorld(DestinationAdmission):
    recall_scan_order = ()

    def invoke(self, method, receiver, args):
        token = method.owner, method.name
        if token == (SERVER_PLAYER, "m_9236_"):
            return receiver.fields["level"]
        if token == (SERVER, "m_129785_") and self.recall_scan_order:
            return self.recall_scan_order
        if token == (SOLDIER, "m_146870_"):
            carrier_id = receiver.fields["uuid"]
            if self.target_members.get(carrier_id) is receiver:
                del self.target_members[carrier_id]
                self.target_known.remove(carrier_id)
        return super().invoke(method, receiver, args)

    def goal_tick(self, carrier):
        goal = Object(GOAL, {"this$0": carrier})
        self.vm.execute(GOAL_TICK, {0: goal}, 0, stop_before=FIRST_POSITION_LOOKUP)

    def set_owner_online(self, online):
        self.owner_online = online
        self.levels[self.player.fields["level"]][:] = [self.player] if online else []


def arrive(classes, archived):
    world = HandoffWorld(classes, archived, "accepted")
    origin = world.buy_record_to_active_carrier()
    origin.fields["health"] = 251.0
    origin.fields["tag"]["ArmyAttackCooldown"] = 21
    before = tag_payload(world)
    carrier = world.vm.invoke(TRAVEL, origin, [world.end])
    row, = world.roster["Soldiers"]
    carrier_id = row["Entity"]
    expect(carrier is not None and carrier.fields["uuid"] == origin.fields["uuid"] == carrier_id
           and world.target_members.get(carrier_id) is carrier and carrier.fields["admitted"]
           and carrier.fields["f_19853_"] is world.end and world.removals == ["CHANGED_DIMENSION"],
           "The matching carrier did not reach the real destination-admission branch")
    expect(tag_payload(world) == before and row["Dimension"] == world.dims[world.world],
           "Portal admission unexpectedly rewrote the paid row")
    # Reflect the admitted object in the fixture's ServerLevel.getEntity seam.
    world.visible_carriers[(world.end, carrier_id)] = carrier
    return world, carrier, row


def recalled(world, row, carrier, old_row):
    expect(row["State"] == "RESERVE" and row["Id"] == old_row["Id"] and row["Slot"] == old_row["Slot"]
           and row["Generation"] == old_row["Generation"] and row["Health"] == carrier.fields["health"]
           and row["EntityData"]["UUID"] == carrier.fields["uuid"]
           and row["EntityData"]["ForgeData"]["ArmyAttackCooldown"] == carrier.fields["tag"]["ArmyAttackCooldown"]
           and not ({"Entity", "RecallAt", "RecallForced", "RecallRequested"} & row.keys()),
           "Recall did not retain the identity and runtime payload of the paid soldier")
    expect(world.balance() == 52 and not world.visible_carriers and not world.target_members
           and world.removals == ["CHANGED_DIMENSION", "DISCARDED"],
           "Recall changed the silver or left a second visible carrier")
    return {"state": row["State"], "paid_id": row["Id"], "slot": row["Slot"],
            "generation": row["Generation"], "health": row["Health"],
            "attack_cooldown": row["EntityData"]["ForgeData"]["ArmyAttackCooldown"],
            "saved_carrier_uuid": row["EntityData"]["UUID"], "silver_balance": world.balance()}


def manual_recall_after_handoff(classes, archived):
    world, carrier, row = arrive(classes, archived)
    # Hypothetical input to the released code. No repair or persistent handoff is installed.
    row["Dimension"] = END
    old_row = deepcopy(row)
    carrier.fields["target"] = world.player
    world.goal_tick(carrier)
    expect(not carrier.fields["discarded"] and world.nav_stops == 1 and carrier.fields["target"] is None
           and row == old_row, "A valid arrival could not safely idle while its owner remained in the Overworld")
    start = world.world_tick
    expect(world.vm.invoke(RECALL, None, [world.player]) == 1 and row["RecallAt"] == start + 40
           and world.recall_lookups[-1] == (END, carrier.fields["uuid"]) and not carrier.fields["discarded"],
           "Manual recall failed to find the accepted carrier across dimensions")
    world.world_tick = start + 39
    world.goal_tick(carrier)
    expect(row["State"] == "DEPLOYED" and not carrier.fields["discarded"] and world.nav_stops == 2,
           "The scheduled recall executed a tick early")
    world.world_tick += 1
    world.goal_tick(carrier)
    expect(world.nav_stops == 2 and world.player.fields["level"] is world.world,
           "Recall at the deadline did not precede the cross-dimension idle branch")
    result = recalled(world, row, carrier, old_row)
    saved = tag_payload(world)
    expect(world.vm.invoke(RECALL, None, [world.player]) == 0 and tag_payload(world) == saved,
           "Repeating recall after completion changed the returned reserve")
    return {"after_39_ticks": "DEPLOYED", "after_40_ticks": result, "repeat_recall_requests": 0}


def logout_then_first_online_tick(classes, archived, *, row_reconciled):
    world, carrier, row = arrive(classes, archived)
    expect(world.player.fields["level"] is world.world, "Owner must remain in the Overworld")
    world.vm.invoke(LOGOUT, None, [Object(LOGOUT_EVENT, {"player": world.player})])
    expect(row["RecallForced"] and row["RecallRequested"] and row["RecallAt"] == world.world_tick
           and not carrier.fields["discarded"] and world.recall_lookups[-1] == (END, carrier.fields["uuid"]),
           "Logout did not queue forced recall against the visible but dimension-mismatched actor")
    world.set_owner_online(False)
    offline_tag = tag_payload(world)
    world.goal_tick(carrier)
    expect(world.target_members.get(carrier.fields["uuid"]) is carrier and not carrier.fields["discarded"]
           and world.nav_stops == 1 and carrier.fields["target"] is None and tag_payload(world) == offline_tag,
           "Formation mutated the paid row or lost the admitted carrier while the owner was offline")
    if row_reconciled:
        row["Dimension"] = END
    world.set_owner_online(True)
    before = deepcopy(row)
    world.goal_tick(carrier)
    expect(carrier.fields["discarded"] and world.nav_stops == 1 and world.balance() == 52,
           "The first owner-visible formation tick did not decide the matched or stale carrier")
    if row_reconciled:
        outcome = recalled(world, row, carrier, before)
    else:
        expect(row == before and row["State"] == "DEPLOYED" and not world.visible_carriers
               and not world.target_members and world.removals == ["CHANGED_DIMENSION", "DISCARDED"],
               "A stale row unexpectedly survived with a carrier or was safely returned")
        outcome = {"state": row["State"], "paid_id": row["Id"], "forced_recall_still_pending": row["RecallForced"],
                   "recorded_dimension": row["Dimension"], "live_destination_carrier": False,
                   "silver_balance": world.balance()}
    return {"while_owner_offline": "LIVE_IN_DESTINATION", "first_online_formation_tick": outcome}


def recall_with_old_source_visible(classes, archived, *, record_dimension, stale_generation=False, target_first=False):
    world, current, row = arrive(classes, archived)
    carrier_id = current.fields["uuid"]
    if record_dimension is None:
        del row["Dimension"]
    else:
        row["Dimension"] = record_dimension
    expect(world.vm.invoke(RECALL, None, [world.player]) == 1, "Could not set the recall deadline")
    world.world_tick = row["RecallAt"]
    # Supply an independently read old world snapshot, with the UUID still
    # present in its origin level and an observably older payload.
    old_source = Object(SOLDIER, current.fields | {"f_19853_": world.world, "health": 201.0,
                                                  "tag": deepcopy(current.fields["tag"])})
    old_source.fields["tag"]["ArmyAttackCooldown"] = 8
    if stale_generation:
        old_source.fields["tag"]["ArmyGeneration"] -= 1
    world.visible_carriers[(world.world, carrier_id)] = old_source
    first = world.end if target_first else world.world
    second = world.world if target_first else world.end
    world.recall_scan_order = [first, second]
    world.recall_lookups.clear()
    expect(world.vm.invoke(RECALL, None, [world.player]) == 1
           and world.recall_lookups == [(world.dims[first], carrier_id)],
           "The released scan did not terminate at the first same-UUID soldier")
    after_click = row["State"]
    if record_dimension == END and not target_first:
        expect(after_click == "DEPLOYED" and not current.fields["discarded"] and not old_source.fields["discarded"],
               "The rejected origin did not hide the valid destination from the recall click")
    else:
        expect(after_click == "RESERVE", "The first matching level did not settle the due recall")
    for actor in (current, old_source):
        if not actor.fields["discarded"]:
            world.goal_tick(actor)
    expect(row["State"] == "RESERVE" and not world.visible_carriers and not world.target_members
           and world.balance() == 52 and current.fields["discarded"] and old_source.fields["discarded"],
           "Formation did not leave one reserve row and retire both runtime copies")
    winner = current if record_dimension == END or target_first else old_source
    expect(row["EntityData"]["UUID"] == carrier_id and row["Health"] == winner.fields["health"]
           and row["EntityData"]["ForgeData"]["ArmyAttackCooldown"] == winner.fields["tag"]["ArmyAttackCooldown"]
           and row["Id"] == winner.fields["tag"]["ArmySoldier"]
           and row["Generation"] == winner.fields["tag"]["ArmyGeneration"],
           "A different carrier payload was saved by the recall")
    return {"record_dimension_at_click": record_dimension,
            "first_scanned_dimension": world.dims[first], "lookups_before_break": 1,
            "state_after_click": after_click, "state_after_surviving_carriers_tick": row["State"],
            "stored_snapshot_from": world.dims[winner.fields["f_19853_"]], "stored_health": row["Health"],
            "stored_attack_cooldown": row["EntityData"]["ForgeData"]["ArmyAttackCooldown"],
            "remaining_live_copies": 0, "silver_balance": world.balance()}


def main():
    audit = AUDIT / "resume-20261203"
    history = [pin(checked(audit / name, sha)) for name, sha in PRIOR.items()]
    archive, saved = load_purchase()
    classes, binding = inputs({ARMY, MENU, ROSTER, TRINKETS, SOLDIER, NETHER_LOCK, RITUAL},
                              FORGE_INPUTS | SYMBOLS | NATIVE)
    signatures = {}
    results = {}
    for origin, (cls, sha) in goal_inputs().items():
        method, = (m for m in cls.scope["methods"] if m["name"] == GOAL_TICK.name)
        signatures[origin] = [r for r in method_signature(method, cls) if r[0] < FIRST_POSITION_LOOKUP]
        bound = classes | {GOAL: cls}
        results[origin] = {"formation_class_sha256": sha,
                           "manual_recall_with_reconciled_dimension": manual_recall_after_handoff(bound, saved),
                           "logout_then_unreconciled": logout_then_first_online_tick(bound, saved, row_reconciled=False),
                           "logout_then_reconciled": logout_then_first_online_tick(bound, saved, row_reconciled=True),
                           "recall_with_old_source_visible": {
                               "source_first_old_generation": recall_with_old_source_visible(
                                   bound, saved, record_dimension=END, stale_generation=True),
                               "source_first_same_generation": recall_with_old_source_visible(
                                   bound, saved, record_dimension=END),
                               "destination_first_same_generation": recall_with_old_source_visible(
                                   bound, saved, record_dimension=END, target_first=True),
                               "old_player_row_source_first": recall_with_old_source_visible(
                                   bound, saved, record_dimension=WORLD),
                               "missing_dimension_source_first": recall_with_old_source_visible(
                                   bound, saved, record_dimension=None),
                               "missing_dimension_destination_first": recall_with_old_source_visible(
                                   bound, saved, record_dimension=None, target_first=True),
                           }}
    expect(signatures["shared_release_carrier"] == signatures["project_install"],
           "Installed and exported formation prefixes differ")
    release = results["shared_release_carrier"]
    install = results["project_install"]
    expect(all(install[k] == release[k] for k in release if k != "formation_class_sha256"),
           "The two independently evaluated formation classes disagreed")
    receipt = {"scope": "COD6 accepted End carrier and owner availability before the first formation decision",
               "prior_results": history, "archive_start": archive, "binding": binding,
               "formation_cutoff_pc": FIRST_POSITION_LOOKUP, "agreement": True, "results": results,
               "native_game_status": "NOT_RUN", "production_writes": 0, "formal_reference_credit": 0,
               "limits": ["The copied row dimension is a proposed input state; the shipped portal path did not write it.",
                          "The old source snapshot and traversal order are fixture inputs. This does not show that the "
                          "two copies coexisted in an archived game or that both can ever be admitted to the same level.",
                          "The missing Dimension field is a synthetic compatibility input.",
                          "The fixture sequences callbacks and supplies membership/storage seams; world-thread scheduling, "
                          "independent-save durability and a migration implementation were not tested."]}
    print(json.dumps(receipt, default=str, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
