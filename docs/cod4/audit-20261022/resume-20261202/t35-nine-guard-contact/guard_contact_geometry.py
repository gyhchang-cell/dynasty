"""Read retained GUARD inputs and evaluate arm joints and held-item cuboids."""
import csv
from collections import defaultdict
import importlib.util
import json
import math
from pathlib import Path
from zipfile import ZipFile

import numpy as np

HERE = Path(__file__).resolve().parent
PREV = HERE.parent / "t35-t36-visual-clearance"
spec = importlib.util.spec_from_file_location("t35_previous", PREV / "check_t35_weapon_clearance.py")
prior = importlib.util.module_from_spec(spec)
spec.loader.exec_module(prior)
ROOT = prior.ROOT
axes, box, pin = prior.axes, prior.vertex_box, prior.pin


def load():
    prior_report = json.loads((PREV / "t35-guard-weapon-clearance.json").read_bytes())
    with ZipFile(ROOT/prior_report["resources"]["path"]) as assets, ZipFile(ROOT/prior_report["item_source"]["path"]) as source:
        meshes, assets_hashes, sources_hashes = prior.read_models(assets, source)
    assert assets_hashes == prior_report["resource_entries"]
    assert sources_hashes == prior_report["source_entries"]
    assert pin(prior.STANCES) == prior_report["standing_guards"]
    grouped = defaultdict(dict)
    with prior.STANCES.open() as records:
        for row in csv.DictReader(records):
            if row["spacing"] == "0.34999999":
                group = row["track"], int(row["direction"]), int(row["frame"])
                grouped[group][int(row["slot"])] = row
    assert len(grouped) == 156 and all(set(g) == set(range(9)) for g in grouped.values())
    return grouped, meshes


def rotation_from_y(vector):
    target = vector / np.linalg.norm(vector)
    cross = np.cross([0., 1., 0.], target)
    a,b,c = cross
    skew = np.array([[0., -c, b], [c, 0., -a], [-b, a, 0.]])
    assert target[1] > -.99999
    return np.eye(3) + skew + (skew @ skew)/(1+target[1])


def arm_chain(role, frame, amount, yaw, side, root, freeze_wrist=False, *,
              limb=None, age=None, attack=0, hurt=0):
    """GUARD source chain, including the crossbow's real two-bone constraint."""
    phase = (23 + frame/6 if limb is None else limb)*.64
    age = 44.5 + frame/2 if age is None else age
    stride = amount*.8
    sign = 1 if side else -1
    world = axes(1, math.radians(180-yaw)) @ np.diag([-1., -1., 1.])
    pos, orient = root+world @ [0, -1.501, 0], world
    joints = {}

    def step(name, pivot, rotation=None):
        nonlocal pos, orient
        pos = pos + orient @ np.asarray(pivot)/16
        if rotation is not None:
            orient = orient @ rotation
        joints[name] = (pos, orient)

    wind = attack/.3 if attack < .3 else max(0,1-(attack-.3)/.7)
    strike = math.sin(math.pi*min(1,max(0,(attack-.25)/.5)))
    flinch = math.sin(hurt*.32) if hurt > 0 else 0
    step("pelvis", (0, 24-12.6+abs(math.sin(phase))*stride*.45, 0))
    step("waist", (0,-1,0), axes(1, math.sin(phase)*stride*.10-wind*.24+strike*.45))
    step("abdomen", (0,-2.4,0), axes(0, .055-flinch*.18))
    step("chest", (0,-4.6,0), axes(2,flinch*.11) @ axes(1,-wind*.35+strike*.65) @
         axes(0, math.sin(age*.065)*.018))

    shoulder = np.array([sign*5.25,.65,0.])
    if role == "CROSSBOW":
        fixed = axes(0,-1.44)
        wrist = np.array([0,3.8,-5.8 if side else -3]) - fixed @ [0,1.1,-.12] - shoulder
        length = np.linalg.norm(wrist)
        assert .5 < length < 8.49
        axis = wrist/length
        pole = np.array([sign,.65,.4])
        pole -= axis*(pole @ axis)
        pole /= np.linalg.norm(pole)
        along = (4.5**2 + length**2 - 4.05**2)/(2*length)
        elbow = axis*along + pole*math.sqrt(4.5**2-along**2)
        upper = rotation_from_y(elbow)
        lower = rotation_from_y(upper.T @ (wrist-elbow))
        step("shoulder", shoulder)
        step("upper_arm", (0,0,0), upper)
        step("elbow", (0,4.5,0), lower)
        wrist_rotation = (upper @ lower).T @ fixed
    else:
        swing = math.sin(phase + (0 if side else math.pi))
        step("shoulder", shoulder, axes(2,-sign*.12) @ axes(0,0 if side else -wind*.25))
        upper_motion = strike*.4 if side else .42+wind*1.7-strike*.8
        elbow_motion = 0 if side else .65+wind*.65-strike*.5
        step("upper_arm", (0,0,0), axes(0,-swing*stride*.5-upper_motion))
        step("elbow", (0,4.5,0), axes(0,-.25-max(0,swing)*stride*.35-elbow_motion))
        wrist_age = 44.5 if freeze_wrist else age
        wrist_rotation = axes(2,sign*.05+math.sin(wrist_age*.08)*.012) @ axes(0,0 if side else -.12+strike*.5)
    step("forearm", (0,.15,0))
    step("wrist", (0,3.9,0), wrist_rotation)
    step("hand", (0,.3,0))
    step("grip", (0,.8,-.12))
    return joints


