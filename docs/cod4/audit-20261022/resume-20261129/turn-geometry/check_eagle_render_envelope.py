"""Check issued Golden Eagle and arrow meshes against their actual render bounds."""
import csv
import hashlib
import io
import itertools
import json
from pathlib import Path
import runpy
from zipfile import ZipFile

import numpy as np

HERE = Path(__file__).resolve().parent
BASE = runpy.run_path(str(HERE.parent.parent/"resume-20261126/t36-boss-contact-probe.py"))
ROOT = BASE["ROOT"]
DIR = ROOT/"src/main/resources/assets/dynasty"
ELITE = "blueprint/elite"
GOLD = "liefeng_jindiao_yushi"
ARROW = "eagle_finite_gold_arrow"
RELEASE = ROOT/"dist/dynasty-1.4.0-modrinth.mrpack"


def sha(data):
    return hashlib.sha256(data).hexdigest()


def bind():
    files = [f"{folder}/{ELITE}/{name}.{ext}" for folder, ext in
             (("geo", "geo.json"), ("animations", "animation.json")) for name in (GOLD, ARROW)]
    files += [f"textures/entity/{ELITE}/{GOLD}{suffix}.png" for suffix in ("", "_dead")]
    classes = [f"com/dynasty/blueprint/elite/{name}.class" for name in (
        "GoldenEagle", "GoldenEagle$1", "EagleArrow", "EliteContent", "client/GoldenEagleRenderer",
        "client/GoldenEagleRenderer$1", "client/GoldenEagleRenderer$ArrowRenderer",
        "client/GoldenEagleRenderer$ArrowRenderer$1")]
    assert BASE["file_sha"](BASE["REBUILD"]) == BASE["REBUILD_SHA256"]
    with (ZipFile(RELEASE) as wrapper,
          ZipFile(io.BytesIO(wrapper.read("overrides/mods/dynasty-1.4.0.jar"))) as live,
          ZipFile(BASE["REBUILD"]) as test):
        out = {}
        for name in files:
            key = "assets/dynasty/" + name
            data = live.read(key)
            assert data == test.read(key) == (DIR/name).read_bytes(), key
            out[key] = sha(data)
        for key in classes:
            data = live.read(key)
            assert data == test.read(key), key
            out[key] = sha(data)
    return out


def geometry(name, clip=None, t=0):
    return BASE["r"].geometry(name, clip, t, geo_path=DIR/f"geo/{ELITE}/{name}.geo.json",
                              animation_path=DIR/f"animations/{ELITE}/{name}.animation.json")


def eagle():
    anim = json.loads((DIR/f"animations/{ELITE}/{GOLD}.animation.json").read_bytes())["animations"]
    rows = []
    for key, clip in anim.items():
        mode = key.rsplit(".", 1)[-1]
        total = round(clip["animation_length"] * 40)
        for half in range(total+1):
            t = .5*half
            mesh = [(v * [-1, 1, -1]/16, bone) for v, _, bone in geometry(GOLD, key, t)
                    if bone != "drawn_arrow" or mode == "rain" and t < 30]
            radius, outer = max((float(np.hypot(v[:,0], v[:,2]).max()), bone) for v,bone in mesh)
            low = min(float(v[:,1].min()) for v,_ in mesh)
            high = max(float(v[:,1].max()) for v,_ in mesh)
            rows.append({"clip": mode, "clip_tick_input": t, "furthest_horizontal_radius": round(radius, 8),
                         "outer_bone": outer, "local_lowest_y": round(low, 8), "local_highest_y": round(high, 8),
                         "any_yaw_inside_custom_aabb": radius <= 4 and low >= -1.8 and high <= 5.2,
                         "any_yaw_inside_base_collision_aabb": radius <= 1.1 and low >= 0 and high <= 2.8})
    return rows


