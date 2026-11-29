"""Sample only the two current T36 rigs using the existing art preview's transforms."""
import hashlib
import json
from pathlib import Path
import re
import sys

import numpy as np


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
TOOLS = ROOT / "tools/art/boss-forms"
sys.path.insert(0, str(TOOLS))
from ground import matrices, r


CASES = {
    "qianji_bailian_yanshi": {
        "entity_class": "Mechanist",
        "skills": ["net", "wheels", "spiders"],
        "anchors": ["chassis", "drive_shaft", "boiler", "tool_0_-1", "tool_0_1",
                    "tool_1_-1", "tool_1_1"],
        "mesh_probes": ["drive_shaft", "boiler", "tool_0_-1", "tool_0_1",
                        "tool_1_-1", "tool_1_1"],
    },
    "baimian_huxiangu": {
        "entity_class": "FoxMatron",
        "skills": ["mirror", "fire", "split"],
        "anchors": ["fox_neck", "fox_head", "front_paw_-1_sole",
                    "tail_0_tip", "tail_1_tip", "tail_2_tip"],
        "mesh_probes": ["fox_head"],
    },
}


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def vec(point):
    return np.round(point, 5).tolist()


FLOOR_WINDOW = 0.25


def sample(actor, geo_path, anim_path, bones, name, clip, tick, geometry=False):
    world = matrices(bones, clip["bones"], tick / 20)
    faces = r.geometry(actor, name, tick, geo_path=geo_path, animation_path=anim_path)
    groups = {}
    for corners, _, bone in faces:
        groups.setdefault(bone, []).append(corners)
    groups = {bone: np.concatenate(quads) for bone, quads in groups.items()}
    soles = {bone: {"base_y": round(float(verts[:, 1].min()), 5),
                    "pivot": vec(world[bone][:3, 3])}
             for bone, verts in groups.items() if bone.endswith("_sole")}
    result = {
        "sole_samples": soles,
        "lowest_mesh_y": round(min(float(v[:, 1].min()) for v in groups.values()), 5),
    }
    support = [groups[bone] for bone, sole in soles.items() if abs(sole["base_y"]) <= FLOOR_WINDOW]
    if support:
        planted = np.concatenate(support)
        result["planted_floor_x_min_max"] = vec([planted[:, 0].min(), planted[:, 0].max()])
    if geometry:
        case = CASES[actor]
        result["bone_pivots"] = {bone: vec(world[bone][:3, 3]) for bone in case["anchors"]}
        result["mesh_bounds"] = {
            bone: {"min": vec(groups[bone].min(0)), "max": vec(groups[bone].max(0))}
            for bone in case["mesh_probes"]
        }
        if actor == "baimian_huxiangu":
            head = groups["fox_head"]
            forward_face = head[np.isclose(head[:, 2], head[:, 2].min(), atol=1e-5)]
            result["head_frontmost_vertex_centroid"] = vec(np.unique(forward_face, axis=0).mean(0))
    return result


def sample_actor(actor, case, assets):
    geo_path = assets / "geo/boss_forms" / f"{actor}.geo.json"
    anim_path = assets / "animations/boss_forms" / f"{actor}.animation.json"
    bones = json.loads(geo_path.read_bytes())["minecraft:geometry"][0]["bones"]
    clips = json.loads(anim_path.read_bytes())["animations"]
    java_path = ROOT / "src/main/java/com/dynasty/blueprint/elite" / f"{case['entity_class']}.java"
    source = java_path.read_text()
    result = {"input_sha256": {str(p.relative_to(ROOT)): digest(p) for p in (geo_path, anim_path, java_path)}}
    for suffix in ("walk", "idle", "hurt", "death", *case["skills"]):
        name = f"animation.{actor}.{suffix}"
        clip = clips[name]
        end = round(clip["animation_length"] * 20)
        assert abs(end - clip["animation_length"] * 20) < 1e-6
        frames = {str(i / 4): sample(actor, geo_path, anim_path, bones, name, clip, i / 4)
                  for i in range(end * 4 + 1)}
        values = list(frames.values())
        part = {
            "length_ticks": end,
            "lowest_mesh_y": min(frame["lowest_mesh_y"] for frame in values),
            "sole_ranges_y": {sole: [min(ys), max(ys)]
                              for sole in values[0]["sole_samples"]
                              if (ys := [frame["sole_samples"][sole]["base_y"] for frame in values])},
        }
        if suffix == "walk":
            part["floor_window_model_units"] = [-FLOOR_WINDOW, FLOOR_WINDOW]
            counts = [sum(abs(s["base_y"]) <= FLOOR_WINDOW for s in f["sole_samples"].values()) for f in values]
            part["floor_contact_count_range"] = [min(counts), max(counts)]
            names = sorted(values[0]["sole_samples"])
            part["sole_order"] = names
            part["walk_sample_columns"] = ["tick", "planted_floor_x_min_max", "sole_base_y", "sole_pivots_xyz"]
            part["walk_samples"] = [
                [float(tick), frame.get("planted_floor_x_min_max"),
                 [frame["sole_samples"][n]["base_y"] for n in names],
                 [frame["sole_samples"][n]["pivot"] for n in names]]
                for tick, frame in frames.items()
            ]
            off_center = [row[0] for row in part["walk_samples"]
                          if row[1] and row[1][0] * row[1][1] > 0]
            part["walk_centerline_outside_planted_x_ticks"] = off_center
            part["walk_sole_pivot_travel_xyz"] = {
                n: vec(np.ptp([frame["sole_samples"][n]["pivot"] for frame in values], axis=0))
                for n in names
            }
        if suffix in case["skills"]:
            definition = re.search(
                rf"\b{suffix.upper()}\s*=\s*new SkillDefinition\((\d+),.*?List\.of\(([^)]+)\)",
                source,
            )
            skill = int(definition[1])
            impacts = [int(tick) for tick in definition[2].split(",")]
            ticks = sorted({0, impacts[0] // 2, end - 1, end,
                            *(tick + delta for tick in impacts for delta in (-1, 0, 1))})
            part["skill_id"] = skill
            part["server_release_ticks"] = impacts
            part["release_and_recovery_samples"] = {
                str(t): sample(actor, geo_path, anim_path, bones, name, clip, t, geometry=True)
                for t in ticks
            }
        result[suffix] = part
    return result


def main():
    assets = ROOT / "src/main/resources/assets/dynasty"
    result = {
        "scope": "Model-space sample with existing Python art transforms, 16 model units per block. No game, actor translation, collisions, or animator state.",
        "coordinate_axes": {"up": "+Y", "front": "-Z", "design_x": "mirrored by art renderer"},
        "sample_interval_ticks": 0.25,
        "transform_sha256": {str(p.relative_to(ROOT)): digest(p)
                             for p in (TOOLS / "ground.py", Path(r.__file__))},
        "actors": {k: sample_actor(k, case, assets) for k, case in CASES.items()},
    }
    json.dump(result, sys.stdout, indent=2, sort_keys=True)
    print()


if __name__ == "__main__":
    main()
