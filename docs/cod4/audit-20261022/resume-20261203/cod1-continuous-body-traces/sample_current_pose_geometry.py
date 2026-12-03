"""Measure floor clearance and body mount travel for the current resource clips."""

import csv
import hashlib
import json
import sys
from pathlib import Path

import numpy as np


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[4]
sys.path.insert(0, str(ROOT / "tools/art/boss-forms"))
from ground import matrices, r


ASSETS = ROOT / "src/main/resources/assets/dynasty"
CASES = (
    ("pilin_zhijinwu", "charge", 62, (16, 31, 32),
     ("front_paw_-1_sole", "front_paw_1_sole", "rear_paw_-1_sole", "rear_paw_1_sole"),
     ("beast_body", "pole_turret", "beast_mask")),
    ("pilin_zhijinwu", "hurt", 9, (),
     ("front_paw_-1_sole", "front_paw_1_sole", "rear_paw_-1_sole", "rear_paw_1_sole"),
     ("beast_body", "pole_turret", "beast_mask")),
    ("xianzhen_duantoujiang", "spin", 77, (26, 36, 46),
     ("drag_runner_0", "drag_runner_1", "drag_runner_2"), ("yoke", "bound_head", "blade_mount")),
    ("xianzhen_duantoujiang", "throw", 50, (20,),
     ("drag_runner_0", "drag_runner_1", "drag_runner_2"), ("yoke", "bound_head", "blade_mount")),
    ("juchui_jinjia_lishi", "wheel", 107, (18, 26, 34, 42, 50, 58),
     ("support_-1", "support_1"), ("furnace", "hammer_yoke_-1", "hammer_yoke_1", "hammer_-1", "hammer_1")),
    ("juchui_jinjia_lishi", "hurt", 9, (),
     ("support_-1", "support_1"), ("furnace", "hammer_yoke_-1", "hammer_yoke_1", "hammer_-1", "hammer_1")),
)


def index(path):
    return {"path": str(path.relative_to(ROOT)), "sha256": hashlib.sha256(path.read_bytes()).hexdigest()}


def pulse_row(id_, clip, age, focus_ticks, bones, channels, supports, mounts, geo, anim):
    key = f"animation.{id_}.{clip}"
    vertices = r.geometry(id_, key, age, geo_path=geo, animation_path=anim)
    world = matrices(bones, channels, age / 20)
    row = {"id": id_, "clip": clip, "local_tick": age, "focus_tick": age in focus_ticks}
    bottom = {name: round(min(float(v[:, 1].min()) / 16 for v, _, n in vertices if n == name), 6)
              for name in supports}
    row["min_model_y_blocks_by_support"] = bottom
    for name in (*mounts, *supports):
        pos = world[name][:3, 3] * [-1, 1, -1] / 16
        row[f"{name}_pivot_mapped_to_facing_plus_z"] = np.round(pos, 6).tolist()
    return row


def extrema(rows, support, lo, hi):
    samples = [(row["min_model_y_blocks_by_support"][support], row["local_tick"])
               for row in rows if lo <= row["local_tick"] <= hi]
    return {"min_y_and_tick": min(samples), "max_y_and_tick": max(samples)}


def main():
    archive = json.loads((HERE / "archived-combat-body-timeline.json").read_text())
    expected = {"src/main/resources/" + key: value["release_sha256"]
                for run in archive["runs"] for key, value in run["current_body"].items()}
    pose_rows, cases = [], []
    for id_, clip, terminal, focus_ticks, supports, mounts in CASES:
        geo = ASSETS / "geo/boss_forms" / f"{id_}.geo.json"
        anim = ASSETS / "animations/boss_forms" / f"{id_}.animation.json"
        assets = [index(geo), index(anim)]
        assert all(p["sha256"] == expected[p["path"]] for p in assets)
        bones = json.loads(geo.read_text())["minecraft:geometry"][0]["bones"]
        bone_index = {b["name"]: b for b in bones}
        motion = json.loads(anim.read_text())["animations"][f"animation.{id_}.{clip}"]
        assert round(motion["animation_length"] * 20) == terminal
        channels = motion["bones"]
        rows = [pulse_row(id_, clip, half_tick / 2, focus_ticks, bones, channels, supports, mounts, geo, anim)
                for half_tick in range(terminal * 2 + 1)]
        by_age = {row["local_tick"]: row for row in rows}
        focus = sorted({0, terminal, *(tick + delta for tick in focus_ticks for delta in (-1, 0, 1))})
        cases.append({"id": id_, "clip": clip, "resource_paths": assets,
                      "support_bone_parents": {name: bone_index[name].get("parent") for name in supports},
                      "mount_bone_parents": {name: bone_index[name].get("parent") for name in mounts},
                      "total_half_tick_poses": len(rows),
                      "support_extrema": {name: extrema(rows, name, 0, terminal) for name in supports},
                      "active_charge_support_extrema": {name: extrema(rows, name, 16, 31.5) for name in supports}
                      if clip == "charge" else None,
                      "focus_neighborhood": [by_age[age] for age in focus]})
        pose_rows.extend(rows)

    table = HERE / "current-model-space-poses.csv"
    with table.open("w", newline="") as stream:
        columns = ("id", "clip", "local_tick", "focus_tick", "min_model_y_blocks_by_support", "bone_pivots")
        writer = csv.DictWriter(stream, fieldnames=columns, lineterminator="\n")
        writer.writeheader()
        for row in pose_rows:
            vals = {key: row[key] for key in columns[:4]}
            vals[columns[4]] = json.dumps(row[columns[4]], sort_keys=True, separators=(",", ":"))
            vals[columns[5]] = json.dumps({k: v for k, v in row.items() if k.endswith("plus_z")},
                                          sort_keys=True, separators=(",", ":"))
            writer.writerow(vals)
    summary = {"scope": "Current static Geo and clip-only model-space geometry. No game renderer blending, physical floor contact or server trajectory reconstruction.",
               "geometry_helper": index(ROOT / "tools/art/secondary-cuboid/review_models.py"),
               "bone_matrix_helper": index(ROOT / "tools/art/boss-forms/ground.py"),
               "extractor": index(Path(__file__)), "table": index(table), "results": cases}
    (HERE / "current-body-mount-and-floor.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n")
    print(f"{len(pose_rows)} half-tick pose samples over {len(cases)} independent clip cases")


if __name__ == "__main__":
    main()
