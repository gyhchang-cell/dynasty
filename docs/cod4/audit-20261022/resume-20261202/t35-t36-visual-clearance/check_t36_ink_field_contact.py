"""Inspect the Ink Assassin's field skids and blade clearance at four callbacks."""
import csv
import hashlib
import json
import math
from pathlib import Path
import runpy
from zipfile import ZipFile

import numpy as np

from check_t36_corpse_contact import AUDIT, HERE, ROOT, digest, pin

ENTITY = "mojia_jueying_cike"
STARTS = (10, 22, 34, 46)
CALLBACKS = (15, 27, 39, 51)
CORNERS = np.array([[-2, -2], [2, -2], [2, 2], [-2, 2]])
FIELD_RADIUS = 1.1
TARGET_WIDTH = .6
SKIDS = ("left_bamboo_skid", "right_bamboo_skid")
BLADES = ("left_reverse_dagger", "right_reverse_dagger")
WATCH = SKIDS+BLADES+("left_silk_tail1", "right_silk_tail1")


def movement(age):
    segment = max(i for i, start in enumerate(STARTS) if start <= age)
    start = STARTS[segment]
    origin, end = CORNERS[segment], CORNERS[(segment+2) % 4]
    fraction = min(1, (age-start+1)/10)
    return segment, fraction, origin+(end-origin)*fraction, math.atan2(*(end-origin))


def numeric_rows(renderer, geo, animation):
    rows = []
    for age in range(10, 56):
        segment, fraction, origin, yaw = movement(age)
        quads = renderer.geometry(ENTITY, f"animation.{ENTITY}.field", age,
                                  geo_path=geo, animation_path=animation)
        body = [p[:,1].min()/16 for p, _, name in quads if name != "death_wash"]
        c, s = math.cos(yaw), math.sin(yaw)
        rotation = np.array([[c, s], [-s,c]])
        for name in WATCH:
            pts = np.unique(np.concatenate([p for p, _, n in quads if n == name]), axis=0)
            pts = pts * [-1, 1, -1] / 16
            idx = int(pts[:,1].argmin())
            lowest = pts[idx]
            radii = np.linalg.norm(pts[:,(0,2)], axis=1)
            farthest = pts[int(radii.argmax())]
            extent = float(radii.max())
            low_world = origin+rotation @ lowest[[0,2]]
            far_world = origin+rotation @ farthest[[0,2]]
            rows.append({"tick": age, "segment": segment+1, "advance_fraction": fraction,
                         "role": "callback" if age in CALLBACKS else "blink_and_step" if age in STARTS else "traverse",
                         "bone": name, "root_x": round(float(origin[0]),6), "root_z": round(float(origin[1]),6),
                         "flat_mesh_gap": round(float(lowest[1]),6),
                         "low_world_x": round(float(low_world[0]),6), "low_world_z": round(float(low_world[1]),6),
                         "part_max_horizontal_radius": round(extent,6),
                         "farthest_world_x": round(float(far_world[0]),6),
                         "farthest_world_z": round(float(far_world[1]),6),
                         "whole_visible_minimum_y": round(float(min(body)),6)})
    return rows


def main():
    base = runpy.run_path(str(AUDIT/"resume-20261126/t36-boss-contact-probe.py"))
    logic = ROOT/"src/main/java/com/dynasty/blueprint/elite/InkAssassin.java"
    files = logic.read_text()
    assert 'List.of(15,27,39,51)' in files
    assert 'begin=10+segment*12' in files and '(age-begin+1)/10D' in files
    assert 'int[] starts={0,1,2,3},ends={2,3,0,1}' in files
    assert files.index("if(!step(from.lerp") < files.index("attack.advance(now,this::impact)")
    assert "CombatGeometry.Shape.CIRCLE,1.1" in files
    combat_math = ROOT/"src/main/java/com/dynasty/blueprint/combat/CombatGeometry.java"
    sphere_source = combat_math.read_text()
    assert 'case CIRCLE -> radius <= range+padding;' in sphere_source
    assert 'Math.max(box.getXsize(), box.getZsize()) * .5' in sphere_source
    prior_path = AUDIT/"resume-20261126/t36-elite-motion-samples.json"
    prior = json.loads(prior_path.read_bytes())
    actor = prior["actors"]["InkAssassin"]
    assert actor["motions"]["field"]["server_callback_ages"] == list(CALLBACKS)
    assert all(digest(ROOT/p) == v for p,v in actor["source_sha256"].items())
    rebuild = base["REBUILD"]
    assert digest(rebuild) == prior["jar"]["sha256"]
    with ZipFile(rebuild) as jar:
        for p, sha in actor["assets"].items():
            assert hashlib.sha256(jar.read(p)).hexdigest() == digest(base["RES"]/p) == sha
    geo, animation = [base["RES"]/next(p for p in actor["assets"] if p.endswith(suffix))
                      for suffix in (".geo.json", ".animation.json")]
    historical = actor["historical_native"]
    assert historical["skill"] == 412 and not historical["callback_ticks_also_in_capture"]
    assert digest(ROOT/historical["contact_sheet"]) == historical["contact_sheet_sha256"]
    assert np.allclose(movement(15)[2], [.4,.4])
    assert np.allclose(movement(27)[2], [-.4,.4])
    rows = numeric_rows(base["r"], geo, animation)
    assert len(rows) == 46*len(WATCH)
    output = HERE/"t36-ink-field-contact.csv"
    with output.open("w", newline="") as f:
        writer = csv.DictWriter(f, rows[0].keys(), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    report = {
        "status": "AUTHORED_FIELD_GEOMETRY_ON_IDEAL_FLAT_GRID",
        "scope": "visible mesh relative to flat unobstructed constant-Y root through four 412 segments",
        "skill": 412, "server_circle_radius": FIELD_RADIUS, "callback_ticks": list(CALLBACKS),
        "target_center_outer_rejection_control": {
            "width": TARGET_WIDTH, "allowed_center_radius_after_padding": FIELD_RADIUS+TARGET_WIDTH/2,
            "note": "Target center hypothetically placed at outer dagger vertex. "
                    "The radial predicate alone rejects it before height, occlusion or target eligibility matters.",
            "all_callback_dagger_endpoints_outside": all(
                r["part_max_horizontal_radius"] > FIELD_RADIUS+TARGET_WIDTH/2
                for r in rows if r["role"] == "callback" and r["bone"] in BLADES),
            "source": pin(combat_math),
        },
        "clip_resources_sha256": actor["assets"], "source_files_sha256": actor["source_sha256"],
        "rebuild": pin(rebuild), "previous_pose_evidence": pin(prior_path), "retained_native": historical,
        "retained_native_scope": "field pose only. No callback-tick or ground path in retained capture.",
        "part_clearance_ranges": {name: [
            min(r["flat_mesh_gap"] for r in rows if r["bone"] == name),
            max(r["flat_mesh_gap"] for r in rows if r["bone"] == name)] for name in WATCH},
        "callback_rows": [r for r in rows if r["role"] == "callback"],
        "samples": len(rows), "csv": pin(output),
    }
    (HERE/"t36-ink-field-contact.json").write_text(json.dumps(report, indent=2)+"\n")
    print(report["part_clearance_ranges"])


if __name__ == "__main__":
    main()
