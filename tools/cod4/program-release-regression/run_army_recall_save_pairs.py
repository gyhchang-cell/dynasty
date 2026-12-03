"""Cross old/new player saves with stored/removed carrier images after normal recall."""

import argparse
from copy import deepcopy
import json

from deadline_loot_inputs import expect, inputs
from release_program import Object
from run_army_lifecycle_order import FORGE_INPUTS
from run_army_recall_storage_edges import (
    ARMY, GOAL, MENU, NETHER_LOCK, RITUAL, ROSTER, SOLDIER, SYMBOLS, TRINKETS, VALID, OriginalRoster, goal_inputs,
    load_purchase, tag_payload,
)
from run_army_roster_recovery import COMPLETE, RECALL, deploy


PAIRS = {
    "both_old": ("before", "present", "RESERVE"),
    "only_player_updated": ("after", "present", "RESERVE"),
    "only_world_updated": ("before", "removed", "DEPLOYED"),
    "both_updated": ("after", "removed", "RESERVE"),
}


def normal_edges(classes, archived):
    w = OriginalRoster(classes, archived)
    carrier = w.buy_record_to_active_carrier()
    carrier.fields["health"] = 217.0
    carrier.fields["tag"]["ArmyAttackCooldown"] = 11
    expect(w.vm.invoke(RECALL, None, [w.player]) == 1, "Recall did not queue")
    row, = w.roster["Soldiers"]
    clock = row["RecallAt"]
    w.world_tick = clock - 1
    expect(not w.vm.invoke(COMPLETE, None, [w.player, carrier]), "Recall completed one tick early")
    before = tag_payload(w)
    old_world = {key: deepcopy(carrier.fields[key]) for key in
                 ("uuid", "tag", "loaded", "health", "ownerId", "discarded")}
    w.world_tick = clock
    expect(w.vm.invoke(COMPLETE, None, [w.player, carrier]) and not w.visible_carriers,
           "Original did not recall exactly at the deadline")
    after = tag_payload(w)
    expect(row["State"] == "RESERVE" and row["Health"] == 217.0
           and row["EntityData"]["ForgeData"]["ArmyAttackCooldown"] == 11, "Receipt lost preexisting carrier state")
    return {"before": before, "after": after}, old_world, clock


def pair(classes, archived, snapshots, old_world, clock, combo):
    player, world, expected = combo
    w = OriginalRoster(classes, archived)
    w.carrier_uuid_start += 100
    w.restore(snapshots[player])
    w.world_tick = clock
    if world == "present":
        actor = install_carrier(w, old_world)
        # A successful recall stored RESERVE before it removed the actor.
        # Reopening an older world image should safely reject that stale actor.
        if player == "after":
            w.formation_prefix(actor)
            expect(actor.fields["discarded"], "Previously dismissed carrier re-entered play")
        else:
            expect(w.vm.invoke(VALID, None, [actor, w.player]), "Coherent pre-recall carrier failed identity check")
            expect(w.vm.invoke(RECALL, None, [w.player]) == 1 and actor.fields["discarded"],
                   "Deadline did not return the still-existing live carrier")
    elif player == "before":
        expect(w.vm.invoke(RECALL, None, [w.player]) == 1, "Missing carrier was not found in the roster")
    row, = w.roster["Soldiers"]
    expect(row["State"] == expected and not w.visible_carriers and w.balance() == 52,
           "Mixed save changed owned silver or admitted a stale carrier")
    if expected == "RESERVE":
        expect("Entity" not in row and row["Health"] == 217.0 and
               row["EntityData"]["ForgeData"]["ArmyAttackCooldown"] == 11, "Restored reserve lost its asset payload")
        expect(deploy(w) == 1 and deploy(w) == 0 and w.balance() == 52 and len(w.admitted) == 1,
               "Recovered reserve failed once-only redeployment")
        replacement, = w.admitted
        expect(replacement.fields["uuid"] != old_world["uuid"] and replacement.fields["health"] == 217.0
               and replacement.fields["tag"]["ArmyAttackCooldown"] == 11,
               "First post-recovery deployment did not restore the original payload with a new carrier identity")
    else:
        expect(row["RecallRequested"] and row["Entity"] == old_world["uuid"] and deploy(w) == 0,
               "Player-only rollback created a replacement or erased evidence of an outstanding claim")
    return {"player_image": player, "world_carrier_image": world, "after_disposition": expected,
            "paid_id": row["Id"], "silver": w.balance(), "old_live_carriers_after_recovery": len(w.visible_carriers),
            "new_carriers_after_redeploy_attempts": len(w.admitted)}


def install_carrier(world, image):
    carrier = Object(SOLDIER, deepcopy(image) | {"f_19853_": world.world})
    world.visible_carriers[(world.world, carrier.fields["uuid"])] = carrier
    return carrier


def zero_health_still_available(classes, archived, snapshots, old_world, clock):
    w = OriginalRoster(classes, archived)
    w.restore(snapshots["before"])
    w.world_tick = clock
    dying = install_carrier(w, old_world | {"health": 0.0})
    expect(w.vm.invoke(RECALL, None, [w.player]) == 1 and dying.fields["discarded"],
           "Visible dead original did not leave a WOUNDED receipt")
    row, = w.roster["Soldiers"]
    expect(row["State"] == "WOUNDED" and row["Health"] == 0.0 and "Entity" not in row and w.balance() == 52,
           "A confirmed corpse was replaced as healthy or charged automatically")
    return {"still_visible_same_uuid": True, "final_state": row["State"], "health": row["Health"],
            "silver": w.balance(), "automatic_repair": False}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--pair", choices=PAIRS)
    arg = p.parse_args()
    source, archived = load_purchase()
    classes, binding = inputs({ARMY, MENU, ROSTER, TRINKETS, SOLDIER, NETHER_LOCK, RITUAL}, FORGE_INPUTS | SYMBOLS)
    goal, sha = goal_inputs()["project_install"]
    classes[GOAL] = goal
    snapshots, old_world, clock = normal_edges(classes, archived)
    report = {name: pair(classes, archived, snapshots, old_world, clock, PAIRS[name])
              for name in ((arg.pair,) if arg.pair else PAIRS)}
    controls = {} if arg.pair else {"dead_original_still_in_world": zero_health_still_available(
        classes, archived, snapshots, old_world, clock)}
    print(json.dumps({"scope": "COD6 normal recall write ordering, independently selected files",
                      "source_player": source, "binding": binding, "project_formation_goal_sha256": sha,
                      "recall_deadline_world_tick": clock, "cases": report, **controls,
                      "native_game_status": "NOT_RUN", "production_writes": 0, "formal_reference_credit": 0,
                      "limits": ["Normal bought-asset input and released state transitions. Selection of surviving "
                                 "save images and carrier visibility are fixture inputs.",
                                 "The zero-health case calls user-requested recall while the matching corpse remains "
                                 "visible, with no claim that a corpse runs its movement tick.",
                                 "No OS crash, real disk rollback or natural combat simulation."]},
                     default=str, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
