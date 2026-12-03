"""Join historical climb samples to server lines and the original framebuffer files."""

from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
from zipfile import ZipFile


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[4]
ARCHIVE = ROOT / "docs/blueprint-cod1/ingame"
ASSETS = ROOT / "src/main/resources/assets/dynasty"
OLD = ROOT / "docs/art/cod2-voxel-v1/source/shanjing_shanxiao"
ID = "shanjing_shanxiao"
RELEASE = ROOT / "modpack/mods/dynasty-1.4.0.jar"
REBUILD = ROOT / "build/dynasty-gradle-offline-check-20261122/output/libs/dynasty-1.4.0.jar"


def ref(path):
    return {"path": str(path.relative_to(ROOT)), "sha256": sha256(path.read_bytes()).hexdigest()}


def read(path):
    return json.loads(path.read_bytes())


def read_lines(path):
    return [(i, json.loads(line)) for i, line in enumerate(path.read_bytes().splitlines(), 1) if line]


def rig_files(package):
    paths = [ASSETS / f"geo/blueprint/{ID}.geo.json", ASSETS / f"animations/blueprint/{ID}.animation.json"]
    with ZipFile(package) as jar:
        for path in paths:
            assert jar.read(str(path.relative_to(ASSETS.parents[1]))) == path.read_bytes(), path
    return paths


def candidate_plots(run, server):
    clients = []
    for role in ("host", "peer"):
        path = run / role / "20-climb-candidates.jsonl"
        if not path.is_file():
            continue
        by_state = {key: 0 for key in (True, False)}
        rows = []
        for line, raw in read_lines(path):
            original_line, matched = server[(raw["uuid"], raw["serverTick"])]
            shared_fields = ("uuid", "climbFace", "climbStart", "position", "velocity", "skill", "onGround")
            assert all(raw["server"][key] == matched[key] for key in shared_fields), path
            valid = raw["geometryValid"]
            frame = (path.parent / "20-autonomous-wall-climb.png" if valid else
                     path.parent / "diagnostics" / f"climb-rejected-{by_state[False]}.png")
            by_state[valid] += 1
            rows.append({"line": line, "server_line": original_line,
                         "wall_age_at_client_tick": raw["clientTick"] - raw["clientClimbStart"],
                         "image": ref(frame) if frame.is_file() else None,
                         **{k: raw[k] for k in ("uuid", "clientTick", "serverTick", "clientClimbStart", "clientClimbFace",
                                              "clientPosition", "clip", "rootAwayDot", "rootUpDot", "stanceContacts",
                                              "geometryValid", "contacts")}})
        assert by_state[True] <= 1
        clients.append({"role": role, "frames": rows, "source": ref(path)})
    return clients


def epochs(server):
    blocks = []
    for line, row in server:
        if not row.get("climbFace"):
            continue
        identity = row["uuid"], row["climbStart"], row["climbFace"]
        if not blocks or blocks[-1]["identity"] != identity:
            assert row["tick"] == row["climbStart"], (line, row)
            blocks.append({"identity": identity, "first_line": line, "first_tick": row["tick"], "count": 0})
        stage = blocks[-1]
        assert row["tick"] == stage["first_tick"] + stage["count"]
        stage.update(last_tick=row["tick"], last_line=line, count=stage["count"] + 1)
    by_tick = {(x["uuid"], x["tick"]): (n, x) for n, x in server}
    for block in blocks:
        identity = block["identity"][0]
        after = [by_tick[identity, tick] for tick in range(block["last_tick"]+1, block["last_tick"]+15)
                 if (identity, tick) in by_tick]
        next_frame = after[0] if after else None
        if next_frame:
            line, row = next_frame
            block["next_step"] = {"line": line, **{key: row.get(key) for key in ("tick", "climbFace", "onGround", "climbStart")}}
        landing = next(((line, row["tick"]) for line, row in after if row.get("onGround")), None)
        block["first_landing_in_next_14_ticks"] = landing
    return blocks


def main():
    current = rig_files(RELEASE)
    assert rig_files(REBUILD) == current
    old = [OLD / f"original.{kind}.json" for kind in ("geo", "animation")]
    sha = [ref(path)["sha256"] for path in old]
    results = {}
    summary = Counter()
    for run in sorted({file.parents[1] for file in ARCHIVE.glob("*/coord/encounter-trace.jsonl")}):
        path = run / "coord/encounter-trace.jsonl"
        saved = read_lines(path)
        if not any(row.get("climbFace") for _, row in saved):
            continue
        blocks = epochs(saved)
        clients = candidate_plots(run, {(x["uuid"], x["tick"]): (line, x) for line, x in saved})
        rows = [row for client in clients for row in client["frames"]]
        manifest = run / "artifact-manifest.json"
        old_match = None
        if manifest.is_file():
            lookup = {item["path"]: item["sha256"] for tree in read(manifest)["trees"] for item in tree["entries"]}
            members = [str(p.relative_to(ASSETS.parents[1])) for p in current]
            old_match = {"manifest": ref(manifest), "native_source_geo_anim_sha256": [lookup.get(p) for p in members],
                         "exact_saved_old_pair": sha == [lookup.get(p) for p in members]}
        summary.update(runs=1, server_rows=len(saved), attachment_epochs=len(blocks), client_candidates=len(rows),
                       age_12_or_more=sum(x["wall_age_at_client_tick"] >= 12 for x in rows),
                       age_13_or_more=sum(x["wall_age_at_client_tick"] >= 13 for x in rows),
                       exact_historical_pairs=int(bool(old_match and old_match["exact_saved_old_pair"])))
        results[run.name] = {"runtime_old_rig_binding": old_match, "server_file": ref(path),
                             "epochs": blocks, "clients": clients}
    current_native = ROOT / "docs/art/cod2-voxel-v1/native/ape-wall1"
    current_manifest = current_native / "runtime-manifest.json"
    native_members = {entry["path"]: entry["sha256"] for item in read(current_manifest) for entry in item["files"]}
    assert all(ref(p)["sha256"] == native_members[str(p.relative_to(ASSETS.parents[1]))] for p in current)
    live = [row for row in read(current_native / "samples.json") if row.get("view", "").startswith("mounted-")]
    assert len({row["uuid"] for row in live}) == len(live)
    data = {
        "scope": "Archived client contact telemetry and server attachment epochs. Image absence is explicit.",
        "qa": ref(ROOT / "tools/blueprint/qa-src/com/dynasty/client/BlueprintClientQa.java"),
        "baseline_rig": [ref(p) for p in old], "current_rig": [ref(p) for p in current],
        "package": [ref(RELEASE), ref(REBUILD)], "summary": dict(summary), "runs": results,
        "current_rig_mounted_images": {"manifest": ref(current_manifest), "samples": ref(current_native / "samples.json"),
                                       "frames": [{"image": ref(current_native / f"{r['stage']:02d}-{ID}-{r['view']}.png"),
                                                   **{k: r[k] for k in ("stage", "uuid", "view", "clip", "climbFace", "actualWall")},
                                                   "climb_epoch_saved": "climbStart" in r} for r in live]},
    }
    print(json.dumps(data, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
