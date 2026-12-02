"""Reapply retained return/flinch/swing poses to known fixed root separations."""
from collections import defaultdict
import csv
import json

import numpy as np

from check_guard_contact import EPS, arm_surfaces, rounded, write_csv
from guard_contact_geometry import HERE, ROOT, arm_chain, bounds, load, margin, part_label, pin, prior

SOURCE = prior.AUDIT/"resume-20261126/t35-turn-return-pose.csv"
CASES = ((2,5,"shield","shield"),(4,5,"crossbow","iron_sword"))
CONTROLS = ("retained_pose","without_flinch","without_swing","without_either")


def joints(row,role,root,control):
    tick = int(row["tick"])
    drop_hurt = control in ("without_flinch","without_either")
    drop_swing = control in ("without_swing","without_either")
    return [arm_chain(role,0,float(row["walk_amount"]),float(row["input_body_yaw"]),side,root,
                      limb=float(row["walk_phase"]),age=40+tick+.5,
                      attack=0 if drop_swing else float(row["input_swing"]),
                      hurt=0 if drop_hurt else float(row["input_hurt"])) for side in (0,1)]


def retained_inputs():
    by_case = defaultdict(dict)
    max_diff = 0
    with SOURCE.open() as f:
        for row in csv.DictReader(f):
            by_case[row["case"]][int(row["tick"])] = row
            chain = joints(row,"BLADE",np.zeros(3),"retained_pose")
            grip = np.asarray([float(row[f"main_grip_{axis}"]) for axis in "xyz"])
            max_diff = max(max_diff,float(np.linalg.norm(chain[0]["grip"][0]-grip)))
    assert len(by_case)==3 and all(len(v)==28 for v in by_case.values())
    assert max_diff<3.e-6, max_diff
    return by_case,max_diff


def held_mesh(gear,arms,meshes):
    hand,basis = arms[int(gear=="shield")]["grip"]
    return meshes[gear]@basis.T+hand


def max_limb_contact(weapon,limbs,name):
    contacts = []
    for bone,geometry in limbs.items():
        if prior.interval_gap(bounds(weapon),bounds(geometry)) > 0:
            continue
        sep,p,_,_ = margin(weapon,geometry)
        if sep < -EPS:
            contacts.append((sep,bone,part_label(name,p)))
    return min(contacts,default=(None,None,None))


def run_pair(input_poses,meshes,case,spacing,control):
    first,second,name_a,name_b = case
    center_a = prior.slot_offset(first,0,spacing)
    center_b = prior.slot_offset(second,0,spacing)
    role_a = "CROSSBOW" if name_a=="crossbow" else "SHIELD"
    results = []
    for tick, front in input_poses["front_return"].items():
        rear = input_poses["rear_return"][tick]
        # The authored swing follows the guard holding a sword. The crossbow
        # receives the trace without a sword attack and keeps its IK grip.
        pose_a,pose_b = (rear,front) if role_a=="CROSSBOW" else (front,rear)
        arms_a = joints(pose_a,role_a,center_a,control)
        arms_b = joints(pose_b,"SHIELD",center_b,control)
        gear_a = held_mesh(name_a,arms_a,meshes)
        gear_b = held_mesh(name_b,arms_b,meshes)
        sep,a,b,_ = margin(gear_a,gear_b)
        first_hit = max_limb_contact(gear_a,arm_surfaces(arms_b),name_a)
        second_hit = max_limb_contact(gear_b,arm_surfaces(arms_a),name_b)
        results.append({"slot_a":first,"slot_b":second,"item_a":name_a,"item_b":name_b,
                        "spacing":spacing,"control":control,"tick":tick,
                        "source_pose_swing_a":pose_a["input_swing"],"source_pose_swing_b":pose_b["input_swing"],
                        "source_pose_hurt":pose_a["input_hurt"],
                        "weapon_sat_margin":rounded(sep),"item_a_part":part_label(name_a,a),"item_b_part":part_label(name_b,b),
                        "item_a_to_limb_b":first_hit[1],"item_a_part_touching_limb":first_hit[2],
                        "item_a_to_limb_margin":rounded(first_hit[0]) if first_hit[0] is not None else None,
                        "item_b_to_limb_a":second_hit[1],"item_b_part_touching_limb":second_hit[2],
                        "item_b_to_limb_margin":rounded(second_hit[0]) if second_hit[0] is not None else None})
    return results


def main():
    input_poses,max_diff = retained_inputs()
    _,meshes = load()
    outputs,summary = [],[]
    for case in CASES:
        for spacing in (.35,.775,1.25,2.5):
            cases = {}
            for control in CONTROLS:
                rows = run_pair(input_poses,meshes,case,spacing,control)
                outputs.extend(rows)
                cases[control] = rows
            baseline = cases["retained_pose"]
            changes = {}
            for k,rows in cases.items():
                added,removed = [],[]
                for old,now in zip(baseline,rows,strict=True):
                    before,after = old["weapon_sat_margin"] < -EPS, now["weapon_sat_margin"] < -EPS
                    if after and not before:
                        added.append(now["tick"])
                    if before and not after:
                        removed.append(now["tick"])
                changes[k] = {"added_equip_to_equip_intersection_ticks":added,
                              "removed_equip_to_equip_intersection_ticks":removed}
            summary.append({"pair":list(case),"spacing":spacing,
                            "weapon_crossing_ticks":[r["tick"] for r in baseline if r["weapon_sat_margin"] < -EPS],
                            "weapon_to_arm_ticks":[r["tick"] for r in baseline if r["item_a_to_limb_b"] or r["item_b_to_limb_a"]],
                            "deepest_weapon_crossing":min(baseline,key=lambda r:r["weapon_sat_margin"]),
                            "comparative_changes":changes})
    evidence = write_csv("return-gear-controls.csv",outputs)
    report = {"status":"RETARGETED_RETAINED_OFFLINE_POSE_CONTROLS",
              "original_84_grip_reconstruction_error_blocks":max_diff,"source":pin(SOURCE),
              "scope":"Retained return/hurt poses sampled at fixed roots. Poses coupled only for the counterfactual; "
                      "retained probe holds no simultaneous movement or world position. Not a source of native damage or arrival timing.",
              "samples":len(outputs),"artifact":evidence,"results":summary}
    (HERE/"return-gear-summary.json").write_text(json.dumps(report,indent=2)+"\n")
    print(len(outputs),max_diff)


if __name__ == "__main__":
    main()
