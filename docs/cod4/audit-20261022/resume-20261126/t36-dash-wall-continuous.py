"""Read packaged body frames and replay isolated dash/flat-wall arithmetic."""
import csv
import hashlib
import importlib.util
import json
import math
from pathlib import Path
import sys
from zipfile import ZipFile

import numpy as np

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT / "tools/art/boss-forms"))
from ground import matrices, r

PACK = ROOT / "build/dynasty-gradle-offline-check-20261122/output/libs/dynasty-1.4.0.jar"
PACK_SHA = "6af93944a9059913213977218430a875a80b5087e62dcd0645d3774bafa4e3fa"
ASSETS = ROOT / "src/main/resources"
OUT = Path(__file__).resolve().parent


def assets(jar, entity):
    names = [f"assets/dynasty/{kind}/blueprint/elite/{entity}.{suffix}.json"
             for kind, suffix in (("geo", "geo"), ("animations", "animation"))]
    files = [ASSETS / name for name in names]
    raw = [jar.read(name) for name in names]
    assert [path.read_bytes() for path in files] == raw
    print(entity, dict(zip(names, map(lambda item: hashlib.sha256(item).hexdigest(), raw))))
    geometry, motions = map(json.loads, raw)
    return files, geometry["minecraft:geometry"][0]["bones"], motions["animations"]


def yasha(jar):
    entity = "fubo_xunhai_yecha"
    files, bones, clips = assets(jar, entity)
    clip = f"animation.{entity}.combo"
    geometry_bones = {bone["name"]: bone for bone in bones}
    combat_steps = (range(10, 20), range(22, 32), range(34, 44))
    views = []
    for age in range(28, 55):
        world = matrices(bones, clips[clip]["bones"], age / 20)
        mesh = r.geometry(entity, clip, age, geo_path=files[0], animation_path=files[1])
        visible = {bone["name"] for bone in bones}
        for bone in bones:
            if bone["name"] in {"reef_shell", "planted_trident"} or (
                    bone.get("parent") in geometry_bones and bone["parent"] not in visible):
                visible.remove(bone["name"])
        visible_mesh = [quad for quad in mesh if quad[2] in visible]
        points = np.concatenate([quad[0] for quad in visible_mesh])
        if age in (33, 34, 37, 39, 43, 54):
            views.append((age, visible_mesh))
        root, fork, tail = [world[k] for k in ("root", "fork_foresegment", "telson_tip")]
        no_obstacle_travel = .2 * sum(s <= age for phase in combat_steps for s in phase)
        requested_y = 0.0
        is_dash_step = any(age in phase for phase in combat_steps)
        yield {
            "case": "yasha_combo", "age": age,
            "body_ground_y": root[1, 3] / 16,
            "visible_mesh_min_y": points[:, 1].min() / 16,
            "forward_flat_fixture": no_obstacle_travel,
            "fork_y": fork[1, 3] / 16, "tail_y": tail[1, 3] / 16,
            "horizontal_move_requests_y": requested_y if is_dash_step else "",
            "floor_flag_after_flat_move": False if is_dash_step else "",
            "age34_impulse_requested": False if age == 34 else "",
            "callback": "impact_attempt" if age in (19, 31, 43) else "",
        }
    if "--preview" in sys.argv:
        yaw = math.radians(72)
        elevation = math.radians(8)
        toward = np.array([math.sin(yaw) * math.cos(elevation), math.sin(elevation),
                           -math.cos(yaw) * math.cos(elevation)])
        right = np.array([math.cos(yaw), 0, math.sin(yaw)])
        up = np.cross(toward, right)
        basis = np.vstack((right, up if up[1] > 0 else -up, toward))
        projected = np.concatenate([q[0] for _, mesh in views for q in mesh]) @ basis.T
        bounds = (projected.min(0), projected.max(0))
        spec = importlib.util.spec_from_file_location(
            "plain_preview", ROOT / "tools/art/secondary-cuboid/review_models.py")
        renderer = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(renderer)
        renderer.TEX = ASSETS / f"assets/dynasty/textures/entity/blueprint/elite/{entity}.png"
        renderer.TEX_SIZE = r.TEX_SIZE
        renderer.OUT = OUT
        images = [renderer.raster(mesh, yaw=72, elevation=8, size=(410, 300), frame_bounds=bounds)
                  for _, mesh in views]
        labels = ["33: recoil", "34: third dash starts", "37: old jump-check sample",
                  "39: fork extends", "43: third damage check", "54: recovery"]
        renderer.sheet(images, labels, "t36-yasha-third-dash-offline.png",
                       "Tide Yasha: third dash, model-space poses")


