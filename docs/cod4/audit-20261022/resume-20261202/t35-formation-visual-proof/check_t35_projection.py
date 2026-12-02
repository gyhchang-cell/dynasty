"""Classify 3-D cuboid contacts and apparent overlap from four camera directions."""
from collections import Counter
import itertools
import json
import math

import numpy as np
from PIL import Image, ImageDraw

from local_t35 import HERE, OLD_CONTACT, json_file, pin, prior, write_csv
from guard_contact_geometry import axes, bounds, load, margin, world_arms
from check_guard_contact import EPS, FOCUS, arm_surfaces
from draw_guard_shield_contact import font, hull

SIZE=(460,290)
VIEWS=(0,45,90,180)
GRAY="#506266"
PAPER="#f1f2ea"
EDGES=tuple((i,j) for i,j in itertools.combinations(range(8),2) if (i^j) in (1,2,4))


def project(vertices,center,direction,view):
    angle=math.radians(view)
    camera_xz=axes(1,-math.radians(direction))@[math.sin(angle)*5,0,math.cos(angle)*5]
    eye=center+camera_xz+[0,.37,0]
    forward=center-eye
    forward/=np.linalg.norm(forward)
    right=np.cross(forward,[0,1,0])
    right/=np.linalg.norm(right)
    up=np.cross(right,forward)
    ray=vertices-eye
    depth=ray@forward
    focal=SIZE[1]/2/math.tan(math.radians(40/2))
    assert depth.min()>.02
    return np.column_stack((SIZE[0]/2+focal*(ray@right)/depth,
                            SIZE[1]/2-focal*(ray@up)/depth))


def union_mask(vertices,center,direction,view):
    image=Image.new("1",SIZE)
    draw=ImageDraw.Draw(image)
    for points in project(vertices,center,direction,view).reshape(-1,8,2):
        border=hull(points)
        if len(border)>=3:
            draw.polygon(border,fill=1)
    return np.asarray(image,dtype=bool)


def classify(vertices,center,direction,view):
    a,b=vertices
    near=prior.interval_gap(bounds(a),bounds(b))
    separation=near if near>0 else margin(a,b)[0]
    collide=separation<-EPS
    first,second=(union_mask(v,center,direction,view) for v in (a,b))
    both=int((first&second).sum())
    area_small=min(int(first.sum()),int(second.sum()))
    if both and collide:
        category="geometric_and_projected"
    elif both:
        category="projected_only"
    elif collide:
        category="geometry_subpixel_or_offscreen"
    else:
        category="clear"
    return {"view":view,"weapon_gap_or_sat_margin":round(separation,8),"meshes_intersect":collide,
            "overlapping_pixels":both,"projection_fraction_of_smaller_mask":round(both/max(1,area_small),8),
            "result":category},(first,second)


def pairs(groups,meshes):
    direction=45
    for i,j,a,b in FOCUS:
        for track in ("stationary","carryover"):
            for scene,spacing in (("packed",.35),("partial_compression",.775),("nominal_square",2.5)):
                centers=[prior.slot_offset(slot,direction,spacing) for slot in (i,j)]
                center=(centers[0]+centers[1])/2+[0,.96,0]
                for frame in range(13):
                    saved=groups[track,direction,frame]
                    poses=[world_arms(saved[s],meshes,root=p) for s,p in zip((i,j),centers,strict=True)]
                    pieces=[poses[0][1][a],poses[1][1][b]]
                    yield {
                        "scene":scene,"track":track,"slots":f"{i}-{j}","gear":a+"/"+b,"frame":frame,
                        "root_gap":float(np.linalg.norm(centers[1]-centers[0])),
                    },pieces,center,direction,poses


def panel(result,masks,arms):
    screen=np.zeros((SIZE[1],SIZE[0],3),dtype=np.uint8)
    screen[:]=(250,250,246)
    screen[arms[0]]=(227,233,233)
    screen[arms[1]]=(240,228,216)
    a,b=masks
    screen[a]=(77,127,154)
    screen[b]=(174,117,80)
    screen[a&b]=(163,51,36) if result["meshes_intersect"] else (103,79,126)
    return Image.fromarray(screen)


def point_to_edges(points,segments):
    s,t=segments[:,0],segments[:,1]
    velocity=t-s
    factor=((points[:,None,:]-s[None,:,:])*velocity).sum(axis=2)/(velocity**2).sum(axis=1)
    foot=s[None,:,:]+factor.clip(0,1)[:,:,None]*velocity
    return float(np.linalg.norm(points[:,None,:]-foot,axis=2).min())


def point_to_box(points,cube):
    edge=cube[[4,2,1]]-cube[0]
    width=np.linalg.norm(edge,axis=1)
    basis=edge/width[:,None]
    offset=(points-cube[0])@basis.T
    return float(np.linalg.norm(offset-offset.clip(np.zeros(3),width),axis=1).min())


def closest_disjoint_boxes(a,b):
    """Cover vertex-face and interior edge-edge candidates of disjoint boxes."""
    ap,bp=a[list(EDGES)],b[list(EDGES)]
    best=min(point_to_box(a,b),point_to_box(b,a),point_to_edges(a,bp),point_to_edges(b,ap))
    for (p0,p1),(q0,q1) in itertools.product(ap,bp):
        d,e=p1-p0,q1-q0
        matrix=np.column_stack((d,-e))
        gram=matrix.T@matrix
        if np.linalg.det(gram)<1.e-14:
            continue
        u,v=np.linalg.solve(gram,matrix.T@(q0-p0))
        if 0<=u<=1 and 0<=v<=1:
            best=min(best,float(np.linalg.norm(p0+u*d-q0-v*e)))
    return best


