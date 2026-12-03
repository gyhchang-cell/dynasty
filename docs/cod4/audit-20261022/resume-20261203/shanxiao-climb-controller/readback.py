"""Read the wall-climb rendering clock against the fixed archive without opening a game."""

import hashlib
import json
from pathlib import Path
from zipfile import ZipFile


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[4]
ASSET = ROOT / "src/main/resources/assets/dynasty"
JAVA = ROOT / "src/main/java/com/dynasty/blueprint"
ID = "shanjing_shanxiao"


def ref(path):
    return {"path": str(path.relative_to(ROOT)), "sha256": hashlib.sha256(path.read_bytes()).hexdigest()}


def read(path):
    return json.loads(path.read_bytes())


def anchors(path, phrases):
    lines = path.read_text().splitlines()
    return {**ref(path), "anchors": {k: next(i for i, line in enumerate(lines, 1) if word in line)
                                      for k, word in phrases.items()}}


def library():
    source = ROOT / "docs/art/armor-gecko-bake-20261111/geckolib-4.8.4-sources.jar"
    members = {
        "core/animation/AnimationController.java": ("processCurrentAnimation(double", "if (adjustedTick >=",
                                                     "this.shouldResetTick = true;", "adjustedTick = adjustTick(seekTime);",
                                                     "protected double adjustTick(double"),
        "loading/json/typeadapter/BakedAnimationsAdapter.java": ('"animation_length") * 20d',),
    }
    indexed = {}
    with ZipFile(source) as z:
        for member, phrases in members.items():
            path = "software/bernie/geckolib/" + member
            raw = z.read(path)
            lines = raw.decode().splitlines()
            hits = {s: [i for i, l in enumerate(lines, 1) if s in l] for s in phrases}
            assert all(hits.values()), hits
            indexed[path] = {"sha256": hashlib.sha256(raw).hexdigest(), "lines": hits}
    return {"source": ref(source), "members": indexed}


def sample_axis(track, tick, axis):
    knots = sorted((float(sec) * 20, xyz[axis]) for sec, xyz in track.items())
    if tick <= knots[0][0]:
        return knots[0][1]
    for (start, lo), (end, hi) in zip(knots, knots[1:]):
        if tick <= end:
            return lo + (hi - lo) * (tick - start) / (end - start)
    return knots[-1][1]


def running_climb_sample(elapsed, period, climb):
    # The next Gecko call at the end is a reset call: TemplateMob preserves its zero.
    # Following RUNNING frames seek the full elapsed time again, so the same check repeats.
    reset = elapsed >= period
    current = 0 if reset else elapsed
    continuous = elapsed % period
    values = {}
    for bone, axis in (("right_shoulder", 0), ("left_shoulder", 0), ("head", 1), ("tail", 1)):
        track = climb["bones"][bone]["rotation"]
        values[bone] = {"axis": axis, "reset_path_deg": round(sample_axis(track, current, axis), 6),
                        "periodic_control_deg": round(sample_axis(track, continuous, axis), 6)}
    return {"wall_age_ticks": elapsed, "ticks_sampled_with_current_running_logic": current,
            "periodic_control_ticks": continuous, "loop_reset_requested": reset,
            "authored_anim_only": values}


def old_edge(run, first, last):
    root = ROOT / "docs/blueprint-cod1/ingame" / f"local-20261010-first-four-{run}"
    path = root / "coord/encounter-trace.jsonl"
    raw = [(line, json.loads(row)) for line, row in enumerate(path.read_bytes().splitlines(), 1) if row]
    rows, seen = [], set()
    for line, row in raw:
        if not first <= row["tick"] <= last:
            continue
        seen.add(row["uuid"])
        rows.append({"line": line, **{k: row.get(k) for k in ("tick", "uuid", "climbFace", "climbStart", "onGround",
                     "climbing", "horizontalCollision", "skill", "velocity")}})
    assert len(seen) == 1
    assert [r["tick"] for r in rows] == list(range(first, last + 1))
    candidates = []
    for role in (("host", "peer") if run == "network" else ("host",)):
        source = root / role / "20-climb-candidates.jsonl"
        sample, = [json.loads(raw) for raw in source.read_bytes().splitlines() if raw]
        assert sample["uuid"] in seen
        candidates.append({**ref(source), "actual_client_clip": sample["clip"],
                           "server_tick": sample["serverTick"], "wall_epoch": sample["clientClimbStart"],
                           "client_tick": sample["clientTick"]})
    return {"server_trace": ref(path), "server_only_boundary_rows": rows, "saved_client_attachment_frames": candidates}