def suanni(jar):
    entity = "zhenmu_suanni_tonghou"
    _, bones, clips = assets(jar, entity)
    _, jet_bones, jets = assets(jar, "suanni_fixed_flame_jet")
    origin = np.array([7.5, 2.0, 3.5])
    pivot = np.array([0, 27, -12])
    outlet_offset = np.array([0, 23, -32]) - pivot
    model = np.array([[x, y, z] for cube in jet_bones[0]["cubes"]
                      for x in [cube["origin"][0], cube["origin"][0] + cube["size"][0]]
                      for y in [cube["origin"][1], cube["origin"][1] + cube["size"][1]]
                      for z in [cube["origin"][2], cube["origin"][2] + cube["size"][2]]])
    assert model[:, 2].min() == -128
    jet = jets["animation.suanni_fixed_flame_jet.idle"]
    for age in range(21, 87):
        theta = math.radians(min(45, max(-45, -45 + (age - 24) * 90 / 59)))
        direction = np.array([-math.sin(theta), 0, math.cos(theta)])
        world = matrices(bones, clips[f"animation.{entity}.fire"]["bones"], age / 20)
        outlet = origin + (world["lion_head"] @ np.append(outlet_offset, 1))[:3] * [-1, 1, -1] / 16
        server_start = origin + np.array([0, 1.4375, .75]) + direction * 1.25
        dist = (7 - server_start[2]) / direction[2]
        hit = server_start + dist * direction
        assert 0 <= hit[0] < 16 and 2 <= hit[1] < 7 and 0 < dist < 8
        length = dist - .05
        active = 24 <= age < 84
        root_scale = r.sample(jet["bones"]["root"]["scale"], ((age - 24) % 10) / 20)
        # Renderer overwrites Z scale; inline-cuboid depth reaches exactly eight model blocks.
        vertices = model / 16 * [root_scale[0], root_scale[1], length / 8]
        z_max = (server_start[2] - vertices[:, 2] * direction[2]
                 + vertices[:, 0] * math.sin(theta)).max()
        yield {
            "case": "suanni_fire_wall", "age": age,
            "body_outlet_error": np.linalg.norm(outlet - server_start) if active else "",
            "server_centerline_length": length if active else "",
            "centerline_end_to_wall": 7 - (server_start + length * direction)[2] if active else "",
            "box_front_to_wall": 7 - z_max if active else "",
            "callback": "jet_spawn_and_damage_attempt" if age == 24 else (
                "damage_attempt" if age in range(34, 75, 10) else (
                    "jet_expiry" if age == 84 else "")),
        }


def main():
    with PACK.open("rb") as stream:
        assert hashlib.file_digest(stream, "sha256").hexdigest() == PACK_SHA
    with ZipFile(PACK) as jar:
        rows = [*yasha(jar), *suanni(jar)]
    fields = list(dict.fromkeys(field for row in rows for field in row))
    with (OUT / "t36-dash-wall-continuous.csv").open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fields, lineterminator="\n")
        writer.writeheader()
        for row in rows:
            writer.writerow({k: round(v, 7) if isinstance(v, (float, np.floating)) else v
                             for k, v in row.items()})


if __name__ == "__main__":
    main()
