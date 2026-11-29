"""Bind the first visible helix orb center to the matching animated vessel port."""
import csv
import hashlib
import json
import math
from pathlib import Path
import runpy
import zipfile

import numpy as np

HERE = Path(__file__).resolve().parent
AUDIT = HERE.parent
BASE = runpy.run_path(str(AUDIT / "resume-20261126/t36-boss-contact-probe.py"))
ROOT = BASE["ROOT"]
BODY = "yinyang_liandan_fangshi"
ORB = "alchemist_cast_orb"
REBUILD = BASE["REBUILD"]


def load_form(jar, name):
    paths = [f"assets/dynasty/geo/blueprint/elite/{name}.geo.json",
             f"assets/dynasty/animations/blueprint/elite/{name}.animation.json"]
    data = [jar.read(path) for path in paths]
    assert all(content == (BASE["RES"] / path).read_bytes() for path, content in zip(paths, data))
    return [json.loads(content) for content in data], dict(zip(paths, map(BASE["sha"], data)))


def coordinates(record, field, point):
    record.update({f"{field}_{axis}": round(float(value), 7) for axis, value in zip("xyz", point)})


def sample(body, orb):
    bones = body[0]["minecraft:geometry"][0]["bones"]
    by_name = {bone["name"]: bone for bone in bones}
    clip = body[1]["animations"][f"animation.{BODY}.helix"]
    orb_root, warm, cold, _pill = orb[0]["minecraft:geometry"][0]["bones"]
    assert warm["name"] == "warm" and cold["name"] == "cold"
    assert set(orb[1]["animations"][f"animation.{ORB}.spin"]["bones"]["root"]) == {"rotation"}
    center = np.array(warm["cubes"][0]["origin"]) + .5 * np.array(warm["cubes"][0]["size"])
    assert center.tolist() == orb_root["pivot"] == cold["pivot"]
    orb_visual_offset = center / 16
    rows = []
    for age in range(12, 22):
        world = BASE["matrices"](bones, clip["bones"], age / 20)
        for port, side in (("warm_port", 1), ("cold_port", -1)):
            bone = by_name[port]
            cube = bone["cubes"][0]
            # Midpoint of the foremost y/z face, where the nozzle reads on screen.
            face = np.array(cube["origin"]) + np.array(cube["size"]) * [.5, .5, 0]
            nozzle = BASE["point"](world, bone, face)
            for pitch in (-30, -10, 0, 10, 30):
                row = {"skill_age": age, "orb_age": None if age < 16 else age - 16,
                       "pitch": pitch, "port": port, "side": side}
                coordinates(row, "nozzle", nozzle)
                if age >= 16:
                    t = age - 16
                    angle = math.radians(pitch)
                    forward = np.array([0, math.sin(angle), math.cos(angle)])
                    common = np.array([0, 1.5, .55]) + forward * (.3 * t)
                    phase = t * .32 + (math.pi if side < 0 else 0)
                    lateral = np.array([-.65 * math.cos(phase), .65 * math.sin(phase), 0])
                    position = common + lateral
                    visible = position + orb_visual_offset
                    coordinates(row, "orb_origin", position)
                    coordinates(row, "orb_visible_core", visible)
                    row["visible_core_distance"] = round(float(np.linalg.norm(visible - nozzle)), 7)
                    row["swapped_side_distance"] = round(float(np.linalg.norm(common - lateral + orb_visual_offset - nozzle)), 7)
                rows.append(row)
    return rows


def main():
    assert BASE["file_sha"](REBUILD) == BASE["REBUILD_SHA256"]
    java = ROOT / "src/main/java/com/dynasty/blueprint/elite"
    expected_source = {
        "Alchemist.java": ("scale(.55)).add(0,1.5,0)", "orb.launch(this,attack.origin(),attack.direction(),side)"),
        "AlchemistOrb.java": ("setPos(point(0))", "age*.32", "age*.3", ".65*Math.cos", ".65*Math.sin"),
        "client/AlchemistRenderer.java": ('e.side()>0?"warm":"cold"', "b.setChildrenHidden"),
    }
    for name, markers in expected_source.items():
        assert all(m in (java / name).read_text() for m in markers), name
    history = ROOT / "docs/art/creature-mc-v35"
    historic = json.loads((history / "runtime-manifest.json").read_bytes())["resources"]
    with zipfile.ZipFile(REBUILD) as jar:
        body, keys = load_form(jar, BODY)
        orb, more = load_form(jar, ORB)
        keys.update(more)
        texture = f"assets/dynasty/textures/entity/blueprint/elite/{BODY}.png"
        keys[texture] = BASE["sha"](jar.read(texture))
        assert keys[texture] == BASE["file_sha"](BASE["RES"] / texture)
        code = {name: BASE["sha"](jar.read(f"com/dynasty/blueprint/elite/{name}"))
                for name in ("Alchemist.class", "AlchemistOrb.class", "client/AlchemistRenderer.class",
                             "client/AlchemistRenderer$OrbRenderer$1.class")}
    bind = {path: {"rebuilt": h, "v35": historic.get(path), "match": h == historic.get(path)}
            for path, h in keys.items()}
    assert all(record["match"] for path, record in bind.items() if BODY in path)
    rows = sample(body, orb)
    first = [row for row in rows if row["orb_age"] == 0]
    assert len(rows) == 100 and len(first) == 10
    assert all(row["visible_core_distance"] < .25 and row["swapped_side_distance"] > 1.25 for row in first)
    output = HERE / "t36-alchemist-socket-controls.csv"
    with output.open("w", newline="") as f:
        writer = csv.DictWriter(f, rows[-1].keys(), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    sheet = history / BODY / "native-action.png"
    result = {
        "status": "OFFLINE_FIRST_ORB_CENTER_AND_COLOR_SIDE_ONLY",
        "jar": {"path": str(REBUILD.relative_to(ROOT)), "sha256": BASE["REBUILD_SHA256"]},
        "assets": bind, "classes": code,
        "source_inputs": {str(path.relative_to(ROOT)): BASE["file_sha"](path) for path in [
            *(java / name for name in expected_source), Path(__file__), history / "runtime-manifest.json"]},
        "samples": len(rows),
        "first_visible_core_distances": {row["port"]: row["visible_core_distance"] for row in first if row["pitch"] == 0},
        "first_visible_core_wrong_side_distances": {row["port"]: row["swapped_side_distance"] for row in first if row["pitch"] == 0},
        "historical_action": {"path": str(sheet.relative_to(ROOT)), "sha256": BASE["file_sha"](sheet),
                              "body_capture_at_skill_age_16": True, "new_native_orb_uuid_pairs": 0},
        "csv_sha256": BASE["file_sha"](output),
    }
    print(result["first_visible_core_distances"], result["first_visible_core_wrong_side_distances"])
    (HERE / "t36-alchemist-socket-controls-summary.json").write_text(json.dumps(result, indent=2) + "\n")


if __name__ == "__main__":
    main()
