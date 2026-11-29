"""Index actual retained frames against the clock and asset identity they recorded."""
from collections import Counter, defaultdict
import hashlib
import io
import json
from pathlib import Path
import re
from zipfile import ZipFile

from PIL import Image

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[4]
ART = ROOT / "docs/art"
V35 = ART / "creature-mc-v35"
ARMY = ROOT / "docs/blueprint-cod1/ingame/local-20261010-army-network"
ELITES = ART / "cod2-voxel-v1/native/elites6"
REBUILD = ROOT / "build/dynasty-gradle-offline-check-20261122/output/libs/dynasty-1.4.0.jar"
RELEASE = ROOT / "dist/dynasty-1.4.0-modrinth.mrpack"
MEMBER = "overrides/mods/dynasty-1.4.0.jar"
ASSETS = ROOT / "src/main/resources"


def sha(data):
    return hashlib.sha256(data).hexdigest()


def file_hash(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def pin(path):
    return {"path": str(path.relative_to(ROOT)), "sha256": file_hash(path)}


def loader(path):
    return json.loads(path.read_bytes())


def v35_clips(rebuild, release):
    check = loader(V35 / "native-checks.json")
    resources = loader(V35 / "runtime-manifest.json")["resources"]
    assert len(resources) == 27
    for name, h in resources.items():
        assert h == sha(rebuild.read(name)) == sha(release.read(name)) == file_hash(ASSETS / name), name

    clocks = defaultdict(dict)
    skills, renderers = {}, {}
    for line in check["result"].splitlines():
        if matched := re.fullmatch(r"(\w+) frame=(\d+) clientTick=(\d+)(?: actionTick=(\d+))?", line):
            name, frame, client, action = matched.groups()
            clocks[name][int(frame)] = [int(client), None if action is None else int(action)]
        elif matched := re.fullmatch(r"(\w+) synchronized existing skill=(\d+)", line):
            skills[matched[1]] = int(matched[2])
        elif matched := re.fullmatch(r"(\w+)-action renderer=(\w+) bowUse=(true|false)", line):
            renderers[matched[1]] = matched[2]

    output = {}
    for name, row in check["entities"].items():
        ticks = row["sampledTicks"]
        path = V35 / name / "native-action.webp"
        frames, time = [], 0
        with Image.open(path) as im:
            assert im.n_frames == len(ticks)
            for i, tick in enumerate(ticks):
                im.seek(i)
                image = im.convert("RGB")
                length = im.info["duration"]
                assert time == 50 * tick
                client, action = clocks[name][tick]
                assert action is None, (name, tick)
                frames.append({"webp_frame": i, "capture_wait_minus_34": tick, "client_entity_tick": client,
                               "skill_elapsed_verified": None, "duration_ms": length,
                               "decoded_rgb_sha256": sha(image.tobytes())})
                time += length
        assert frames[-1]["capture_wait_minus_34"] == 144
        output[name] = {"webp": pin(path), "fixture_requested_skill": skills[name],
                        "reported_renderer": renderers[name],
                        "body_assets": {k: v for k, v in resources.items() if name in k}, "frames": frames}
    return {"sources": [pin(V35 / "native-checks.json"), pin(V35 / "runtime-manifest.json"),
                        pin(ROOT / "tools/art/creature-mc-v35/qa/com/dynasty/client/Cod1CreatureQa.java"),
                        pin(ROOT / "tools/art/creature-mc-v35/publish.py")],
            "exact_current_asset_entries": len(resources), "indexed_frames": sum(len(x["frames"]) for x in output.values()),
            "scope": "Rendered art-fixture sequence on each selected elite. Clip label is known; capture wait and entity tick are not the server action epoch.",
            "assets": output}


def t35_old_loopback(release):
    record = re.compile(r"(\S+) entity=(\w+) uuid=([0-9a-f-]+) skill=(\d+) phase=(\w+) start=(-?\d+) clientTime=(\d+) actionAge=([\d.]+)")
    render = re.compile(r"Rendered (\w+) requested=(\S+) queued=(\S+) controller=(\w+)")
    by_side, photos = {}, {}
    for side in ("host", "peer"):
        stage_rows = defaultdict(dict)
        folder = ARMY / side
        lines = (folder / "observations.txt").read_text().splitlines()
        for i, line in enumerate(lines):
            if matched := record.fullmatch(line):
                stage, name, entity, skill, phase, start, client, age = matched.groups()
                rendered = render.match(lines[i+2])
                assert rendered[1] == name
                stage_rows[stage][name] = {"uuid": entity, "skill": int(skill), "phase": phase, "start": int(start),
                                           "client_tick": int(client), "action_age": float(age), "queued": rendered[3]}
        stages = sorted(folder.glob("*.png"))
        assert len(stages) == 23 and len(stage_rows) == 15
        for source in stages:
            idx = int(source.name[:2])
            assert f"Captured " in (ARMY / "coord" / f"captured-{idx}-{side}.txt").read_text()
        photos[side] = [pin(p) for p in stages]
        by_side[side] = stage_rows

    host, peer = by_side["host"], by_side["peer"]
    assert host.keys() == peer.keys()
    ids = []
    controller_differences = []
    for stage, rows in host.items():
        assert rows.keys() == peer[stage].keys() and len(rows) == 5
        for name, h in rows.items():
            p = peer[stage][name]
            assert all(h[k] == p[k] for k in ("uuid", "skill", "phase", "start")), (stage, name)
            if h["queued"] != p["queued"]:
                controller_differences.append({"stage": stage, "actor": name, "host": h["queued"], "peer": p["queued"]})
            ids.append(h["uuid"])
    assert len(set(ids)) == 75
    old = loader(ARMY / "artifact-manifest.json")
    entries = {row["path"]: row["sha256"] for tree in old["trees"] for row in tree["entries"]}
    names = set(next(iter(host.values())))
    assert "imperial_soldier" not in names
    body_members = {p: {"old": h, "current": sha(release.read(p)) if p in release.namelist() else None}
                    for p, h in entries.items() if p.startswith("assets/") and
                    ("/geo/" in p or "/animations/" in p) and any(f"/{name}." in p for name in names)}
    return {"sources": [pin(ARMY / "artifact-manifest.json"),
                        *(pin(ARMY / side / "observations.txt") for side in by_side),
                        pin(ROOT / "tools/blueprint/qa-src/com/dynasty/client/BlueprintClientQa.java")],
            "view_capture_pairs": 23, "detailed_actor_pairs": len(ids),
            "same_uuid_across_detailed_stages": 0, "entity_ids": sorted(names),
            "queued_clip_differences": controller_differences,
            "body_members": body_members, "photos": photos, "stages": by_side,
            "qualifies_for_paid_imperial_formation": False}


def cod2_elites(release):
    samples = loader(ELITES / "samples.json")
    history = {r["path"]: r["sha256"] for tree in loader(ELITES / "runtime-manifest.json")
               for r in tree["files"] if r["path"].startswith("assets/dynasty/")}
    combat = [r for r in samples if r.get("skill", 0)]
    assert len(combat) == 18 and max(Counter(r["uuid"] for r in combat).values()) == 1
    rows = []
    for r in combat:
        name = r["id"]
        old = {}
        for pre, suffix in (("geo", ".geo.json"), ("animations", ".animation.json"), ("textures/entity", ".png")):
            key = f"assets/dynasty/{pre}/blueprint/cod2_voxel/{name}{suffix}"
            old[key] = {"old": history[key], "current_file": sha(release.read(key))}
        p = ELITES / f'{r["stage"]:02d}-{name}-{r["view"]}.png'
        exact_evidence = {k: r[k] for k in ("stage", "id", "view", "uuid", "skill", "start", "position",
                                            "clip", "actualBakedBones", "actualTargetHealth",
                                            "actualNet", "actualWheels", "actualSpiders", "actualBloodPools")}
        exact_evidence["capture_age_since_publication"] = r["age"]
        exact_evidence["historical_assets"] = old
        exact_evidence["image"] = pin(p)
        rows.append(exact_evidence)
    return {"sources": [pin(ELITES / "samples.json"), pin(ELITES / "runtime-manifest.json"), pin(ELITES / "PASS.txt"),
                        pin(ROOT / "tools/art/cod2-voxel/qa/com/dynasty/client/Cod2EliteVoxelClientQa.java"),
                        pin(ROOT / "src/main/java/com/dynasty/client/BossEightArtBindings.java")],
            "binds_to_current_boss_forms_pose": False, "screenshot_rows": rows,
            "scope": "Same screenshot and recorded state per fixture. Combatant and target were created anew per stage; measured historical outcomes remain valid for those fixtures."}


def main():
    with (ZipFile(REBUILD) as baseline, ZipFile(RELEASE) as wrapper,
          ZipFile(io.BytesIO(wrapper.read(MEMBER))) as release):
        out = {
            "status": "RETAINED_NATIVE_FRAMES_INDEXED_SCOPE_LIMITS",
            "baseline": pin(REBUILD), "release": pin(RELEASE),
            "v35": v35_clips(baseline, release), "t35_rejected_old_loopback": t35_old_loopback(release),
            "t36_elites6_legacy_only": cod2_elites(release),
            "new_game_starts": 0, "new_damage_observations": 0,
        }
    (HERE / "retained-native-frame-index.json").write_text(json.dumps(out, indent=2) + "\n")
    print(out["v35"]["indexed_frames"], "v35 sequence frames,", out["t35_rejected_old_loopback"]["detailed_actor_pairs"],
          "old non-T35 actor pairs,", len(out["t36_elites6_legacy_only"]["screenshot_rows"]), "legacy elite action photos")


if __name__ == "__main__":
    main()
