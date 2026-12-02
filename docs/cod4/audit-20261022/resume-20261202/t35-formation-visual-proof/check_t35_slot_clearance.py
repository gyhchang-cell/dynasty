"""Separate official slot spacing from yaw-dependent equipment reach."""
import itertools
import json
import math

import numpy as np

from local_t35 import HERE, ROOT, pin, prior, write_csv
from guard_contact_geometry import axes, load, margin, world_arms
from draw_guard_shield_contact import overlap


def radial(mesh):
    return float(np.linalg.norm(mesh[:,(0,2)],axis=1).max())


def measured_geometry(groups,meshes):
    equipment={}
    witness=None
    for track,values in (("stationary",lambda _f:0.),("carryover",lambda f:.6*.6**(f/2))):
        maximum={}
        rows=groups[track,45,0]
        for frame in np.arange(193)/16:
            for slot in (0,1,2):
                _,items=world_arms(rows[slot],meshes,frame=frame,yaw=0,amount=values(frame),root=np.zeros(3))
                for name,points in items.items():
                    value=radial(points)
                    if value>maximum.get(name,{}).get("horizontal_radius_blocks",-1):
                        maximum[name]={"frame":float(frame),"horizontal_radius_blocks":value}
                        if name=="shield" and track=="stationary":
                            witness=points
        equipment[track]=maximum
    body=0.
    for actors in groups.values():
        for r in actors.values():
            root=prior.slot_offset(int(r["slot"]),float(r["direction"]),float(r["spacing"]))
            corners=np.stack((prior.scalar(r,"body_min"),prior.scalar(r,"body_max")))-root
            bound=float(np.linalg.norm(abs(corners[:,(0,2)]).max(axis=0)))
            body=max(body,bound)
    return equipment,body,witness


def formation_gaps(equip_max,body):
    rows=[]
    for formation in range(5):
        points=[prior.slot_offset(slot,0,formation=formation) for slot in range(9)]
        for i,j in itertools.combinations(range(9),2):
            length=float(np.linalg.norm(points[i]-points[j]))
            rotated=float(np.linalg.norm(prior.slot_offset(i,179,formation=formation)-
                                         prior.slot_offset(j,179,formation=formation)))
            assert abs(length-rotated)<1.e-9
            # The assumed residual is applied independently to each sampled root.
            for bound in (0.,.1109122215849259,.12):
                allowed=max(0,length-2*bound)
                rows.append({"formation":formation,"slot_a":i,"slot_b":j,
                            "nominal_center_gap":round(length,8),"assumed_error_each":bound,
                            "center_gap_lower_bound":round(allowed,8),
                            "any_yaw_all_gear_gap_lower_bound":round(allowed-2*equip_max,8),
                            "any_yaw_weapon_to_body_gap_lower_bound":round(allowed-equip_max-body,8)})
    return rows


def shield_witness(points, frame):
    """Construct one static yaw counterexample inside the assumed line slot tolerance."""
    slots=[prior.slot_offset(i,0,formation=3) for i in (0,1)]
    centers=[slots[0]+[.115,0,0],slots[1]-[.115,0,0]]
    spacing=float(np.linalg.norm(centers[1]-centers[0]))
    plate=points[:8]
    assert radial(plate)>spacing/2
    inner=plate.mean(axis=0)
    assert radial(np.array([inner]))<spacing/2
    furthest=plate[np.linalg.norm(plate[:,(0,2)],axis=1).argmax()]
    lo,hi=0.,1.
    for _ in range(55):
        t=(lo+hi)/2
        point=furthest+(inner-furthest)*t
        if math.hypot(point[0],point[2])>spacing/2:
            lo=t
        else:
            hi=t
    direction=math.atan2(float(point[2]),float(point[0]))
    # Ry maps local (+X,0) into (cos,-sin) on the horizontal plane.
    angles=[direction,direction-math.pi]
    moving=[points@axes(1,a).T+root for a,root in zip(angles,centers,strict=True)]
    sat,i,j,_=margin(*moving)
    vertex,volume=overlap(moving[0][i*8:i*8+8],moving[1][j*8:j*8+8])
    assert sat<-1.e-4 and volume>0
    return {"formation":3,"slots":[0,1],"roles":["SHIELD","SHIELD"],"roots":np.asarray(centers).tolist(),
            "slot_centers":np.asarray(slots).tolist(),"measured_root_gap":spacing,
            "stationary_fixture_frame":frame,"formation_yaw_degrees":0,
            "body_yaws_degrees":[-math.degrees(a) for a in angles],
            "chosen_part_indices":[i,j],"sat_margin_blocks":sat,"overlap_volume_blocks_cubed":volume,
            "intersection_vertices":vertex.tolist(),
            "scope":"Freely positioned stationary body yaw under an assumed .12-block root residual. "
                    "Demonstrates why that tolerance alone cannot prove no crossing. No path or facing reachability claimed."}


def main():
    roster=ROOT/"src/main/java/com/dynasty/army/ArmyRoster.java"
    ai=ROOT/"src/main/java/com/dynasty/entity/ImperialSoldier.java"
    menu=ROOT/"src/main/java/com/dynasty/army/ArmyMenu.java"
    r=roster.read_text()
    for line in ("double x=(index%3-1)*2.5,z=2.5+(index/3)*2.5;",
                 "z+=Math.abs(x)*.45","x*=1.7;z*=1.3","x=(index-4)*2.3;z=3",
                 "radius=5+(index/9)*2.5","if(role==2)s.setItemSlot(EquipmentSlot.OFFHAND,new ItemStack(Items.SHIELD))"):
        assert line in r,line
    assert 'error<.12*.12)getNavigation().stop()' in ai.read_text()
    assert 'putFloat("ArmyYaw",p.getYRot())' in menu.read_text()
    groups,meshes=load()
    equip,body,witness=measured_geometry(groups,meshes)
    maximum=max(row["horizontal_radius_blocks"] for role in equip.values() for row in role.values())
    assert max(row["horizontal_radius_blocks"] for row in equip["stationary"].values())==maximum
    rows=formation_gaps(maximum,body)
    report={"status":"EXACT_SLOT_DISTANCES_AND_CONDITIONAL_POSE_DISK_BOUNDS",
            "source_bindings":[pin(roster),pin(ai),pin(menu)],
            "weapons_horizontal_radius":equip,"whole_body_radius_upper_bound_from_real_saved_aabb":body,
            "pose_scope":"13 original sample frames with sixteen phase subdivisions, two neutral/gait tracks, no active swing. "
                         "Observed radial envelope then covers arbitrary root yaw for those pose states. "
                         "Body bound uses original integer samples. The navigation stop threshold is a separate conditional input.",
            "layout_minimums":[min([r for r in rows if r["formation"]==f and r["assumed_error_each"]==e],
                                   key=lambda r:r["center_gap_lower_bound"])
                               for f in range(5) for e in (0.,.1109122215849259,.12)],
            "conditioned_line_witness":shield_witness(witness,equip["stationary"]["shield"]["frame"]),
            "output":write_csv("nominal-and-settled-slot-gaps.csv",rows)}
    (HERE/"slot-bounds-proof.json").write_text(json.dumps(report,indent=2)+"\n")
    print(maximum,body,report["conditioned_line_witness"]["overlap_volume_blocks_cubed"])


if __name__=="__main__":
    main()
