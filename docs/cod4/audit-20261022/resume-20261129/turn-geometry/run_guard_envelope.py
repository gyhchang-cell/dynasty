"""Use the retained model and Forge classes for T35 turn and stance geometry."""
import csv
import hashlib
import io
import itertools
import json
import math
import os
from pathlib import Path
import subprocess

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[4]
BUILD = ROOT / "build/t35-turn-envelope-offline-20261129"
DEPS = ROOT / "build/cod6-t35-root-offline-20261120/result.json"
MAPPED = ROOT / "build/dynasty-gradle-offline-check-20261122/output/classes/java/main"
JDK = Path("/Library/Java/JavaVirtualMachines/temurin-17.jdk/Contents/Home/bin")
DIRECTIONS = (0, 45, 90)


def digest(p):
    with p.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def run():
    anchor = json.loads((HERE.parent / "t35-paired-turn-summary.json").read_bytes())["inputs"]
    for path, expected in anchor["mapped_classes"].items():
        assert digest(ROOT / path) == expected
    rebuild = ROOT / anchor["rebuilt_jar"]["path"]
    assert digest(rebuild) == anchor["rebuilt_jar"]["sha256"]
    recorded = json.loads(DEPS.read_bytes())["dependencies"]
    deps = [ROOT / p for p in recorded if (ROOT / p).is_file()]
    for dependency in deps:
        assert digest(dependency) == recorded[str(dependency.relative_to(ROOT))]
    classpath = os.pathsep.join(str(p) for p in [MAPPED, *deps])
    BUILD.mkdir(exist_ok=True)
    subprocess.run([JDK/"javac", "-proc:none", "-cp", classpath, "-d", BUILD, HERE/"T35GuardTurnEnvelope.java"],
                   cwd=ROOT, check=True)
    command = [JDK/"java", "-ea", "-Djava.awt.headless=true", "-cp", str(BUILD)+os.pathsep+classpath,
               "T35GuardTurnEnvelope"]
    data = subprocess.check_output(command, cwd=ROOT)
    assert data == subprocess.check_output(command, cwd=ROOT)
    return data, anchor


def analyze(data):
    rows = list(csv.DictReader(io.StringIO(data.decode())))
    assert len(rows) == 4212
    sets = {}
    for row in rows:
        number = (row["track"], row["direction"], row["spacing"], row["frame"])
        sets.setdefault(number, []).append(row)
    assert len(sets) == 468
    summaries = {}
    for (case, direction, spacing, frame), actors in sets.items():
        assert len(actors) == 9 and {r["slot"] for r in actors} == set(map(str, range(9)))
        key = (case, spacing)
        s = summaries.setdefault(key, {"nine_model_frames": 0, "full_body_aabb_overlap_pairs": 0,
            "full_body_grip_inside_neighbour_boxes": 0, "min_axis_separation": 10.0,
            "projection_interval_overlap_pair_frames": {d: 0 for d in DIRECTIONS}})
        s["nine_model_frames"] += 1
        for a, b in itertools.combinations(actors, 2):
            separation = max(max(float(a[f"body_min_{d}"]) - float(b[f"body_max_{d}"]),
                                 float(b[f"body_min_{d}"]) - float(a[f"body_max_{d}"])) for d in "xyz")
            s["min_axis_separation"] = min(s["min_axis_separation"], separation)
            if separation < 0:
                s["full_body_aabb_overlap_pairs"] += 1
            for owner, other in [(a, b), (b, a)]:
                for hand in ("r", "l") if owner["role"] in ("SHIELD", "CROSSBOW") else ("r",):
                    if all(float(other[f"body_min_{d}"]) < float(owner[f"grip_{hand}_{d}"])
                           < float(other[f"body_max_{d}"]) for d in "xyz"):
                        s["full_body_grip_inside_neighbour_boxes"] += 1
            for view in DIRECTIONS:
                if min(float(a[f"view{view}_max"]), float(b[f"view{view}_max"])) > max(
                       float(a[f"view{view}_min"]), float(b[f"view{view}_min"])):
                    s["projection_interval_overlap_pair_frames"][view] += 1
    for (_, spacing), values in summaries.items():
        if float(spacing) > 2:
            assert values["full_body_aabb_overlap_pairs"] == 0
            assert values["full_body_grip_inside_neighbour_boxes"] == 0
        else:
            assert values["full_body_aabb_overlap_pairs"] > 0
    stationary = [r for r in rows if r["track"] == "stationary"]
    floor = {}
    for track in ("stationary", "carryover"):
        soles = [float(r[f"sole_{side}"]) for r in rows if r["track"] == track for side in ("left", "right")]
        floor[track] = [min(soles), max(soles)]
    assert floor["stationary"][1] - floor["stationary"][0] < 1e-5
    feet = []
    for side in ("left", "right"):
        for key, frame in sets.items():
            if key[0] != "stationary" or key[2] != "2.50000000" or key[3] != "0":
                continue
            final = sets[(*key[:-1], "12")]
            for a,b in zip(frame, final):
                feet.append(math.hypot(float(a[f"{side}_x"])-float(b[f"{side}_x"]),
                                       float(a[f"{side}_z"])-float(b[f"{side}_z"])))
    assert feet
    return {"sample_count": len(rows), "sole_y_range": floor,
            "largest_stationary_boot_aabb_center_motion": max(feet), "groups": [
                {"case": case, "spacing": spacing, **v} for (case, spacing), v in summaries.items()]}


def main():
    rows, pin = run()
    results = analyze(rows)
    (HERE / "t35-guard-turn-geometry.csv").write_bytes(rows)
    report = {"status": "OFFLINE_MODEL_GEOMETRY_ONLY", **results,
              "sha256_csv": hashlib.sha256(rows).hexdigest(), "input": pin["rebuilt_jar"],
              "probe_hashes": {p.name: digest(p) for p in (Path(__file__), HERE/"T35GuardTurnEnvelope.java")},
              "native_team_frames_new": 0}
    (HERE / "t35-guard-turn-geometry.json").write_text(json.dumps(report, indent=2)+"\n")
    print(results["sample_count"], results["sole_y_range"], results["largest_stationary_boot_aabb_center_motion"])


if __name__ == "__main__":
    main()
