"""Solve contact intervals as one root translates along an adjacent slot axis."""
import json

import numpy as np

from check_guard_contact import EPS, FOCUS, rounded, write_csv
from guard_contact_geometry import HERE, ROOT, load, margin, part_label, pin, prior, world_arms

NEAR_LIMIT = .6
FAR_LIMIT = 3.


def separating_axes(a,b):
    def normals(points):
        edges = points[[4,2,1]]-points[0]
        return edges/np.linalg.norm(edges,axis=1)[:,None]
    p,q = normals(a[0]),normals(b[0])
    all_axes = np.concatenate((p,q,np.cross(p[:,None],q[None,:]).reshape(-1,3)))
    lengths = np.linalg.norm(all_axes,axis=1)
    return all_axes[lengths>1.e-10]/lengths[lengths>1.e-10,None]


def cuboid_bands(first,second,translation):
    a,b = first.reshape(-1,8,3),second.reshape(-1,8,3)
    u = separating_axes(a,b)
    x,y = a@u.T,b@u.T
    low = x.min(axis=1)[:,None,:]-y.max(axis=1)[None,:,:]+EPS
    high = x.max(axis=1)[:,None,:]-y.min(axis=1)[None,:,:]-EPS
    rate = u@translation
    nonzero = abs(rate)>1.e-10
    static = ((low[:,:,~nonzero]<=0)&(high[:,:,~nonzero]>=0)).all(axis=2)
    affine_low = low[:,:,nonzero]/rate[nonzero]
    affine_high = high[:,:,nonzero]/rate[nonzero]
    q_min = np.maximum(np.minimum(affine_low,affine_high).max(axis=2),0)
    q_max = np.minimum(np.maximum(affine_low,affine_high).min(axis=2),FAR_LIMIT)
    active = static & (q_max > q_min)
    where = np.argwhere(active)
    return [(float(q_min[i,j]),float(q_max[i,j]),int(i),int(j)) for i,j in where]


def union_intervals(bands):
    merged=[]
    for low,high in sorted((a,b) for a,b,_,_ in bands):
        if merged and low <= merged[-1][1]+1.e-9:
            merged[-1][1] = max(merged[-1][1],high)
        else:
            merged.append([low,high])
    return merged


def main():
    frames,meshes = load()
    entity_source = ROOT/"src/main/java/com/dynasty/entity/DynastyEntities.java"
    assert '.sized(0.6F, 1.95F).clientTrackingRange(8).build("imperial_soldier")' in entity_source.read_text()
    results=[]
    direction=45
    dense_checks=0
    for i,j,first,second in FOCUS:
        relative = prior.slot_offset(j,direction,1.)-prior.slot_offset(i,direction,1.)
        assert abs(np.linalg.norm(relative)-1.)<1.e-10
        across = np.cross([0.,1.,0.],relative)
        for track in ("stationary","carryover"):
            for frame in range(13):
                _,weap_a = world_arms(frames[track,direction,frame][i],meshes,root=np.zeros(3))
                for delay in (0,2,4):
                    second_frame = max(0,frame-delay)
                    _,weap_b = world_arms(frames[track,direction,second_frame][j],meshes,root=np.zeros(3))
                    for side_shift in (-.25,0.,.25):
                        a,b = weap_a[first],weap_b[second]+across*side_shift
                        bands = cuboid_bands(a,b,relative)
                        ranges = union_intervals(bands)
                        for q in (.35,.6,.775,1.25,2.27817559,2.5):
                            expected = margin(a,b+relative*q)[0] < -EPS
                            observed = any(lo<q<hi for lo,hi in ranges)
                            assert expected==observed,(i,j,frame,track,side_shift,q,ranges)
                            dense_checks+=1
                        marker_range = [[max(NEAR_LIMIT,a),b] for a,b in ranges if b>NEAR_LIMIT]
                        last = max(bands,key=lambda r:r[1],default=None)
                        results.append({"pair":f"{i}-{j}:{first}:{second}","track":track,"frame":frame,
                                        "second_actor_frame":second_frame,"second_actor_delayed_fixture_frames":delay,
                                        "lateral_offset":side_shift,
                                        "intervals_longitudinal_blocks":json.dumps([[rounded(a),rounded(b)] for a,b in ranges]),
                                        "intervals_at_or_above_0_6":json.dumps([[rounded(a),rounded(b)] for a,b in marker_range]),
                                        "outer_threshold":rounded(last[1]) if last else None,
                                        "boundary_part_a":part_label(first,last[2]) if last else None,
                                        "boundary_part_b":part_label(second,last[3]) if last else None})
    assert len(results)==702
    summaries=[]
    for i,j,first,second in FOCUS:
        key = f"{i}-{j}:{first}:{second}"
        for lateral in (-.25,0,.25):
            for delay in (0,2,4):
                rows=[r for r in results if r["pair"]==key and r["lateral_offset"]==lateral
                      and r["second_actor_delayed_fixture_frames"]==delay]
                rows_with_contact = [r for r in rows if r["outer_threshold"] is not None]
                summaries.append({"pair":key,"lateral_offset":lateral,
                                  "second_actor_delayed_fixture_frames":delay,
                                  "positive_interval_rows_at_or_above_0_6":sum(r["intervals_at_or_above_0_6"]!="[]" for r in rows),
                                  "largest_contact_reach_case":max(rows_with_contact,key=lambda r:r["outer_threshold"],default=None)})
    out = write_csv("spacing-bands.csv",results)
    report = {"status":"EXACT_TRANSLATION_INTERVALS_FIXED_ORIENTATION_WORKING_FIXTURE",
              "scope":"0..3 blocks along the adjacent slot axis. Model poses may start two/four fixture samples later. "
                      "That perturbation does not measure game packet or tick latency. "
                      "The 0.6 block marker references registered ImperialSoldier collision width only; "
                      "actual movement, yaw and collision resolution are not inferred.",
              "orientation_samples":len(results),"direct_sat_control_samples":dense_checks, "registered_width_source":pin(entity_source),
              "reports":summaries,"artifact":out}
    (HERE/"spacing-bands-summary.json").write_text(json.dumps(report,indent=2)+"\n")
    print(len(results),dense_checks,[(r["pair"],r["largest_contact_reach_case"]["outer_threshold"]
                                      if r["largest_contact_reach_case"] else None) for r in summaries])


if __name__ == "__main__":
    main()
