"""Render exact selected shield and arm cuboids with a convex overlap witness."""
import csv
import itertools
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from check_guard_contact import arm_surfaces
from guard_contact_geometry import HERE, load, pin, prior, world_arms

INK = "#1a292e"
PAPER = "#f2f3ed"
SLATE = "#40555c"
BLUE = "#547d99"
COPPER = "#af7651"
WITNESS = "#ba492b"


def planes(cube):
    edge = cube[[4,2,1]]-cube[0]
    direction = edge/np.linalg.norm(edge,axis=1)[:,None]
    vectors = np.concatenate((direction,-direction))
    extreme = (cube @ vectors.T).max(axis=0)
    return zip(vectors,extreme,strict=True)


def overlap(a,b):
    """Get the closed intersection of the two cuboids and its volume."""
    halfs = [*planes(a),*planes(b)]
    axis,offset = np.asarray([n for n,_ in halfs]),np.asarray([d for _,d in halfs])
    vertices = []
    for triplet in itertools.combinations(range(len(halfs)),3):
        matrix = axis[list(triplet)]
        if abs(np.linalg.det(matrix)) < 1.e-9:
            continue
        point = np.linalg.solve(matrix,offset[list(triplet)])
        if np.all(axis@point <= offset+1.e-8):
            vertices.append(point)
    if not vertices:
        return np.empty((0,3)),0
    vertices = np.unique(np.round(vertices,9),axis=0)
    center = vertices.mean(axis=0)
    volume = 0.0
    seen = set()
    for n,d in halfs:
        inside = tuple(np.flatnonzero(abs(vertices@n-d) <= 2.e-8))
        if len(inside)<3 or inside in seen:
            continue
        seen.add(inside)
        face = vertices[list(inside)]
        radial = face-face.mean(axis=0)
        u = radial[0]/np.linalg.norm(radial[0])
        v = np.cross(n,u)
        fan = face[np.argsort(np.arctan2(radial@v,radial@u))]-center
        for i in range(1,len(fan)-1):
            volume += abs(float(fan[0]@np.cross(fan[i],fan[i+1])))/6
    return vertices,volume


def hull(points):
    nodes = sorted({tuple(p) for p in points})
    if len(nodes)<3:
        return nodes
    def one_side(items):
        boundary = []
        for p in items:
            while len(boundary)>1:
                a,b = boundary[-2:]
                area = (b[0]-a[0])*(p[1]-a[1])-(b[1]-a[1])*(p[0]-a[0])
                if area>0:
                    break
                boundary.pop()
            boundary.append(p)
        return boundary
    return one_side(nodes)[:-1]+one_side(reversed(nodes))[:-1]


def font(size,bold=False):
    name = "Arial Bold.ttf" if bold else "Arial.ttf"
    path = Path("/System/Library/Fonts/Supplemental")/name
    return ImageFont.truetype(path,size) if path.is_file() else ImageFont.load_default()


def focus_panel(draw,rows,meshes,frame,x,y,scale):
    direction,spacing=45,.35
    roots = [prior.slot_offset(slot,direction,spacing) for slot in (2,5)]
    midpoint = np.mean(roots,axis=0)
    basis = np.array([[.707106781,0,-.707106781],[.408248290,-.816496581,.408248290]])

    def screen(vertices):
        return (vertices-(midpoint+[0,.83,0]))@basis.T*scale+[x+192,y+115]

    objects,drawables = [],[]
    amount = .6*.6**(frame/2)
    for slot,root,colour in ((2,roots[0],BLUE),(5,roots[1],COPPER)):
        yaw = direction+(1 if slot==2 else -1)*frame*7.5
        arms,items = world_arms(rows[slot],meshes,frame=frame,yaw=yaw,amount=amount,root=root)
        parts = arm_surfaces(arms)
        objects.append(items["shield"].reshape(2,8,3))
        selected = ("left_upper_arm","left_forearm","left_hand","right_pauldron0")
        drawables.extend((parts[n],colour,"limb") for n in selected)
        drawables.extend((a,colour,label) for a,label in zip(objects[-1],("plate","handle"),strict=True))
    for points,colour,label in drawables:
        polygon = hull(screen(points))
        if label == "limb":
            draw.polygon(polygon,fill="#dde2de",outline=colour,width=2)
    for points,colour,label in drawables:
        if label != "limb":
            draw.polygon(hull(screen(points)),outline=colour,width=3 if label=="plate" else 2)
    vols = {}
    for i,j in itertools.product(range(2),repeat=2):
        cross,vol = overlap(objects[0][i],objects[1][j])
        part = ("plate","handle")
        vols[part[i]+"/"+part[j]] = vol
        if vol > 1.e-9:
            draw.polygon(hull(screen(cross)),fill="#df876c",outline=WITNESS,width=2)
    draw.text((x+16,y+12),f"Fixture frame {frame:g}",font=font(21,True),fill=INK)
    draw.text((x+16,y+216),f"Plate / plate overlap  {vols['plate/plate']:.4f} block^3",
              font=font(15),fill=SLATE)
    return {"frame":frame,"shield_part_overlap_volumes_block_cubed":vols}


