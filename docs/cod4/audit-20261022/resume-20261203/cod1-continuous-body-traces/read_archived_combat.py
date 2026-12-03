"""Read retained host, renderer-observation and resource records without replaying Minecraft."""

import csv
import hashlib
import json
import math
import re
from collections import Counter, defaultdict
from io import BytesIO
from pathlib import Path
from zipfile import ZipFile


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[4]
BASE = ROOT / "docs/blueprint-cod1/ingame"
SOURCE = ROOT / "tools/blueprint/qa-src/com/dynasty/client"
PACK = ROOT / "dist/dynasty-1.4.0-modrinth.mrpack"
RUNS = (
    ("headless-combat-network48", "xianzhen_duantoujiang", "Headless", "HeadlessGeneral"),
    ("jinwu-combat-network24", "pilin_zhijinwu", "Jinwu", "Jinwu"),
    ("hammer-combat-network48", "juchui_jinjia_lishi", "Hammer", "HammerGuardian"),
)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def record(path):
    return {"path": str(path.relative_to(ROOT)), "sha256": sha(path.read_bytes())}


def read(path):
    return json.loads(path.read_text())


def coordinates(actor):
    position = tuple(float(x.strip()) for x in actor["position"].strip("()").split(","))
    assert len(position) == 3
    return position


def fired(actor):
    match = re.search(r"Fired:\[I;([^\]]*)\]", actor["attack"])
    assert match is not None
    return sorted(int(age) for age in match[1].split(",") if age)


def describe_pose_window(epoch, rows):
    first, last = rows[0], rows[-1]
    phases = defaultdict(list)
    fired_first_seen = {}
    health_drops = []
    movement = []
    for index, row in enumerate(rows):
        phases[row["phase"]].append(row["age"])
        for value in row["fired_ages"]:
            fired_first_seen.setdefault(value, row["age"])
        if index:
            prev = rows[index - 1]
            delta = math.dist(row["position"], prev["position"])
            if delta > 1e-5:
                movement.append((prev["age"], row["age"], delta))
            if row["host_health"] < prev["host_health"]:
                health_drops.append({"after_tick": prev["tick"], "through_tick": row["tick"],
                                     "amount": round(prev["host_health"] - row["host_health"], 6)})
    return {
        "skill": first["skill"], "start_tick": epoch,
        "first_last_age": [first["age"], last["age"]],
        "first_last_source_row": [first["index"], last["index"]],
        "phase_sample_ages": phases, "first_recorded_age_by_fired_marker": fired_first_seen,
        "root_motion_nonzero_intervals": movement,
        "sampled_root_path_distance": sum(x[2] for x in movement),
        "observed_host_health_drops_in_window": health_drops,
    }


def join_client_observation(root, role, rows):
    archive = root / role / "observed-native.json"
    obs = read(archive)
    actor = obs["actor"]
    assert actor["uuid"] == rows[0]["uuid"] and actor["entityId"] == rows[0]["entity_id"]
    related = [x for x in rows if (x["skill"], x["start"]) == (actor["skill"], actor["start"])]
    assert related
    nearest = min(related, key=lambda row: abs(obs["tick"] - row["tick"]))
    return {
        "observation": record(archive), "final_screenshot": record(root / role / "combat-final.png"),
        "qa_pass": record(root / role / "PASS.txt"),
        "observation_tick": obs["tick"], "body_uuid": actor["uuid"], "numeric_entity_id": actor["entityId"],
        "skill": actor["skill"], "start": actor["start"], "observation_age_since_start": obs["tick"] - actor["start"],
        "recorded_phase": actor["phase"], "nearest_server_record_index": nearest["index"],
        "nearest_server_tick": nearest["tick"], "position_delta_to_nearest_server_sample": math.dist(
            coordinates(actor), nearest["position"]),
        "scope": "Old QA records final renderer observation before final framebuffer capture. Screenshot has no separate tick or bone sample.",
    }


def archived_members(history, selection):
    found = {}
    for tree in history["trees"]:
        for item in tree["entries"]:
            path = item["path"]
            if not selection(path):
                continue
            member = Path(tree["runtime"]) / path
            assert member.is_relative_to(ROOT), member
            data = member.read_bytes() if member.is_file() else None
            if data is not None:
                assert sha(data) == item["sha256"], member
            found[path] = {"manifest_sha256": item["sha256"], "retained": record(member) if data is not None else None}
    return found


