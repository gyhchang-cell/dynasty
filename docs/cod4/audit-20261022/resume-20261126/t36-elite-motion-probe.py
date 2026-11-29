"""Sample the shipped v34 elite clips at server skill ages without starting Java."""
import hashlib
import json
import math
import re
import sys
from pathlib import Path
from zipfile import ZipFile

import numpy as np

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT / "tools/art/boss-forms"))
from ground import matrices, r

AUDIT = ROOT / "docs/cod4/audit-20261022"
JAVA = ROOT / "src/main/java/com/dynasty/blueprint/elite"
RESOURCES = ROOT / "src/main/resources"
HISTORY = ROOT / "docs/art/creature-mc-v35/runtime-manifest.json"
NATIVE = HISTORY.with_name("native-checks.json")
JAR = ROOT / "build/dynasty-gradle-offline-check-20261122/output/libs/dynasty-1.4.0.jar"

ACTORS = {
    "LampJudge": {
        "name": ("brush_swivel", "broken_brush_tip"),
        "strokes": ("brush_swivel", "broken_brush_tip"),
        "cage": ("left_ledger", "green_lamp"),
    },
    "GoldenEagle": {
        "rain": ("grip_talon", "rib_bow", "drawn_arrow"),
        "fan": ("left_outer_wing", "right_outer_wing", "rib_bow"),
        "dive": ("raptor_body", "grip_talon", "draw_talon"),
    },
    "BronzeSuanni": {
        "fire": ("lion_head", "hinged_lower_jaw"),
        "stomp": ("front_left_paw", "front_left_bronze_ball", "front_right_paw"),
        "roar": ("lion_head", "hinged_lower_jaw"),
    },
    "SpiderWoman": {
        "acid": ("venom_sac", "chest"),
        "drop": ("thorax", "left_leg0_knee", "right_leg0_knee"),
        "eggs": ("abdomen", "venom_sac"),
    },
    "Alchemist": {
        "helix": ("warm_port", "cold_port", "lid"),
        "sea": ("cradle", "lid"),
        "pells": ("lid", "gold0", "gold1", "gold2"),
    },
    "TideYasha": {
        "wave": ("left_tide_vent", "right_tide_vent", "planted_trident"),
        "dive": ("root", "fork_foresegment"),
        "combo": ("fork_foresegment", "trident", "telson_tip"),
    },
    "RageCorpse": {
        "spin": ("left_foreknuckle", "right_foreknuckle", "coffin_shell"),
        "leap": ("left_front_support", "right_front_support", "coffin_shell"),
        "blood": ("left_blood_gate", "right_blood_gate", "stitched_viscera"),
    },
    "InkAssassin": {
        "stealth": ("left_reverse_dagger", "right_reverse_dagger", "left_fold_wing"),
        "field": ("left_reverse_dagger", "right_reverse_dagger", "right_fold_wing"),
        "mist": ("left_fold_wing", "right_fold_wing", "ink_heart"),
    },
    "BronzeGorilla": {
        "smash": ("left_forearm", "right_forearm", "ribcage"),
        "leap": ("left_hindleg", "right_hindleg", "ape_jaw"),
    },
}

BUILD_SHA = "6af93944a9059913213977218430a875a80b5087e62dcd0645d3774bafa4e3fa"


def sha(data):
    return hashlib.sha256(data).hexdigest()


def xyz(vector):
    return np.round(vector, 5).tolist()


def matching_point(model, server):
    assert np.allclose(np.array(model) * [-1, 1, -1], server, atol=1e-5)


def model_point(bones, world, name, authored):
    local = (np.array(authored) - bones[name]["pivot"]) * [-1, 1, 1]
    return (world[name] @ np.append(local, 1))[:3] / 16


