"""Locate real weapon and selected arm surfaces in the retained nine-guard fixture."""
from collections import Counter, defaultdict
import csv
import itertools
import json

import numpy as np

from guard_contact_geometry import HERE, PREV, ROOT, axes, bounds, box, load, margin, part_label, pin, prior, world_arms

EPS = 1.e-6
FOCUS = ((2,5,"shield","shield"), (4,5,"crossbow","iron_sword"), (1,4,"crossbow","crossbow"))


def write_csv(name, records):
    path = HERE/name
    with path.open("w",newline="") as out:
        writer = csv.DictWriter(out,records[0].keys(),lineterminator="\n")
        writer.writeheader()
        writer.writerows(records)
    return pin(path)


def rounded(value):
    return round(float(value),8)


def arm_surfaces(chains):
    joints = {}
    for side,local in zip(("right","left"),chains,strict=True):
        sign = 1 if side == "left" else -1
        profiles = (
            ("upper_arm",(-1.45,0,-1.625),(2.9,4.5,3.25)),
            ("elbow",(-1.25,0,-1.35),(2.5,.65,2.7)),
            ("forearm",(-1.2,0,-1.325),(2.4,4.1,2.65)),
            ("forearm_armour",(-1.15,.4,-1.3),(2.3,2.8,.65)),
            ("forearm_wrap_0",(-1.27,.65,-1.47),(2.54,.38,2.95)),
            ("forearm_wrap_1",(-1.27,2.4,-1.47),(2.54,.38,2.95)),
            ("hand",(-.9,0,.38),(1.8,1.6,.55)),
        )
        for name,lo,size in profiles:
            joint = "forearm" if name.startswith("forearm_") else name
            pos,rot = local[joint]
            pts = box(np.asarray(lo)/16,(np.asarray(lo)+size)/16)
            joints[f"{side}_{name}"] = pts@rot.T+pos
        for k in range(2):
            pos,rot = local["upper_arm"]
            weld = np.array([sign*k*.32,-.6+k*.8,0])/16
            points = box(np.array([-2.05,0,-2.25])/16,np.array([2.05,1.15,2.25])/16)
            joints[f"{side}_pauldron{k}"] = (points@axes(2,-sign*.12).T+weld)@rot.T+pos
        pos,rot = local["hand"]
        for k in range(4):
            corner = np.array([-.85+k*.44,.25,-.8])
            for segment,height,depth,shift in ((0,.48,1.2,0),(1,.8,.4,.4)):
                start = corner+[0,shift,0]
                points = box(start/16,(start+[.37,height,depth])/16)
                joints[f"{side}_finger{k}_{segment}"] = points@rot.T+pos
        thumb = np.array([sign*.83,.1,-.17])/16
        points = box(np.array([-.24,0,-.275])/16,np.array([.24,1.25,.275])/16)
        joints[f"{side}_thumb"] = (points@axes(2,sign*.35).T+thumb)@rot.T+pos
    return joints


def rigid_cuboid_contacts(frames,meshes):
    overlap = []
    origin_error = 0.0
    fixture = list(frames.items())
    for (track,direction,frame),rows in fixture:
        poses = {}
        for slot,row in rows.items():
            arms,objects = world_arms(row,meshes)
            poses[slot] = objects
            for side,field in enumerate(("grip_r","grip_l")):
                delta = arms[side]["grip"][0] - prior.scalar(row,field)
                origin_error = max(origin_error,float(np.linalg.norm(delta)))
        for i,j in prior.ALL_PAIRS:
            for a,b in itertools.product(poses[i],poses[j]):
                first,second = poses[i][a],poses[j][b]
                if prior.interval_gap(bounds(first),bounds(second)) > 0:
                    continue
                depth,p,q,count = margin(first,second)
                if depth >= -EPS:
                    continue
                overlap.append({"track":track,"direction":direction,"frame":frame,"slot_a":i,"slot_b":j,
                                "adjacent":(i,j) in prior.ADJACENT, "item_a":a,"item_b":b,
                                "cube_a":part_label(a,p),"cube_b":part_label(b,q),
                                "margin":rounded(depth),"cuboid_pairs":count})
    assert origin_error < 1.e-5, origin_error
    digest_groups = {(r["track"],r["direction"],r["frame"],r["slot_a"],r["slot_b"])
                     for r in overlap if r["adjacent"]}
    previous = set()
    with (PREV/"t35-guard-weapon-clearance.csv").open() as f:
        for r in csv.DictReader(f):
            if r["spacing"] == "0.34999999" and r["weapon_sat_margin"] and float(r["weapon_sat_margin"]) < -EPS:
                previous.add((r["track"],*(int(r[k]) for k in ("direction","frame","slot_i","slot_j"))))
    assert digest_groups == previous
    return overlap,origin_error


def bounds_of_runs(samples):
    result = []
    by_label = defaultdict(list)
    for row in samples:
        by_label[tuple(row[k] for k in ("case","track","control","spacing"))].append(row)
    for key,rows in by_label.items():
        assert len(rows) == 193
        cuts = []
        for index,r in enumerate(rows):
            if r["margin"] < -EPS:
                if cuts and cuts[-1][-1] == index-1:
                    cuts[-1].append(index)
                else:
                    cuts.append([index])
        result.append({**dict(zip(("case","track","control","spacing"),key,strict=True)),
                       "ranges_1_over_16_fixture_frame": [[rows[c[0]]["frame"],rows[c[-1]]["frame"]] for c in cuts],
                       "min_sample":min(rows,key=lambda r:r["margin"]),
                       "integer_frame_observed":any(r["margin"] < -EPS and r["frame"]%1 == 0 for r in rows)})
    return result