def curves(draw):
    x0,y0,w,h = 70,490,1065,174
    def screen(x,y):
        return x0+x/12*w,y0+h-(y+.74)/1.02*h
    rows = [r for r in csv.DictReader((HERE/"subframe-windows.csv").open())
            if r["case"]=="2-5:shield:shield" and r["spacing"]=="0.35"
            and r["track"]=="carryover" and r["control"] in ("fixture","no_body_turn","parallel_body_turn")]
    draw.text((32,427),"How relative body turns change shield contact",fill=INK,font=font(25,True))
    for val in (-.6,-.4,-.2,0,.2):
        a,b=screen(0,val),screen(12,val)
        draw.line([a,b],fill="#a5aaa2" if val==0 else "#d0d6ce",width=2)
        draw.text((26,int(a[1])-9),f"{val:g}",fill=SLATE,font=font(15))
    for fr in (0,2,4,6,8,10,12):
        x,_ = screen(fr,0)
        draw.text((int(x)-5,672),str(fr),fill=SLATE,font=font(15))
    legend = (("fixture",WITNESS,"Opposite turns"),("parallel_body_turn",BLUE,"Parallel turns"),
              ("no_body_turn",SLATE,"Body yaw held"))
    for index,(key,colour,label) in enumerate(legend):
        pts=[screen(float(r["frame"]),float(r["margin"])) for r in rows if r["control"]==key]
        draw.line(pts,fill=colour,width=3)
        draw.text((64+index*215,711),label,fill=colour,font=font(17,True))
    draw.text((784,711),"Below zero indicates cuboid penetration.",fill=SLATE,font=font(16))


def main():
    simple=prior.vertex_box((0,0,0),(1,1,1))
    assert abs(overlap(simple,simple+[.5,0,0])[1]-.5)<1.e-9
    assert overlap(simple,simple+[2,0,0])[1]==0
    frames,meshes = load()
    rows=frames["carryover",45,0]
    canvas=Image.new("RGB",(1176,760),PAPER)
    draw=ImageDraw.Draw(canvas)
    draw.text((32,23),"Guard shield contact at 0.35-block root spacing",fill=INK,font=font(33,True))
    draw.text((33,72),"Software fixture   |   Slot 2 (blue) and slot 5 (brown)   |   Red shows intersection",
              fill=SLATE,font=font(17))
    evidence=[]
    for i,frame in enumerate((0.,3.5,11.)):
        x,y=16+388*i,118
        draw.rounded_rectangle((x,y,x+374,y+246),radius=10,fill="#fcfcf9",outline="#d4dcd3")
        evidence.append(focus_panel(draw,rows,meshes,frame,x,y,110))
    draw.text((34,379),"Model cuboids replotted from the held-item display chain and arm joints.",fill=SLATE,font=font(16))
    curves(draw)
    image=HERE/"shield-contact-frames.png"
    canvas.save(image)
    report={"scope":"Exact convex volumes for selected 45° carryover poses, rendered orthographically.",
            "frames":evidence,"preview":pin(image)}
    (HERE/"shield-contact-frames.json").write_text(json.dumps(report,indent=2)+"\n")
    print(evidence)


if __name__ == "__main__":
    main()
