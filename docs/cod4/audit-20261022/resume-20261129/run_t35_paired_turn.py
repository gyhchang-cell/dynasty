"""Rebuild the small offline pose probe against the existing Forge-mapped build."""
import argparse
import csv
import hashlib
import io
import itertools
import json
import math
import os
from pathlib import Path
import subprocess
import zipfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
MAPPED = "build/dynasty-gradle-offline-check-20261122/output/classes/java/main"
JAR = "build/dynasty-gradle-offline-check-20261122/output/libs/dynasty-1.4.0.jar"
DEPS = "build/cod6-t35-root-offline-20261120/result.json"
CLASSES = [
    "com/dynasty/army/ArmyRoster.class",
    "com/dynasty/army/ArmyMenu.class",
    "com/dynasty/entity/ImperialSoldier$FormationGoal.class",
    "com/dynasty/client/character/DynastyCharacterModel.class",
    "com/dynasty/client/character/DynastyCharacterRenderer.class",
]
DEPENDENCY_CLASSES = [
    "net/minecraft/util/Mth.class",
    "net/minecraft/world/entity/WalkAnimationState.class",
    "net/minecraft/client/renderer/entity/LivingEntityRenderer.class",
]


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def zip_digests(path, entries):
    with zipfile.ZipFile(path) as archive:
        return {entry: hashlib.sha256(archive.read(entry)).hexdigest() for entry in entries}


def run(jdk):
    build = ROOT / "build/t35-paired-turn-offline-20261129"
    build.mkdir(exist_ok=True)
    recorded = json.loads((ROOT / DEPS).read_bytes())["dependencies"]
    dependencies = [ROOT / path for path in recorded if (ROOT / path).is_file()]
    used = {str(path.relative_to(ROOT)): digest(path) for path in dependencies}
    if any(recorded[path] != value for path, value in used.items()):
        raise ValueError("Local mapped dependencies differ from the retained receipt")
    forge, = [path for path in dependencies if path.name.endswith("-recomp.jar")]
    classpath = os.pathsep.join(map(str, [ROOT / MAPPED, *dependencies]))
    subprocess.run([jdk / "bin/javac", "-proc:none", "-cp", classpath,
                    "-d", build, HERE / "T35PairedTurn.java"], check=True, cwd=ROOT)
    command = [jdk / "bin/java", "-Djava.awt.headless=true", "-cp",
               os.pathsep.join((str(build), classpath)), "T35PairedTurn"]
    result = subprocess.check_output(command, cwd=ROOT)
    assert result == subprocess.check_output(command, cwd=ROOT)
    checks = {
        "dependency_receipt_sha256": digest(ROOT / DEPS),
        "verified_dependency_count": len(used),
        "missing_dependency_paths": sorted(set(recorded) - set(used)),
        "forge": {"path": str(forge.relative_to(ROOT)), "sha256": digest(forge),
                  "classes": zip_digests(forge, DEPENDENCY_CLASSES)},
        "mapped_classes": {f"{MAPPED}/{entry}": digest(ROOT / MAPPED / entry) for entry in CLASSES},
        "rebuilt_jar": {"path": JAR, "sha256": digest(ROOT / JAR),
                        "classes": zip_digests(ROOT / JAR, CLASSES)},
        "repeat_byte_identical": True,
    }
    return result, checks


def analyze(result):
    rows = list(csv.DictReader(io.StringIO(result.decode())))
    assert len(rows) == 2910
    groups = []
    for (number, mode), chunk in itertools.groupby(rows, key=lambda r: (r["formation"], r["mode"])):
        by_slot = {1: {}, 7: {}}
        for row in chunk:
            slot, tick = int(row["slot"]), int(row["tick"])
            assert tick not in by_slot[slot]
            by_slot[slot][tick] = row
        assert all(set(trace) == set(range(-2, 95)) for trace in by_slot.values())
        group = {"formation": int(number), "mode": mode, "slots": {}}
        for slot, trace in by_slot.items():
            final = trace[94]
            assert float(final["goal_error"]) < .12 and float(final["walk_amount"]) < .001
            walking = [tick for tick, row in trace.items() if float(row["step"]) > 0]
            yaw_steps = [
                abs((float(trace[t]["body_yaw"]) - float(trace[t-1]["body_yaw"]) + 180) % 360 - 180)
                for t in range(-1, 95)
            ]
            yaw_render_errors = [
                abs((float(trace[t]["render_yaw"]) - float(trace[t-1]["body_yaw"]) + 180) % 360 - 180)
                for t in range(-1, 95)
            ]
            assert max(yaw_steps) <= 20.001 and max(yaw_render_errors) <= 10.001
            summary = {"first_motion": min(walking, default=None), "last_motion": max(walking, default=None),
                       "final_error": float(final["goal_error"]), "max_short_arc_halfstep": max(yaw_render_errors)}
            if mode == "camera":
                assert not walking and not max(yaw_steps)
                assert len({(r["goal_x"], r["goal_z"]) for r in trace.values()}) == 1
                assert not max(float(row["walk_amount"]) for row in trace.values())
            elif slot == 1:
                assert min(walking) == 7 and float(trace[2]["walk_amount"]) > .9
                assert all(not float(trace[t]["step"]) for t in range(7))
                summary["blocked_hurt_amount_tick2"] = float(trace[2]["walk_amount"])
            else:
                assert min(walking) == 0
            group["slots"][slot] = summary
        front, rear = by_slot.values()
        separation, tick = min((math.hypot(float(front[t]["x"]) - float(rear[t]["x"]),
                                            float(front[t]["z"]) - float(rear[t]["z"])), t)
                               for t in front)
        group["minimum_scripted_pair_distance"] = {"distance": separation, "tick": tick}
        groups.append(group)
    assert len(groups) == 15
    return groups


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("jdk_home", type=Path, help="Java 17 home directory")
    args = parser.parse_args()
    result, checks = run(args.jdk_home)
    groups = analyze(result)
    (HERE / "t35-paired-turn.csv").write_bytes(result)
    (HERE / "t35-paired-turn-summary.json").write_text(json.dumps({
        "status": "SCRIPTED_TRAJECTORY_REAL_SLOT_AND_POSE_ONLY",
        "source_hashes": {str(path.relative_to(ROOT)): digest(path) for path in [
            HERE / "T35PairedTurn.java", HERE / "run_t35_paired_turn.py",
            *(ROOT / "src/main/java" / entry.replace(".class", ".java").split("$")[0]
              for entry in CLASSES if "$" not in entry),
            ROOT / "src/main/java/com/dynasty/entity/ImperialSoldier.java",
        ]},
        "inputs": checks, "sample_count": 2910,
        "csv_sha256": hashlib.sha256(result).hexdigest(), "groups": groups,
        "game_starts": 0, "new_native_frames": 0,
    }, indent=2) + "\n")
    print("2910 samples repeat-identical across two headless runs. 15 paired cases checked.")
