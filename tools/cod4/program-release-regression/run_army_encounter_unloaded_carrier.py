"""Test how encounter evacuation handles one original visible or unloaded carrier."""

from copy import deepcopy
import json

from deadline_loot_inputs import checked, expect, inputs
from release_program import Method, Object
from run_army_carrier_handoff_order import LOGOUT, LOGOUT_EVENT
from run_army_lifecycle_order import CHANGED_DIMENSION_EVENT, FORGE_INPUTS, ROSTER_DIMENSION
from run_army_paid_carrier_lineage import PaidMovement, active_identity, purchase_source
from run_army_recall_storage_edges import (
    ARMY, MENU, NETHER_LOCK, RITUAL, ROSTER, SOLDIER, SYMBOLS, TRINKETS, tag_payload,
)
from run_army_roster_recovery import GOAL, goal_inputs
from run_army_roster_repair import COMPOUND, POS, VEC
from run_fixture import AUDIT, MC, SERVER_LEVEL, SERVER_PLAYER, pin


FINISH = Method(ARMY, "finish", f"(L{SERVER_PLAYER};ZLjava/lang/String;)V")
BEFORE_VICTORY = 310
BOX = MC + "world/phys/AABB"
PRIOR = "resume-20261203/cod6-army-paid-carrier-lineage.json"
SHA = "02aa66f9d8824ecf00b8938bc18bd3ae6df4b584a61c83f65fba9b2f6bdea2da"


class Evacuation(PaidMovement):
    def static(self, owner, name, descriptor):
        if (owner, name) == (ARMY, "DIM"):
            return self.dims[self.return_world]
        return super().static(owner, name, descriptor)

    def invoke(self, method, receiver, args):
        key = method.owner, method.name
        if key == (POS, "m_122022_"):
            expect(args == [0], "This encounter's fixture center must be the origin")
            return (0, 0, 0)
        if key == (VEC, "m_82512_"):
            return self.vector(*(n + 0.5 for n in args[0]))
        if key == (BOX, "<init>"):
            return None
        if key == (BOX, "m_82400_"):
            return receiver
        if key == (SERVER_LEVEL, "m_6443_"):
            expect(receiver is self.return_world, "Encounter body cleanup tried a different dimension")
            return []  # No encounter-tagged boss or summoned enemy. The paid carrier has only roster tags.
        if key == (COMPOUND, "m_128350_"):
            receiver[args[0]] = args[1]
            return None
        return super().invoke(method, receiver, args)


def replay(classes, saved, *, phase, temporarily_absent):
    w = Evacuation(classes, saved)
    w.set_level(w.return_world)
    w.room = w.roster.setdefault("Encounter", {})
    w.room["Phase"] = "PREPARE"
    w.open_desk(None)
    expect(w.command(40)[1] and w.command(10)[1], "Paid deployment failed in prepared arena")
    actor, = w.admitted
    row, = w.roster["Soldiers"]
    identity = active_identity(w, row, actor)
    actor.fields["health"] = 321.0
    actor.fields["tag"]["ArmyAttackCooldown"] = 19
    saved_row = deepcopy(row)
    w.room["Phase"] = phase
    w.set_level(w.end)
    w.vm.invoke(ROSTER_DIMENSION, None, [Object(CHANGED_DIMENSION_EVENT, {"player": w.player})])
    w.vm.invoke(LOGOUT, None, [Object(LOGOUT_EVENT, {"player": w.player})])
    expect(row == saved_row and not w.recall_lookups and not actor.fields["discarded"],
           "Dimension change or logout forced a recall while the encounter was still inside")
    w.restore(tag_payload(w))
    w.set_level(w.end)
    row, = w.roster["Soldiers"]
    expect(row == saved_row and w.room["Phase"] == phase, "Relogin fixture did not restore the same prepared/active roster")
    if temporarily_absent:
        expect(w.visible_carriers.pop((w.return_world, identity["carrier_uuid"])) is actor,
               "Only the exact paid carrier can be hidden from the loaded-level lookup")
    w.vm.execute(FINISH, {0: w.player, 1: False, 2: "fixture exit"}, 0, stop_before=BEFORE_VICTORY)
    expect(w.room["Phase"] == "LOST" and row["Id"] == identity["paid_id"] and "Entity" not in row
           and not ({"RecallAt", "RecallRequested", "RecallForced"} & row.keys()) and w.balance() == 52,
           "The released outcome did not settle the same paid row")
    if temporarily_absent:
        expect(row["State"] == "WOUNDED" and row["Health"] == 0.0 and not actor.fields["discarded"]
               and not w.visible_carriers, "Unknown visibility did not take the unconfirmed casualty branch")
        after_finish = deepcopy(row)
        w.restore(tag_payload(w))
        w.set_level(w.end)
        w.visible_carriers[(w.return_world, identity["carrier_uuid"])] = actor
        expect(actor.fields["health"] == 321.0, "The dormant exact carrier must still be healthy")
        w.formation_prefix(actor)
        [restored] = w.roster["Soldiers"]
        expect(actor.fields["discarded"] and restored == after_finish and not w.visible_carriers,
               "Reappearing healthy original unexpectedly repaired the recorded casualty")
    else:
        expect(row["State"] == "RESERVE" and row["Health"] == 321.0 and actor.fields["discarded"]
               and row["EntityData"]["UUID"] == identity["carrier_uuid"]
               and row["EntityData"]["ForgeData"]["ArmyAttackCooldown"] == 19,
               "Visible arena carrier was not recalled with its exact retained runtime state")
    return {"original": identity, "phase_at_travel_and_logout": phase, "first_relog_still_deployed": True,
            "visible_during_finish": not temporarily_absent, "finish_result": row["State"], "stored_health": row["Health"],
            "late_healthy_original_discarded": temporarily_absent and actor.fields["discarded"], "silver": w.balance()}


def main():
    archive, player = purchase_source()
    prior = pin(checked(AUDIT / PRIOR, SHA))
    classes, binding = inputs({ARMY, MENU, ROSTER, TRINKETS, SOLDIER, NETHER_LOCK, RITUAL}, FORGE_INPUTS | SYMBOLS)
    instructions = {r["offset"]: r for r in classes[ARMY].method_body(FINISH)}
    expect(" / recallNow / " in instructions[195]["constant"] and " / changed / " in instructions[307]["constant"]
           and instructions[BEFORE_VICTORY]["op"] == "op_1b", "Encounter settlement slice no longer ends before rewards")
    results = {}
    for carrier, (goal, sha) in goal_inputs().items():
        bound = classes | {GOAL: goal}
        results[carrier] = {"formation_class_sha256": sha, "cases": [
            replay(bound, player, phase=phase, temporarily_absent=absent)
            for phase in ("PREPARE", "ACTIVE") for absent in (False, True)
        ]}
    expect(results["project_install"]["cases"] == results["shared_release_carrier"]["cases"],
           "The installation and release outcomes differ")
    print(json.dumps({"scope": "COD6 encounter exit and the exact paid carrier when world visibility changes",
                      "prior": prior, "native_purchase": archive, "binding": binding, "results": results,
                      "native_game_status": "NOT_RUN", "production_writes": 0, "formal_reference_credit": 0,
                      "limits": ["The encounter exit prefix is released bytecode, including forced recall and the "
                                 "unconfirmed casualty transition. Phase ACTIVE, movement completion, missing loaded "
                                 "entity and subsequent reappearance are controlled inputs.",
                                 "No natural chunk unload sequence, full encounter or live save was exercised. "
                                 "Reward and evacuation side effects follow the slice cutoff."]},
                     default=str, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