def read_run(archive, id_, qa, klass, pack):
    root = BASE / f"local-20261011-{archive}"
    manifest = root / "native-runtime-manifest.json"
    launch = root / "native-launch.json"
    config = read(launch)
    names = read(manifest)
    assert any(arg.endswith(f"={root.name}") for arg in config["jvmArgs"])
    data = root / "host/combat.json"
    entries = read(data)
    rows, epochs = [], defaultdict(list)
    for i, x in enumerate(entries["samples"]):
        actor = x["actor"]
        row = {"index": i, "tick": x["tick"], "uuid": actor["uuid"], "entity_id": actor["entityId"],
               "skill": actor["skill"], "start": actor["start"], "phase": actor["phase"], "fired_ages": fired(actor),
               "age": x["tick"] - actor["start"] if actor["skill"] else None,
               "stun_until": int(re.search(r"StunUntil:(-?\d+)L", actor["attack"])[1]),
               "position": coordinates(actor), "host_health": x["hostHealth"], "players": x["players"]}
        rows.append(row)
        if row["skill"]:
            epochs[row["start"]].append(row)
    assert len({(row["uuid"], row["entity_id"]) for row in rows}) == 1
    gap = Counter(b["tick"] - a["tick"] for a, b in zip(rows, rows[1:]))
    assert set(gap) == {4}
    classes = {f"com/dynasty/client/{qa}CombatClientQa.class", f"com/dynasty/blueprint/elite/{klass}.class",
               "com/dynasty/blueprint/combat/TimedAttack.class", "com/dynasty/client/BossEightArtBindings.class",
               "com/dynasty/client/BossFormsRenderer.class"}
    old = archived_members(names, lambda n: n in classes or (n.startswith("assets/dynasty/")
                           and (n.endswith(f"/{id_}.geo.json") or n.endswith(f"/{id_}.animation.json")
                                or n.endswith(f"/{id_}.png"))))
    body = {}
    for sub, suffix in (("geo", ".geo.json"), ("animations", ".animation.json"), ("textures/entity", ".png")):
        key = f"assets/dynasty/{sub}/boss_forms/{id_}{suffix}"
        digest = sha(pack.read(key))
        assert digest == record(ROOT / "src/main/resources" / key)["sha256"]
        body[key] = {"release_sha256": digest, "historical_exact_resource": old.get(key)}

    interruptions = []
    for before, after in zip(rows, rows[1:]):
        if before["skill"] and after["phase"] == "STUN" and not after["skill"]:
            interruptions.append({"attack_skill": before["skill"], "start": before["start"],
                                  "last_running_index": before["index"], "first_stun_index": after["index"],
                                  "last_running_tick": before["tick"], "first_stun_tick": after["tick"],
                                  "last_running_position": before["position"], "first_stun_position": after["position"],
                                  "saved_stun_expiry": after["stun_until"]})
    for index, event in enumerate(entries["events"]):
        if "actor" in event:
            assert event["actor"]["uuid"] == rows[0]["uuid"]
            event = entries["events"][index]
            event["at_source_index"] = index
    return rows, {
        "run": root.name, "registered_id": id_, "host_journal": record(data),
        "manifest": record(manifest), "launch_record": record(launch),
        "fixture_source": record(SOURCE / f"{qa}CombatClientQa.java"),
        "tick_spacing": gap, "recorded_samples": len(rows), "body_identity": rows[0]["uuid"],
        "events": entries["events"], "all_epochs": [describe_pose_window(k, v) for k, v in epochs.items()],
        "observed_attack_to_stun_brackets": interruptions,
        "final_observations": {role: join_client_observation(root, role, rows) for role in ("host", "peer")},
        "archived_members": old, "current_body": body,
    }


def main():
    output = []
    epochs = []
    with ZipFile(PACK) as outer:
        jar = outer.read("overrides/mods/dynasty-1.4.0.jar")
    with ZipFile(BytesIO(jar)) as pack:
        for archived, id_, fixture, body in RUNS:
            rows, item = read_run(archived, id_, fixture, body, pack)
            assert all(not v["historical_exact_resource"] for v in item["current_body"].values())
            epochs.append(item)
            for row in rows:
                x, y, z = row["position"]
                output.append({"id": id_, "source_index": row["index"], "tick": row["tick"], "uuid": row["uuid"],
                               "entity_id": row["entity_id"], "skill": row["skill"], "start": row["start"],
                               "age": row["age"], "phase": row["phase"], "fired": "/".join(map(str, row["fired_ages"])),
                               "x": x, "y": y, "z": z, "host_health": row["host_health"],
                               "stun_until": row["stun_until"], "players": row["players"]})

    timeline = HERE / "archive-server-samples.csv"
    with timeline.open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(output[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(output)
    doc = {"body_model_release": record(PACK), "release_core_sha256": sha(jar),
           "interpretation": "One server sample every 4 ticks, historical roots and same actor epochs. Fired is a scheduled marker, not proof of a particular damage or projectile. Actual host health deltas are interval observations.",
           "timeline": record(timeline), "source": record(Path(__file__)), "runs": epochs}
    (HERE / "archived-combat-body-timeline.json").write_text(json.dumps(doc, ensure_ascii=False, indent=2) + "\n")
    print(f"{len(output)} original samples, {len(epochs)} actors, "
          f"{sum(len(run['all_epochs']) for run in epochs)} recognized action epochs")


if __name__ == "__main__":
    main()