def direct_shield_gap(groups,meshes,row):
    assert row["scene"]=="nominal_square" and row["gear"]=="shield/shield" and row["slots"]=="2-5"
    scene=groups[row["track"],45,row["frame"]]
    actors=[]
    for slot in (2,5):
        _,parts=world_arms(scene[slot],meshes,root=prior.slot_offset(slot,45,2.5))
        actors.append(parts["shield"])
    assert margin(*actors)[0]>0
    options=[(closest_disjoint_boxes(a,b),i,j)
             for (i,a),(j,b) in itertools.product(*(enumerate(x.reshape(2,8,3)) for x in actors))]
    distance,i,j=min(options)
    return {**row,"true_3d_euclidean_separation_blocks":distance,
            "nearest_parts":[("plate","handle")[k] for k in (i,j)]}


def main():
    groups,meshes=load()
    test=prior.vertex_box((0,0,0),(1,1,1))
    assert abs(closest_disjoint_boxes(test,test+[1.3,1.4,0])-.5)<1.e-9
    rows=[]
    plates={}
    for metadata,vertices,center,direction,poses in pairs(groups,meshes):
        expected=None
        for view in VIEWS:
            r,masks=classify(vertices,center,direction,view)
            if expected is None:
                expected=r["meshes_intersect"]
            assert expected==r["meshes_intersect"]
            record={**metadata,**r}
            rows.append(record)
            if metadata["slots"]!="2-5" or metadata["track"]!="carryover" or metadata["frame"]!=4 or view not in (0,90):
                continue
            marks=[]
            for branches,_ in poses:
                parts=arm_surfaces(branches)
                selected=("left_upper_arm","left_forearm","left_hand","right_pauldron0")
                marks.append(union_mask(np.concatenate([parts[n] for n in selected]),center,direction,view))
            plates[metadata["scene"],view]=(record,masks,marks)
    assert len(rows)==936 and len(plates)==6
    size=(2*SIZE[0]+62,3*(SIZE[1]+54)+115)
    image=Image.new("RGB",size,PAPER)
    draw=ImageDraw.Draw(image)
    draw.text((24,17),"Shield geometry vs. camera projection",font=font(30,True),fill="#18282e")
    draw.text((24,57),"Slots 2 and 5 at the same pose  |  Overlap: purple = projection only, red = also 3-D contact",
              fill=GRAY,font=font(17))
    for n,(name,display) in enumerate((("nominal_square","2.50-block square"),
                                      ("partial_compression","0.775-block control"),("packed","0.35-block control"))):
        for j,view in enumerate((0,90)):
            r,masks,arms=plates[name,view]
            x,y=(24+j*(SIZE[0]+14),85+n*(SIZE[1]+54))
            thumb=panel(r,masks,arms)
            image.paste(thumb,(x,y))
            draw.text((x+5,y+SIZE[1]+4),f"{display} / {'Front' if view==0 else 'Side'}",
                      fill="#18282e",font=font(17,True))
            detail=f"{'3-D contact' if r['meshes_intersect'] else '3-D clear'} / {r['overlapping_pixels']:,} overlap pixels"
            draw.text((x+5,y+SIZE[1]+28),detail,fill=GRAY,font=font(15))
    draw.text((24,image.height-24),"Software projection. Opaque silhouettes are evaluated independently of the world render.",
              font=font(15),fill=GRAY)
    png=HERE/"shield-view-comparison.png"
    image.save(png)
    by_case=[]
    for scene in ("packed","partial_compression","nominal_square"):
        base=[r for r in rows if r["scene"]==scene]
        count=Counter(r["result"] for r in base)
        by_case.append({"scene":scene,"samples":len(base),"class_counts":dict(sorted(count.items())),
                        "largest_projection_only":max([r for r in base if r["result"]=="projected_only"],
                                                      key=lambda r:r["projection_fraction_of_smaller_mask"],default=None)})
    assert any(r["scene"]=="nominal_square" and r["result"]=="projected_only" for r in rows)
    witness=max([r for r in rows if r["scene"]=="nominal_square" and r["result"]=="projected_only"
                 and r["slots"]=="2-5"],key=lambda r:r["projection_fraction_of_smaller_mask"])
    native=json_file(OLD_CONTACT/"native-guard-comparators.json")
    report={"status":"PERSPECTIVE_SOFTWARE_COMPARISON_WITH_EXACT_MESH_CLASSIFICATION",
            "camera":{"distance_blocks":5,"vertical_fov_degrees":40,"pixel_width_height":list(SIZE),
                      "views_degrees":list(VIEWS),"ground_height_relation":"fixed relative to both roots"},
            "scope":"Projection masks show potential pixel occlusion in a model-only camera. "
                    "They omit terrain, lighting, alpha effects and draw order. Three-dimensional intersections are tested separately.",
            "class_summary":by_case,"nominal_shield_projection_only_example":direct_shield_gap(groups,meshes,witness),
            "prior_historical_frame_comparison":pin(OLD_CONTACT/"native-guard-comparators.json"),
            "new_same_deployment_native_contact_frames":native["same_deployment_same_tick_native_contact_frames"],
            "preview":pin(png),"csv":write_csv("view-mesh-classification.csv",rows)}
    (HERE/"projection-proof.json").write_text(json.dumps(report,indent=2)+"\n")
    print(by_case)


if __name__=="__main__":
    main()
