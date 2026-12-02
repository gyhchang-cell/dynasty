"""Replay the retained two actors' actual slot targets and renderer partial ticks."""
from collections import defaultdict
import csv
import json
import math

import numpy as np

from local_t35 import HERE, pin, prior, source_members, write_csv
from guard_contact_geometry import arm_chain, bounds, load, margin
from check_guard_contact import EPS

TRACE_SOURCE = prior.OLD/"T35PairedTurn.java"
FRACTIONS = (0.,.25,.5,.75,1.)
GEAR = (("SHIELD","shield","SHIELD","shield"),
        ("CROSSBOW","crossbow","SHIELD","iron_sword"),
        ("CROSSBOW","crossbow","CROSSBOW","crossbow"))


def angle_distance(a,b):
    return (b-a+180)%360-180


def anchor(row, previous, alpha, role, linear_yaw=False):
    yaw,root = previous["yaw"],previous["root"]
    delta = row["yaw"]-yaw if linear_yaw else angle_distance(yaw,row["yaw"])
    body = yaw+alpha*delta
    origin = root+(row["root"]-root)*alpha
    walk = row["old_limb_speed"]+alpha*(row["limb_speed"]-row["old_limb_speed"])
    phase = row["limb_position"]-row["limb_speed"]*(1-alpha)
    arms = [arm_chain(role,0,min(walk,1.),body,side,origin,limb=phase,
                      age=120+row["tick"]+alpha,hurt=10 if row["hurt"] else 0) for side in (0,1)]
    return body,origin,arms


def parse():
    with prior.PAIR.open() as file:
        groups = defaultdict(lambda:defaultdict(list))
        for row in csv.DictReader(file):
            key = int(row["formation"]),row["mode"]
            groups[key][int(row["slot"])].append(row)
    assert len(groups)==15 and all(set(v)=={1,7} for v in groups.values())
    cases = {}
    maximum = dict(grip=0.,phase=0.,amount=0.,render_yaw=0.,target=0.)
    for (form,mode),participants in groups.items():
        prepared = {}
        for slot,rows in participants.items():
            initial_yaw = float(rows[0]["body_yaw"])
            previous = {"yaw":initial_yaw,"root":prior.slot_offset(slot,initial_yaw,formation=form)}
            speed,position = 0.,0.
            prepared[slot]={}
            for src in rows:
                row = {"tick":int(src["tick"]),"hurt":src["hurt"]=="true","yaw":float(src["body_yaw"]),
                       "root":np.array([float(src["x"]),0.,float(src["z"])]),"speed_in":float(src["step"])}
                if row["hurt"]:
                    speed = 1.5
                row["old_limb_speed"]=speed
                speed += .4*(min(row["speed_in"]*4,1.)-speed)
                position += speed
                row["limb_speed"],row["limb_position"]=speed,position
                body,_,rig = anchor(row,previous,.5,"BLADE")
                goal = prior.slot_offset(slot,float(src["saved_yaw"]),formation=form)
                errors = {
                    "grip": float(np.linalg.norm(rig[0]["grip"][0]-prior.scalar(src,"right_grip"))),
                    "phase": abs(float(src["walk_phase"])-(position-.5*speed)),
                    "amount": abs(float(src["walk_amount"])-min((row["old_limb_speed"]+speed)*.5,1.)),
                    "render_yaw":abs(angle_distance(float(src["render_yaw"]),body)),
                    "target":math.hypot(goal[0]-float(src["goal_x"]),goal[2]-float(src["goal_z"]))
                }
                for field,value in errors.items():
                    maximum[field]=max(maximum[field],value)
                prepared[slot][row["tick"]]=(row,previous)
                previous=row
        cases[form,mode]=prepared
    assert maximum["grip"]<1.e-5 and maximum["target"]<1.e-6,maximum
    assert maximum["phase"]<2.e-5 and maximum["amount"]<1.e-6 and maximum["render_yaw"]<4.e-5,maximum
    return cases,maximum


def gear_vertices(rig,name,meshes):
    point,basis = rig[int(name=="shield")]["grip"]
    return meshes[name]@basis.T+point


def gap(a,b):
    low=prior.interval_gap(bounds(a),bounds(b))
    if low>0:
        return low,False
    sat,*_ = margin(a,b)
    return sat,sat < -EPS