def detailed_sat(first, second):
    """Give the SAT margin for each source cuboid pair in an equipped object."""
    a, b = first.reshape((-1,8,3)), second.reshape((-1,8,3))
    basis = []
    for cube in (a[0],b[0]):
        edge = cube[[4,2,1]]-cube[0]
        basis.append(edge / np.linalg.norm(edge,axis=1)[:,None])
    cross = np.cross(basis[0][:,None],basis[1][None,:]).reshape(9,3)
    vectors = np.concatenate((*basis,cross))
    lengths = np.linalg.norm(vectors,axis=1)
    axes_to_test = vectors[lengths>1.e-9]/lengths[lengths>1.e-9,None]
    x,y = a@axes_to_test.T,b@axes_to_test.T
    high_x, low_x = x.max(axis=1),x.min(axis=1)
    high_y, low_y = y.max(axis=1),y.min(axis=1)
    return np.maximum(low_y[None,:,:]-high_x[:,None,:], low_x[:,None,:]-high_y[None,:,:]).max(axis=2)


def world_arms(row, meshes, *, frame=None, yaw=None, amount=None, root=None, freeze_wrist=False):
    model_frame = float(row["frame"]) if frame is None else frame
    pose_yaw = float(row["body_yaw"]) if yaw is None else yaw
    stride = float(row["amount"]) if amount is None else amount
    center = prior.slot_offset(int(row["slot"]), float(row["direction"]), float(row["spacing"])) if root is None else root
    chains = [arm_chain(row["role"],model_frame,stride,pose_yaw,side,center,freeze_wrist) for side in (0,1)]
    objects = {}
    for name,side in prior.EQUIPPED[row["role"]]:
        grip,basis = chains[side]["grip"]
        objects[name] = meshes[name]@basis.T+grip
    return chains,objects


def margin(first,second):
    distances = detailed_sat(first, second)
    i,j = np.unravel_index(distances.argmin(), distances.shape)
    return float(distances[i,j]), int(i), int(j), int((distances < -1.e-6).sum())


def part_label(name,index):
    return ("plate","handle")[index] if name == "shield" else f"alpha_cuboid_{index}"


def bounds(cube):
    return cube.min(axis=0),cube.max(axis=0)