def arrow():
    vertices = np.concatenate([v for v, _, _ in geometry(ARROW)])/16
    reach = float(np.linalg.norm(vertices, axis=1).max())
    assert vertices[:,1].max() == 0 and vertices[:,1].min() < 0
    # Radius bound is valid for all unit rotations. Explicit axis and diagonal
    # directions below make the effect of ignoring the renderer rotation visible.
    records = []
    for speed in ([-1,0,0], [1,0,0], [0,-1,0], [0,1,0], [0,0,1], [0,0,-1],
                  *itertools.product((-1,1), repeat=3)):
        along = np.array(speed, dtype=float)
        along /= np.linalg.norm(along)
        perpendicular = np.array([1., 0, 0]) if abs(along[0]) < .99 else np.array([0., 0, 1.])
        right = np.cross(along, perpendicular)
        right /= np.linalg.norm(right)
        # The test basis is an example roll. The radius bound also covers the
        # JOML shortest arc used by the real renderer.
        z = np.cross(right, along)
        p = vertices @ np.column_stack((right, along, z)).T
        lo, hi = p.min(axis=0), p.max(axis=0)
        records.append({"velocity": list(speed), "mesh_min": lo.tolist(), "mesh_max": hi.tolist(),
                        "dimension_box_only_covers_mesh": bool(np.all(lo >= [-.15,0,-.15]) and
                                                              np.all(hi <= [.15,.3,.15])),
                        "culling_box_covers_mesh": bool(np.all(lo >= [-1.15,-1,-1.15]) and
                                                        np.all(hi <= [1.15,1.3,1.15]))})
    return {"vertex_max_radius_from_arrow_entity": reach, "all_rotations_fit_by_radius": reach < 1,
            "orientation_controls": records, "zero_velocity_limit": "Runtime leaves the authored +Y shaft unrotated."}


def main():
    code = ROOT/"src/main/java/com/dynasty/blueprint/elite/client/GoldenEagleRenderer.java"
    body = code.read_text()
    assert all(term in body for term in ["e.getY()-1.8", "e.getY()+5.2", "e.getX()+4",
               "getBoundingBox().inflate(1)", 'getBone("drawn_arrow")', "e.skillStart()>=30"])
    assets = bind()
    rows = eagle()
    arrow_result = arrow()
    max_radius = max(rows, key=lambda r:r["furthest_horizontal_radius"])
    exceptions = [r for r in rows if not r["any_yaw_inside_custom_aabb"]]
    assert all(p["culling_box_covers_mesh"] for p in arrow_result["orientation_controls"])
    assert not any(p["dimension_box_only_covers_mesh"] for p in arrow_result["orientation_controls"])
    path = HERE/"t36-eagle-envelope.csv"
    with path.open("w", newline="") as f:
        w = csv.DictWriter(f, rows[0].keys(), lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    out = {"status": "OFFLINE_RENDER_BOUND_CONTAINMENT_ONLY", "current_class_and_asset_sha256": assets,
           "archive_sha256": BASE["file_sha"](RELEASE), "reviewer_source_sha256": BASE["file_sha"](Path(__file__)),
           "renderer_source_sha256": BASE["file_sha"](code),
           "csv_sha256": BASE["file_sha"](path), "body_rows": len(rows),
           "max_radius_row": max_radius, "minimum_body_y": min(r["local_lowest_y"] for r in rows),
           "maximum_body_y": max(r["local_highest_y"] for r in rows),
           "custom_body_bound_exception_count": len(exceptions),
           "body_base_box_exceptions": sum(not r["any_yaw_inside_base_collision_aabb"] for r in rows),
           "arrow": arrow_result, "new_native_frames": 0}
    (HERE/"t36-eagle-envelope.json").write_text(json.dumps(out, indent=2)+"\n")
    print(out["body_rows"], len(exceptions), max_radius, out["minimum_body_y"], out["maximum_body_y"],
          arrow_result["vertex_max_radius_from_arrow_entity"])


if __name__ == "__main__":
    main()