def main():
    probe=TRACE_SOURCE.read_text()
    for fragment in ("Mth.rotLerp(.5f, previousYaw, bodyYaw)", "previousPosition.lerp(position, .5)",
                     "walk.setSpeed(1.5f)","Math.min((float) step * 4, 1), .4f","120 + tick + .5f"):
        assert fragment in probe
    bound_sources=source_members()
    cases,maximum=parse()
    _,meshes=load()
    solved=[]
    edge=[]
    summary=defaultdict(lambda:{"pair_frames":0,"weapon_contacts":0,"minimum_margin_or_lower_bound":None})
    for (form,mode),actors in cases.items():
        for tick,(a,a0) in actors[1].items():
            b,b0=actors[7][tick]
            for alpha in FRACTIONS:
                render=[]
                for current,old in ((a,a0),(b,b0)):
                    render.append({role:anchor(current,old,alpha,role) for role in ("SHIELD","CROSSBOW")})
                for role_a,name_a,role_b,name_b in GEAR:
                    ya,pa,arms_a=render[0][role_a]
                    yb,pb,arms_b=render[1][role_b]
                    first,second=gear_vertices(arms_a,name_a,meshes),gear_vertices(arms_b,name_b,meshes)
                    value,hit=gap(first,second)
                    result={"formation":form,"mode":mode,"tick":tick,"partial":alpha,
                            "pair":name_a+"/"+name_b,
                            "root_gap":round(float(np.linalg.norm(pa-pb)),8),"yaw_a":round(ya,8),"yaw_b":round(yb,8),
                            "weapon_margin_or_lower_bound":round(value,8),"contact":hit}
                    solved.append(result)
                    key=(form,result["pair"])
                    sub=summary[key]
                    sub["pair_frames"]+=1
                    sub["weapon_contacts"]+=int(hit)
                    if sub["minimum_margin_or_lower_bound"] is None or result["weapon_margin_or_lower_bound"]<sub["minimum_margin_or_lower_bound"]["weapon_margin_or_lower_bound"]:
                        sub["minimum_margin_or_lower_bound"]=result
                if alpha in (.25,.5,.75):
                    for slot,now,old in ((1,a,a0),(7,b,b0)):
                        if abs(now["yaw"]-old["yaw"])<=180:
                            continue
                        short,_,short_rig=anchor(now,old,alpha,"SHIELD")
                        long,_,long_rig=anchor(now,old,alpha,"SHIELD",linear_yaw=True)
                        v,w=(gear_vertices(s,"shield",meshes) for s in (short_rig,long_rig))
                        distance=float(np.linalg.norm(v-w,axis=1).max())
                        edge.append({"formation":form,"mode":mode,"tick":tick,"slot":slot,"partial":alpha,
                                     "body_old":old["yaw"],"body_new":now["yaw"],"short_arc":short,
                                     "arithmetic_yaw_counterexample":long,"large_shield_corner_error":distance})
    assert len(solved)==15*97*5*3 and edge
    plate,handle=meshes["shield"].reshape(2,8,3)
    lengths=lambda v:[round(float(x),7) for x in np.linalg.norm(v[[4,2,1]]-v[0],axis=1)]
    report={"status":"RETAINED_ACTUAL_SLOT_TARGETS_AND_SCRIPTED_POSE_ROOTS_PARTIAL_TICK_REPLAY",
            "sources":[pin(prior.PAIR),pin(TRACE_SOURCE)],"forge_mapping_inputs":bound_sources,
            "body_model_midpoint_rows_revalidated":2910,"max_midpoint_errors":maximum,
            "scope":"Positions and body endpoints are retained from the existing movement script, roles re-applied for the equipment check. "
                    "The client's unmounted render transform is used. No autonomous path, arrival, network packet or native view inferred.",
            "partial_checks":len(solved),"shaft_and_plate_dimensions_blocks_after_item_display":{
                "plate":lengths(plate),"handle":lengths(handle)},
            "interpolation_wrap_cases":len(edge),
            "largest_incorrect_shield_motion":max(edge,key=lambda r:r["large_shield_corner_error"]),
            "formation_pair_summary":[{"formation":k[0],"gear":k[1],**v} for k,v in sorted(summary.items())],
            "outputs":[write_csv("subtick-moving-roots.csv",solved),write_csv("yaw-seam-controls.csv",edge)]}
    (HERE/"interpolation-proof.json").write_text(json.dumps(report,indent=2)+"\n")
    print(maximum,len(solved),len(edge),report["largest_incorrect_shield_motion"])


if __name__=="__main__":
    main()