def point_comparison(actor, clip, age, bones, world):
    if (actor, clip) == ("BronzeSuanni", "fire") and 24 <= age < 84:
        angle = math.radians(min(45, max(-45, -45 + (age - 24) * 90 / 59)))
        outlet = xyz(model_point(bones, world, "lion_head", (0, 23, -32)))
        muzzle = xyz(np.array([-1.25 * math.sin(angle), 1.4375, .75 + 1.25 * math.cos(angle)]))
        if age in range(24, 75, 10):
            matching_point(outlet, muzzle)
        return {
            "outlet_x_up_z_model": outlet,
            "server_muzzle_x_up_z_for_facing_plus_z": muzzle,
        }
    if (actor, clip) == ("LampJudge", "strokes") and age in range(10, 43, 8):
        angle = math.radians(((age - 10) // 8 - 2) * 10)
        nib = xyz(model_point(bones, world, "broken_brush_tip", (20, 18, -33)))
        spawn = xyz(np.array([1.25 - 2.3125 * math.sin(angle), 1.125, -.25 + 2.3125 * math.cos(angle)]))
        matching_point(nib, spawn)
        return {"visual_nib_x_up_z_model": nib, "server_spawn_x_up_z_for_facing_plus_z": spawn}
    if (actor, clip, age) == ("GoldenEagle", "fan", 12):
        angle = math.radians(10)
        lateral = (9 + 18 * math.cos(angle)) / 16
        height = (23 - 18 * math.sin(angle)) / 16
        comparisons = {}
        for side, sign in (("left", 1), ("right", -1)):
            hinge = xyz(world[f"{side}_outer_wing"][:3, 3] / 16)
            muzzle = xyz(np.array([lateral * sign, height, -3 / 16]))
            matching_point(hinge, muzzle)
            comparisons[f"{side}_hinge_x_up_z_model"] = hinge
            comparisons[f"server_{side}_hinge_x_up_z_for_facing_plus_z"] = muzzle
        return comparisons
    if (actor, clip, age) == ("GoldenEagle", "rain", 30):
        angle_offset = 5 / math.sqrt(2)
        bow = xyz(model_point(bones, world, "rib_bow", (13, 10, -17)))
        muzzle = xyz(np.array([13, 10 + angle_offset, 12 + angle_offset]) / 16)
        matching_point(bow, muzzle)
        return {"bow_point_x_up_z_model": bow, "marker_origin_x_up_z_for_facing_plus_z": muzzle}
    return {}


def sample(jar, actor, probes, historical, native):
    code_file = JAVA / f"{actor}.java"
    code = code_file.read_text()
    actor_id = re.search(r'\bID\s*=\s*"([^"]+)"', code)[1]
    renderer = JAVA / f"client/{actor}Renderer.java"
    assert f"{actor}Renderer::new" in renderer.read_text()
    assert all(f'"{folder}/blueprint/elite/"' in renderer.read_text()
               for folder in ("geo", "textures/entity", "animations"))
    keys = [f"assets/dynasty/{folder}/blueprint/elite/{actor_id}{ext}"
            for folder, ext in (("geo", ".geo.json"), ("animations", ".animation.json"),
                                ("textures/entity", ".png"))]
    data = [jar.read(key) for key in keys]
    assets = dict(zip(keys, map(sha, data)))
    for key, item in zip(keys, data):
        assert (RESOURCES / key).read_bytes() == item, key
    geometry = json.loads(data[0])["minecraft:geometry"][0]["bones"]
    bone_map = {bone["name"]: bone for bone in geometry}
    animations = json.loads(data[1])["animations"]
    routes = dict(re.findall(r'case\s+(\d+)\s*->\s*"([^"]+)"', code))
    motions = {}
    definitions = re.findall(
        r'new SkillDefinition\((\d+),"([^"]+)",(\d+),(\d+),(\d+),[^;]+?List.of\(([^)]*)\)', code)
    for skill, name, windup, active, recovery, events in definitions:
        motion = routes[skill]
        if motion not in probes:
            continue
        w, a, rec = map(int, (windup, active, recovery))
        total = w + a + rec
        impacts = list(map(int, events.split(",")))
        clip_name = f"animation.{actor_id}.{motion}"
        clip = animations[clip_name]
        assert abs(clip["animation_length"] * 20 - total) < 0.001, name
        assert set(clip["bones"]) <= set(bone_map), name
        series = {}
        ages = sorted({0, w // 2, w - 1, w, w + a - 1, w + a, w + a + rec // 2, total - 1}
                      | {tick + offset for tick in impacts for offset in (-4, -1, 0, 1)})
        for age in ages:
            world = matrices(geometry, clip["bones"], age / 20)
            bones = {}
            for probe in probes[motion]:
                transform = world[probe]
                # Pivot plus basis directions, so motion at a static hinge is still visible.
                bones[probe] = {"pivot": xyz(transform[:3, 3] / 16),
                                "up": xyz(transform[:3, 1]), "forward": xyz(-transform[:3, 2])}
            if (actor, motion) == ("BronzeSuanni", "stomp"):
                mesh = r.geometry(actor_id, clip_name, age, geo_path=RESOURCES / keys[0],
                                  animation_path=RESOURCES / keys[1])
                for probe in ("front_left_paw", "front_right_paw", "front_left_bronze_ball"):
                    bones[probe]["lowest_y"] = round(min(
                        float(vertices[:, 1].min() / 16) for vertices, _, bone in mesh if bone == probe), 5)
            points = point_comparison(actor, motion, age, bone_map, world)
            if (actor, motion) == ("BronzeGorilla", "smash") and (
                    age in impacts or age + 4 in impacts):
                mesh = r.geometry(actor_id, clip_name, age, geo_path=RESOURCES / keys[0],
                                  animation_path=RESOURCES / keys[1])
                for side in ("left", "right"):
                    vertices = np.concatenate([v for v, _, bone in mesh if bone == f"{side}_knuckles"])
                    vertices = vertices * [-1, 1, -1] / 16
                    points[f"{side}_knuckle_bounds_for_facing_plus_z"] = [
                        xyz(vertices.min(axis=0)), xyz(vertices.max(axis=0))]
                if age in impacts:
                    points["server_break_probe_x_z_for_facing_plus_z"] = [
                        -.8 if ((age - 24) // 8) % 2 == 0 else .8, 1.2]
            series[age] = {"bones": bones, **points}
        motions[motion] = {"clip": clip_name, "skill_id": int(skill), "server_callback_ages": impacts,
                           "timeline": [w, a, rec], "frames": series}
    assert motions.keys() == probes.keys(), (actor, motions.keys())
    assert all(historical.get(key) == value for key, value in assets.items()), actor
    old_skill = int(re.search(rf"^{actor_id} synchronized existing skill=(\d+)", native["result"], re.M)[1])
    old_motion = next(row for row in motions.values() if row["skill_id"] == old_skill)
    old_frames = set(native["entities"][actor_id]["sampledTicks"])
    old_view = HISTORY.parent / actor_id / "native-action.png"
    return {"id": actor_id, "assets": assets,
            "v35_matching_assets": True,
            "historical_native": {
                "skill": old_skill,
                "callback_ticks_also_in_capture": sorted(old_frames.intersection(old_motion["server_callback_ages"])),
                "contact_sheet": str(old_view.relative_to(ROOT)),
                "contact_sheet_sha256": sha(old_view.read_bytes()),
            },
            "source_sha256": {str(path.relative_to(ROOT)): sha(path.read_bytes())
                              for path in (code_file, renderer)},
            "motions": motions}


def main():
    actors = sys.argv[1:] or ACTORS
    with JAR.open("rb") as stream:
        assert hashlib.file_digest(stream, "sha256").hexdigest() == BUILD_SHA
    historical = json.loads(HISTORY.read_text())["resources"]
    native = json.loads(NATIVE.read_text())
    with ZipFile(JAR) as jar:
        results = {actor: sample(jar, actor, ACTORS[actor], historical, native) for actor in actors}
    print(json.dumps({
        "jar": {"path": str(JAR.relative_to(ROOT)), "sha256": BUILD_SHA},
        "historical_art_manifest": str(HISTORY.relative_to(ROOT)),
        "historical_native_check": str(NATIVE.relative_to(ROOT)),
        "historical_native_scope": native["scope"],
        "scope": "CPU keyframe sampling in model blocks, offline. Server callback is not observed damage. "
                 "World movement, render-time visibility and interpolation, and network sync are not executed.",
        "actors": results,
    }, indent=2))


if __name__ == "__main__":
    main()
