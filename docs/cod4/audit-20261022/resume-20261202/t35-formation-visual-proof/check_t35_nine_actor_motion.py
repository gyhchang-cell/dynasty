"""Extend the validated slot-motion fixture to every actor and check its live-shaped equipment."""
from collections import Counter
import itertools
import json
import math

import numpy as np

from local_t35 import HERE, pin, prior, write_csv
from check_t35_interpolation import angle_distance, anchor, gear_vertices, parse
from check_t35_projection import classify
from guard_contact_geometry import bounds, load, margin
from check_guard_contact import EPS, part_label, arm_surfaces
from check_return_gear import max_limb_contact

ROLES=("BLADE","CROSSBOW","SHIELD")
PAIRS=np.asarray(list(itertools.combinations(range(9),2)))


def stage(formation,mode):
    initial=-170 if mode=="counterclockwise" else 170
    order={"camera":initial,"clockwise":-100,"counterclockwise":100}[mode]
    previous=[{"yaw":initial,"root":prior.slot_offset(i,initial,formation=formation),
               "limb_speed":0.,"limb_position":0.} for i in range(9)]
    for tick in range(-2,95):
        actors=[]
        for slot,old in enumerate(previous):
            yaw=old["yaw"]
            target=initial if tick<0 else order
            delta=prior.slot_offset(slot,target,formation=formation)-old["root"]
            dist=float(np.linalg.norm(delta))
            blocked=slot==1 and mode!="camera" and 0<=tick<7
            hurt=slot==1 and mode!="camera" and tick==2
            step=0 if blocked or dist<.12 else min(.25,dist)
            root=old["root"]
            if step:
                root=root+delta*step/dist
                desired=math.degrees(math.atan2(-delta[0],delta[2]))
                yaw=angle_distance(0,yaw+np.clip(angle_distance(yaw,desired),-20,20))
            old_speed=1.5 if hurt else old["limb_speed"]
            speed=old_speed+.4*(min(4*step,1.)-old_speed)
            actors.append({"tick":tick,"yaw":yaw,"root":root,"old_limb_speed":old_speed,"hurt":hurt,
                           "limb_speed":speed,"limb_position":old["limb_position"]+speed})
        yield tick,list(zip(actors,previous,strict=True))
        previous=actors


def snapshots(actors,meshes,alpha):
    roots,items=[],[]
    for slot,(now,old) in enumerate(actors):
        role=ROLES[slot%3]
        _,root,rig=anchor(now,old,alpha,role)
        roots.append(root)
        items.append({n:gear_vertices(rig,n,meshes) for n,_ in prior.EQUIPPED[role]})
    return np.asarray(roots),items


def union_bound(items):
    lo,hi=zip(*(bounds(v) for v in items.values()),strict=True)
    return np.min(lo,axis=0),np.max(hi,axis=0)


def sweep_root_hitboxes(actors,through):
    """Roots are piecewise linear in this fixture. Cover both planar axes continuously."""
    start=np.asarray([old["root"] for _,old in actors])
    end=np.asarray([now["root"] for now,_ in actors])
    a,b=PAIRS[:,0],PAIRS[:,1]
    base=(start[a]-start[b])[:,(0,2)]
    speed=(end[a]-end[b])[:,(0,2)]-base
    full=np.abs(speed)<1.e-11
    half=.6-1.e-8
    valid=(~full | (np.abs(base)<half)).all(axis=1)
    denom=np.where(full,1.,speed)
    a,b=(-half-base)/denom,(half-base)/denom
    enter=np.where(full,-np.inf,np.minimum(a,b)).max(axis=1)
    leave=np.where(full,np.inf,np.maximum(a,b)).min(axis=1)
    return valid & (np.maximum(enter,0)<np.minimum(leave,through))


def describe_found_contact(event,meshes):
    match=next(actor for tick,actor in stage(event["formation"],event["mode"]) if tick==event["tick"])
    cooked=[]
    for side in ("a","b"):
        slot=event[f"slot_{side}"]
        now,old=match[slot]
        role=ROLES[slot%3]
        yaw,root,rig=anchor(now,old,event["partial"],role)
        name=event[f"weapon_{side}"]
        cooked.append((root,name,gear_vertices(rig,name,meshes),arm_surfaces(rig),{
            "slot":slot,"root":root.tolist(),"body_yaw":yaw,"role":role,
            "main_hand_grip":rig[0]["grip"][0].tolist(),"offhand_grip":rig[1]["grip"][0].tolist(),
            "touching_cuboid":part_label(name,event[f"part_{side}_index"])
        }))
    a,b=cooked
    pair_center=(a[0]+b[0])/2+[0,.96,0]
    return {"record":event,"actors":[r[4] for r in cooked],
            "a_item_vs_b_arm":max_limb_contact(a[2],b[3],a[1]),
            "b_item_vs_a_arm":max_limb_contact(b[2],a[3],b[1]),
            "projection_readouts":[classify([a[2],b[2]],pair_center,0,view)[0] for view in (0,45,90,180)]}