def transition_windows(frames,meshes):
    samples = []
    direction = 45
    spacings = (.35,.5,.6,.75,1.,1.25,2.27817559)
    for i,j,name_a,name_b in FOCUS:
        for track in ("stationary","carryover"):
            rows = frames[track,direction,0]
            controls = [(s,"fixture") for s in spacings]
            controls.extend((.35,key) for key in ("no_body_turn","parallel_body_turn","frozen_wrist","no_stride"))
            for spacing,control in controls:
                centers = {s:prior.slot_offset(s,direction,spacing) for s in (i,j)}
                for frame in np.arange(193)/16:
                    angle = frame*7.5
                    amount = .6*.6**(frame/2) if track == "carryover" and control != "no_stride" else 0
                    objects = []
                    for s in (i,j):
                        added = angle if (s//3)%2 == 0 or control == "parallel_body_turn" else -angle
                        yaw = direction + (0 if control == "no_body_turn" else added)
                        _,held = world_arms(rows[s],meshes,frame=frame,yaw=yaw,amount=amount,root=centers[s],
                                            freeze_wrist=control=="frozen_wrist")
                        objects.append(held[name_a if s == i else name_b])
                    depth,p,q,count = margin(*objects)
                    samples.append({"case":f"{i}-{j}:{name_a}:{name_b}","track":track,"spacing":spacing,
                                    "control":control,"frame":float(frame),"amount":rounded(amount),
                                    "margin":rounded(depth),"part_a":part_label(name_a,p),"part_b":part_label(name_b,q),
                                    "overlapping_cuboid_pairs":count})
    return samples,bounds_of_runs(samples)


def arm_contacts(frames,meshes):
    results = []
    for i,j,item_a,item_b in FOCUS:
        for track in ("stationary","carryover"):
            for frame in range(13):
                rows = frames[track,45,frame]
                samples = {slot:world_arms(rows[slot],meshes) for slot in (i,j)}
                for held,other,name in ((i,j,item_a),(j,i,item_b)):
                    weapon = samples[held][1][name]
                    for joint,cube in arm_surfaces(samples[other][0]).items():
                        if prior.interval_gap(bounds(weapon),bounds(cube)) > 0:
                            continue
                        depth,ix,_,count = margin(weapon,cube)
                        if depth < -EPS:
                            results.append({"track":track,"frame":frame,"weapon_slot":held,"arm_slot":other,
                                            "weapon":name,"weapon_part":part_label(name,ix),"body_joint_or_surface":joint,
                                            "margin":rounded(depth),"weapon_cuboids_hit":count})
    return results


def main():
    frames,meshes = load()
    source = ROOT/"src/main/java/com/dynasty/client/character/DynastyCharacterModel.java"
    for anchor in ('guard?.8f:1', 'arm=archer?4.9f:general?5.1f:4.5f', 'new Vector3f(0,3.8f,-5.8f)',
                   'box(forearm,-1.15f,.4f,-1.3f,2.3f,role', 'box(hand,-.9f,0,.38f,1.8f,1.6f,.55f,SKIN)',
                   'box(hand,-.85f+finger*.44f,.65f,-.8f,.37f,.8f,.4f,SKIN)'):
        assert anchor in source.read_text(), anchor
    overlap,max_error = rigid_cuboid_contacts(frames,meshes)
    transitions,segments = transition_windows(frames,meshes)
    arms = arm_contacts(frames,meshes)
    by_pair = Counter((r["slot_a"],r["slot_b"],r["item_a"],r["item_b"]) for r in overlap)
    nominal = sorted((r for r in overlap if not r["adjacent"]),key=lambda r:r["margin"])
    out = {"status":"NINE_GUARD_COMPLETE_WEAPON_CARTESIAN_TEST_FOCUS_UPPER_LIMBS",
           "basis_source":pin(source),"previous_clearance_receipt":pin(PREV/"receipt.json"),
           "position_control_max_error_blocks":max_error, "number_of_nine_actor_frames":len(frames),
           "slot_pairs_per_frame":len(prior.ALL_PAIRS),
           "distinct_overlaps_including_more_than_one_item_per_slot_pair":len(overlap),
           "strongest_nonadjacent_sample":nominal[0] if nominal else None,
           "largest_pairs":[{"pair":list(pair),"samples":count} for pair,count in by_pair.most_common()],
           "upper_arm_audit": {"scope":"Three selected directional pairs at 45° only. Actual shoulder, upper-arm, "
                                 "elbow, forearm layers, hands, thumb and fingers. Other body cuboids untested.",
                               "positive_samples":len(arms),"strongest_samples":sorted(arms,key=lambda r:r["margin"])[:6]},
           "subframe_windows":segments}
    out["saved"] = [write_csv(name,data) for name,data in (
        ("equipped-contact.csv",overlap),("subframe-windows.csv",transitions),("weapon-upper-limb-contact.csv",arms))]
    (HERE/"guard-contact-summary.json").write_text(json.dumps(out,indent=2)+"\n")
    print(len(overlap),len(nominal),len(transitions),len(arms),max_error)


if __name__ == "__main__":
    main()