def current_rig_archives(assets):
    items = {}
    for run in ("ape-wall1", "ape-dao1"):
        folder = ROOT / "docs/art/cod2-voxel-v1/native" / run
        receipt = folder / "runtime-manifest.json"
        measured = {f["path"]: f["sha256"] for block in read(receipt) for f in block["files"]}
        for item in assets:
            member = item["path"].split("src/main/resources/", 1)[1]
            assert measured[member] == item["sha256"], member
        sample_path = folder / "samples.json"
        rows = [row for row in read(sample_path) if row.get("id") == ID]
        selected = []
        for row in rows:
            stage, view = row["stage"], row["view"]
            if run == "ape-wall1" and (0 <= stage <= 5 or stage in (9, 10)) or run == "ape-dao1" and stage == 7:
                frame = folder / f"{stage:02d}-{ID}-{view}.png"
                selected.append({"frame": ref(frame), **{k: row[k] for k in ("stage", "uuid", "view", "clip", "climbFace",
                                 "onGround", "skill", "age", "actionAge", "start")},
                                 "climb_epoch_saved": "climbStart" in row})
        assert selected
        items[run] = {"manifest": ref(receipt), "samples": ref(sample_path),
                      "body_resources_match": True, "selected_frames": selected}
    return items


def main():
    assets = [ref(ASSET / f"{path}/blueprint/{ID}{suffix}") for path, suffix in
              (("geo", ".geo.json"), ("animations", ".animation.json"), ("textures/entity", ".png"))]
    clips = read(ROOT / assets[1]["path"])["animations"]
    climb, hurt = (clips[f"animation.{ID}.{clip}"] for clip in ("climb", "hurt"))
    period = climb["animation_length"] * 20
    assert period == 12
    assert all("_climb_" not in bone for bone in climb["bones"])
    result = {
        "scope": "Source and authored-animation readback; original server endpoints are not a current-client replay.",
        "assets": assets,
        "source": [
            anchors(JAVA / "TemplateMob.java", {"losing_face": "if (best == null)", "hurt_priority": 'return "hurt";',
                    "climb_selection": 'climbFace() != null) return "climb";', "epoch_override": "&& climbStartTime() >= 0"}),
            anchors(JAVA / "client/TemplateMobRenderer.java", {"wall_gate": "var wall = mob.climbFace();",
                    "wall_pitch": "Axis.XP.rotationDegrees(90F)"}),
            anchors(JAVA / "client/TemplateSecondaryMotion.java", {"reset_on_each_draw": "resetProcedural(model,mob.kind());",
                    "solve_gate": "solveClimb(model,mob,s,now)", "solve_clock": "Math.floorMod(now-mob.climbStartTime(),6)"}),
            anchors(JAVA / "AnimationProfile.java", {"loop_list": "public boolean loops"}),
        ],
        "geckolib_4_8_4": library(),
        "climb_ticks": period, "hurt_ticks": hurt["animation_length"] * 20,
        "frames_pre_post_loop_edge": [running_climb_sample(t / 2, period, climb) for t in range(18, 37)],
        "archives": {"network": old_edge("network", 1105, 1113), "solo": old_edge("solo", 985, 993)},
        "current_body_archive_attribution": current_rig_archives(assets),
    }
    print(json.dumps(result, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