def main():
    saved,_=parse()
    _,meshes=load()
    events=[]
    counts=[]
    max_root_error=0.
    max_yaw=0.
    total=0
    for (formation,mode),old in saved.items():
        state=Counter()
        ever_body_overlap=set()
        first_hit=None
        for tick,actors in stage(formation,mode):
            for slot in (1,7):
                now,_=actors[slot]
                reference=old[slot][tick][0]
                max_root_error=max(max_root_error,float(np.linalg.norm(now["root"]-reference["root"])))
                max_yaw=max(max_yaw,abs(angle_distance(reference["yaw"],now["yaw"])))
            for alpha in (0.,.5,1.):
                total+=len(PAIRS)
                root,items=snapshots(actors,meshes,alpha)
                low,high=map(np.asarray,zip(*(union_bound(v) for v in items),strict=True))
                a,b=PAIRS[:,0],PAIRS[:,1]
                delta=abs(root[a]-root[b])
                overlaps=(delta[:,0]<.6-1.e-8)&(delta[:,2]<.6-1.e-8)
                for ia,ib in PAIRS[overlaps]:
                    ever_body_overlap.update((int(ia),int(ib)))
                for ia,ib in PAIRS[sweep_root_hitboxes(actors,alpha)]:
                    ever_body_overlap.update((int(ia),int(ib)))
                state["root_hitbox_overlaps"]+=int(overlaps.sum())
                overlaps_bbox=((high[a]>=low[b]) & (high[b]>=low[a])).all(axis=1)
                for inter in np.flatnonzero(overlaps_bbox):
                    i,j=map(int,PAIRS[inter])
                    for name,x in items[i].items():
                        for name2,y in items[j].items():
                            if prior.interval_gap(bounds(x),bounds(y))>0:
                                continue
                            sep,p,q,_=margin(x,y)
                            if sep>=-EPS:
                                continue
                            result={"formation":formation,"mode":mode,"tick":tick,"partial":alpha,
                                    "slot_a":i,"slot_b":j,"weapon_a":name,"weapon_b":name2,
                                    "part_a_index":p,"part_b_index":q,"sat_margin":round(sep,8),
                                    "centre_distance":round(float(np.linalg.norm(root[i]-root[j])),8),
                                    "body_hitboxes_overlap_this_frame":bool(overlaps[inter]),
                                    "either_actor_hitbox_overlap_up_to_frame":i in ever_body_overlap or j in ever_body_overlap}
                            events.append(result)
                            state["equipment_overlaps"]+=1
                            state["equipment_overlaps_with_separated_hitboxes"]+=int(not overlaps[inter])
                            if first_hit is None:
                                first_hit=result
        counts.append({"formation":formation,"mode":mode,"counts":dict(state),"first_gear_intersection":first_hit})
    assert max_root_error<2.e-7 and max_yaw<6.e-5,(max_root_error,max_yaw)
    assert total==157140 and events
    witness=next(r for r in events if not r["either_actor_hitbox_overlap_up_to_frame"])
    report={"status":"NINE_ACTOR_SYNTHETIC_PATHS_AT_REAL_FORMATION_SLOT_TARGETS",
            "scope":"Shared deterministic path fixture generalized from retained slots 1 and 7, using official slot geometry. "
                    "The model path has no walls, collision response, entity pushing, or network. "
                    "An overlap flag uses registered horizontal hitboxes. Past overlap is checked over the "
                    "piecewise-linear root paths, independently of rendered items and visible skeleton.",
            "role_assignment_by_slot":["BLADE","CROSSBOW","SHIELD"]*3,
            "retained_pair_alignment":{"max_position_error_blocks":max_root_error,"max_body_yaw_error_degree":max_yaw,
                                      "instances":2910,"source":pin(prior.PAIR)},
            "sampled_pair_frames":total,"results":counts,"equipment_contacts":len(events),
            "first_equipment_contact_before_shared_hitbox_overlap":witness,
            "witness_local_mesh_and_cameras":describe_found_contact(witness,meshes),
            "csv":write_csv("moving-nine-actor-contact.csv",events)}
    (HERE/"moving-nine-actor-proof.json").write_text(json.dumps(report,indent=2)+"\n")
    print(total,len(events),report["first_equipment_contact_before_shared_hitbox_overlap"])


if __name__=="__main__":
    main()
