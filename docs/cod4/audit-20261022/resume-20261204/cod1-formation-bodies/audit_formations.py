"""Offline COD1 cohort evidence, isolated original frames and authored support-grip test."""

from collections import Counter
import csv
import json
from pathlib import Path
import re
import sys
from zipfile import ZipFile

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "resume-20261203/cod1-marsh-procession-body"))
from evidence import ARCHIVE, REBUILD, RELEASE, RESOURCES, ROOT, bones, digest, read, reference
from poses import Box, Pose

SHIELD, BOW, SPEAR, PRIEST, SCOUT, POWDER, FLAG = (
    "ludun_jiashi", "liannu_zhenzu", "juma_changqiangbing", "fufa_jijiu",
    "tiesuo_chihou", "kuijun_sishi", "zhenwang_zhangqiguan",
)
MILITARY = {SHIELD: 1, BOW: 2, SPEAR: 1}
RAID = {PRIEST: 1, SCOUT: 2, POWDER: 3}
FRAMES = {
    SHIELD: ("shield-details3", (4, 5, 7, 9, 10, 11)),
    BOW: ("army-details2", (40, 41, 42, 43, 44, 45, 46)),
    SPEAR: ("army-details2", (4, 5, 6, 7, 8, 9, 10)),
    PRIEST: ("beasts-priest2", (40, 41, 43, 44, 45, 46)),
    SCOUT: ("shield-skull1", (40, 41, 43, 44, 45, 46)),
    POWDER: ("army-details2", (16, 17, 18, 19, 20, 21, 22)),
    FLAG: ("spirits-procession1", (40, 41, 42, 43, 44, 45, 46)),
}
DUAL_RUNS = {
    "local-20261010-first-four-network": {8: SHIELD, 9: PRIEST},
    "local-20261010-army-network": {8: SPEAR, 9: SPEAR, 10: BOW, 11: BOW,
                                     12: SCOUT, 13: SCOUT, 14: SCOUT, 17: FLAG},
}
MOUNTS = {
    SHIELD: ("shield", "shield_grip", "mace", "right_grip", "left_shoulder_rail"),
    BOW: ("crossbow", "crossbow_lever", "crossbow_tongue", "left_grip", "right_grip"),
    SPEAR: ("spear", "spear_0", "spear_1", "spear_2", "left_grip", "right_grip"),
    PRIEST: ("staff", "right_grip", "talisman_tip_0", "right_sleeve_outer_tip", "body_right_grip"),
    SCOUT: ("left_grip", "right_grip", "right_chain_7", "left_chain_7", "right_claw", "left_claw"),
    POWDER: ("left_broken_dao", "right_broken_dao", "left_fuse_tip", "right_fuse_tip"),
    FLAG: ("flagstaff", "right_grip", "left_grip", "flag_cloth_3"),
}


def asset_paths(actor):
    return (f"assets/dynasty/geo/blueprint/{actor}.geo.json",
            f"assets/dynasty/animations/blueprint/{actor}.animation.json")


def manifest(path):
    data = read(path)
    trees = data if isinstance(data, list) else data["trees"]
    return {entry["path"]: entry["sha256"] for tree in trees
            for entry in tree.get("entries", tree.get("files", []))}


def bind(path, actor, content):
    frozen = manifest(path)
    return {name: {"archived": frozen.get(name), "release": digest(content[name]),
                   "match": frozen.get(name) == digest(content[name])}
            for name in asset_paths(actor)}


def chain(rig, name):
    path = []
    while name:
        path.append(name)
        name = rig[name].get("parent")
    return list(reversed(path))


def isolated_frames(content):
    rows = {}
    for actor, (run, stages) in FRAMES.items():
        base = ROOT / "docs/art/cod2-voxel-v1/native" / run
        manifest_path = base / "runtime-manifest.json"
        sample_path = base / "samples.json"
        hashes = bind(manifest_path, actor, content)
        assert all(entry["match"] for entry in hashes.values())
        captures = []
        for index, row in enumerate(read(sample_path), 1):
            if row.get("id") != actor or row["stage"] not in stages:
                continue
            frame = base / f"{row['stage']:02d}-{actor}-{row['view']}.png"
            assert frame.is_file(), frame
            captures.append({"sample_array_index_one_based": index, **row, "original": reference(frame)})
        repeated = [uuid for uuid, total in Counter(row["uuid"] for row in captures).items() if total > 1]
        rows[actor] = {"manifest": reference(manifest_path), "sample": reference(sample_path),
                       "body_and_clip": hashes, "captured": captures,
                       "same_actor_represented_in_multiple_captures": repeated}
    return rows


def dual_secondary_motion(content):
    rows = {}
    line_pattern = re.compile(r"^(\S+) entity=(\w+) uuid=([\w-]+) skill=(\d+) phase=(\w+) start=(-?\d+) clientTime=(\d+) actionAge=([\d.]+)$")
    for run, stages in DUAL_RUNS.items():
        base = ARCHIVE / run
        manifest_path = base / "artifact-manifest.json"
        roles = {}
        for role in ("host", "peer"):
            source = base / role / "observations.txt"
            log = source.read_text().splitlines()
            records = {}
            for index, line in enumerate(log, 1):
                found = line_pattern.fullmatch(line)
                if found:
                    records[(found[3], int(found[7]))] = (index, found)
            roles[role] = {}
            for stage, actor in stages.items():
                motion = base / role / f"{stage:02d}-secondary-motion.jsonl"
                samples = [json.loads(line) for line in motion.read_text().splitlines()]
                last = samples[-1]
                line, found = records[(last["uuid"], last["clientTick"])]
                assert found[2] == actor
                assert found[4] == str(last["skill"]) and found[6] == str(last["start"])
                assert len({row["uuid"] for row in samples}) == 1
                frame = base / role / f"{stage:02d}-{found[1]}.png"
                roles[role][stage] = {
                    "actor": actor, "uuid": last["uuid"], "skill": last["skill"],
                    "start": last["start"], "client_tick_first": samples[0]["clientTick"],
                    "client_tick_capture_line": last["clientTick"], "action_age": float(found[8]),
                    "records": len(samples), "observed_body_log_line": line,
                    "followed_body_line": next(i for i in range(line + 1, min(line + 8, len(log)))
                                               if log[i-1].startswith("Rendered " + actor)),
                    "screenshot": reference(frame), "secondary_trace": reference(motion),
                    "secondary_channel_names": sorted(set(last) -
                        {"run", "role", "uuid", "stage", "skill", "start", "clientTick"}),
                }
        compare = {}
        for stage in stages:
            host, peer = (roles[x][stage] for x in ("host", "peer"))
            assert (host["uuid"], host["skill"], host["start"]) == (peer["uuid"], peer["skill"], peer["start"])
            compare[stage] = {"uuid_on_both": host["uuid"], "capture_offset_peer_minus_host_ticks":
                              peer["client_tick_capture_line"] - host["client_tick_capture_line"]}
        rows[run] = {"manifest": reference(manifest_path), "assets": {actor: bind(manifest_path, actor, content)
                      for actor in set(stages.values())}, "observations": {role: reference(base / role / "observations.txt")
                      for role in roles}, "roles": roles, "comparisons": compare}
    return rows


def cohort_receipt(content):
    assault = ARCHIVE / "local-20261010-assault-combat3"
    reconnect = ARCHIVE / "local-20261010-combat-rejoin2"
    save = ARCHIVE / "local-20261010-fuse-checkpoint3/host"
    resume = ARCHIVE / "local-20261010-fuse-checkpoint3-resume"
    assault_path = assault / "host/world-encounter.json"
    capture = read(assault_path)
    active = read(assault / "host/world-active-combat.json")
    assert capture["counts"] == {**RAID, FLAG: 1}
    stage = read(assault / "coord/stage.json")
    assert {(v["uuid"], v["skill"], v["start"]) for v in stage["mobs"]} == {
        (v["uuid"], v["skill"], v["start"]) for v in active["actors"]} == {
        (v["uuid"], v["skill"], v["start"]) for v in capture["mobs"]}
    before = read(reconnect / "peer/rejoin-before.json")
    after = read(reconnect / "peer/rejoin.json")
    reload_host = read(reconnect / "host/resource-reload.json")
    initial = read(reconnect / "host/world-initial-cohort.json")
    final = read(reconnect / "host/world-final-ledger.json")
    surviving = {row["uuid"] for row in after["serverSample"]["mobs"]}
    assert surviving | {row["uuid"] for row in final["deaths"]} == {row["uuid"] for row in initial["mobs"]}
    assert surviving <= {row["uuid"] for row in before["serverSample"]["mobs"]}
    assert before["serverSample"] == reload_host["serverSample"]
    coord = reconnect / "coord/peer-session-events.jsonl"
    marker = read(save / "fuse-checkpoint-request.json")
    restart = read(resume / "host/fuse-restart.json")
    fuse_source = resume / "host/world-fuse-events.json"
    events = read(fuse_source)
    assert marker["uuid"] == restart["uuid"]
    assert events[:len(restart["events"])] == restart["events"]
    head = read(resume / "host/world-final-ledger.json")
    target = marker["uuid"]
    captured_stages = {"reset": 805, "premature_fuse": 863, "premature_cancel": 878,
                       "second_fuse": 953, "last_preblast": 972}
    selected = {key: next({"array_index_one_based": i, **v} for i, v in enumerate(events, 1)
                          if v["uuid"] == target and v["tick"] == tick)
                for key, tick in captured_stages.items()}
    actual_death = next(row for row in head["deaths"] if row["uuid"] == target)
    final_rows = {}
    for death in head["deaths"]:
        prior = [(i, v) for i, v in enumerate(events, 1) if v["uuid"] == death["uuid"]]
        if prior:
            i, row = prior[-1]
            final_rows[death["uuid"]] = {"event_index": i, "last_counter_sample": row, "death": death}
    assert actual_death["serverTick"] == selected["last_preblast"]["tick"] + 1
    assert selected["reset"]["nearTicks"] == selected["premature_cancel"]["nearTicks"] == 0
    assert selected["second_fuse"]["nearTicks"] == 40 and selected["last_preblast"]["nearTicks"] == 59

    inspected = {}
    for project in (ARCHIVE, ROOT / "build/blueprint-client"):
        paths = sorted(project.rglob("world-encounter.json") if project == ARCHIVE
                       else project.glob("*/host/world-encounter.json"))
        for path in paths:
            entry = read(path)
            if "counts" in entry and "mobs" in entry:
                inspected[str(path.relative_to(ROOT))] = entry["counts"]
    assert all(counts != MILITARY for counts in inspected.values())
    return {
        "script": reference(ROOT / "tools/blueprint/qa-src/com/dynasty/client/BlueprintClientQa.java"),
        "roster_counts": {"military": MILITARY, "minimum_raid": RAID, "spawned_raid": capture["counts"]},
        "encounter_census": inspected,
        "assault_game_tick_and_same_roster": {"server_active": active, "capture_cohort": capture,
            "published_stage": stage, "original_sha": reference(assault_path),
            "lookout_png": reference(assault / "host/00-battlefield-encounter.png"),
            "screenshot_source_excludes_camera_projection_and_exact_client_tick": True},
        "same_entities_after_real_rejoin": {"initial": initial, "host_reload": reload_host, "before": before,
            "after": after, "deaths": final["deaths"], "tcp_event_source": reference(coord),
            "tcp_events": [json.loads(x) for x in coord.read_text().splitlines()],
            "lifecycle_originals": [reference(reconnect / name) for name in (
                "host/world-initial-cohort.json", "host/resource-reload.json", "peer/rejoin-before.json",
                "peer/rejoin.json", "host/world-final-ledger.json", "peer/world-encounter.json",
                "host/world-encounter.json", "coord/battlefield-window.json")],
            "final_pngs": {role: reference(reconnect / role / "00-battlefield-encounter.png")
                           for role in ("host", "peer")}},
        "one_uuid_fuse": {"checkpoint": marker, "selected_server_rows": selected,
            "death": actual_death, "trace_rows": len(events), "already_in_restart_receipt": len(restart["events"]),
            "all_powder_final_counter_rows": final_rows,
            "post_blast_counterexample": read(resume / "host/fuse-resume-live.json"),
            "raw": [reference(p) for p in (save / "fuse-checkpoint-request.json", fuse_source,
                                           resume / "host/world-final-ledger.json", resume / "host/fuse-resume-live.json")],
            "post_blast_png": reference(resume / "host/00-battlefield-encounter.png")},
        "archived_combat_assets": {base.name: {"manifest": reference(base / "native-runtime-manifest.json"),
            "assets": {actor: bind(base / "native-runtime-manifest.json", actor, content)
                       for actor in {**RAID, FLAG: 1}}}
            for base in (assault, reconnect, resume)},
    }


def held_support(content):
    """Separate following the hand target from its fit to the actual equipment."""
    output = {}
    with (HERE / "support-grip-samples.csv").open("w", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(("actor", "clip", "tick", "tracked_target_error_px", "grip_to_shaft_axis_px",
                         "grip_to_handle_signed_sat_px", "right_grip_to_handle_signed_sat_px",
                         "arm_reach_margin_for_projected_target_px"))
        for actor, equipment in ((SPEAR, "spear"), (BOW, "crossbow")):
            rig = bones(content[asset_paths(actor)[0]])
            clips = json.loads(content[asset_paths(actor)[1]])["animations"]
            rest = Pose(rig, {}, 0)
            initial_delta = rest.pivot("left_grip") - rest.pivot(equipment)
            fixed_rest_offset = rest.matrices[equipment][:3, :3].T @ initial_delta
            recorded = []
            option_offsets = (-4, -3.5, -3.25, float(fixed_rest_offset[1]), 3.1, 3.25, 3.5)
            options = {s: {"minimum_reach_margin": (float("inf"), None, None),
                           "minimum_inter_hand_gap": float("inf")} for s in option_offsets}
            for key, clip in clips.items():
                for step in range(round(clip["animation_length"] * 40) + 1):
                    tick = step / 2
                    pose = Pose(rig, clip["bones"], tick)
                    origin = pose.pivot(equipment)
                    basis = pose.matrices[equipment][:3, :3]
                    grip = pose.pivot("left_grip")
                    follow_error = np.linalg.norm(grip - (origin + basis @ fixed_rest_offset))
                    if actor == SPEAR:
                        parts = sum((pose.parts[f"spear_{index}"][:1] for index in range(3)), [])
                        axis = basis[:, 1]
                        projected = origin + axis * np.dot(grip - origin, axis)
                        miss = np.linalg.norm(grip - projected)
                        shoulder, elbow, hand = (pose.pivot("left_" + part) for part in ("shoulder", "elbow", "hand"))
                        length = np.linalg.norm(elbow - shoulder) + np.linalg.norm(hand - elbow)
                        remaining = length - np.linalg.norm(projected - shoulder)
                        left_handle = right_handle = parts
                        for offset, result in options.items():
                            target = origin + axis * offset
                            reach = float(length - np.linalg.norm(target - shoulder))
                            result["minimum_reach_margin"] = min(result["minimum_reach_margin"],
                                (reach, key.rsplit(".", 1)[-1], tick))
                            moved = [Box(box.vertices + target - grip) for box in pose.parts["left_grip"]]
                            gap = pose.gap(moved, pose.parts["right_grip"])
                            result["minimum_inter_hand_gap"] = min(result["minimum_inter_hand_gap"], gap)
                    else:
                        left_handle = [pose.parts[equipment][5]]
                        right_handle = [pose.parts[equipment][4]]
                        miss = np.linalg.norm(grip - left_handle[0].center)
                        remaining = None
                    row = (actor, key.rsplit(".", 1)[-1], tick, follow_error, miss,
                           pose.gap(left_handle, pose.parts["left_grip"]),
                           pose.gap(right_handle, pose.parts["right_grip"]), remaining)
                    writer.writerow([round(float(v), 8) if isinstance(v, (float, np.floating)) else v for v in row])
                    if row[1] in ("brace", "attack", "idle", "roll") and tick in (0, 5, 8, 12, 14, 18, 22, 33, 48):
                        recorded.append([float(v) if isinstance(v, np.floating) else v for v in row])
            assert all(row[3] < 1e-5 for row in recorded)
            if actor == SPEAR:
                assert all(row[4] > 4 and row[5] > 1.3 and row[7] > 1 for row in recorded)
            else:
                assert all(row[4] < 1e-5 and row[5] < .07 for row in recorded)
            output[actor] = {"rest_offset_at_weapon_basis_in_pixels": fixed_rest_offset.tolist(),
                             "sample_rows_same_column_order_as_csv": recorded}
            if actor == SPEAR:
                assert options[-3.5]["minimum_reach_margin"][0] > .58
                assert options[-3.5]["minimum_inter_hand_gap"] > .41
                assert options[3.25]["minimum_reach_margin"][0] < 0
                output[actor]["target_candidates_on_shaft_axis_not_reauthored"] = options
                output[actor]["model_input"] = reference(ROOT / "tools/art/cod2-voxel/armies_tree.py")
                baseline_geo = ROOT / "docs/art/cod2-voxel-v1/source" / actor / "original.geo.json"
                old_rig = Pose(bones(baseline_geo.read_bytes()), {}, 0)
                direction = old_rig.matrices[equipment][:3, :3]
                offset = direction.T @ (old_rig.pivot("left_grip") - old_rig.pivot(equipment))
                assert np.linalg.norm(offset[[0, 2]]) > 9
                output[actor]["pre_polish_geometry_rest_control"] = {
                    "original": reference(baseline_geo), "same_axes_offset_px": offset.tolist(),
                    "archived_left_grip_center_to_shaft_axis_px": float(np.linalg.norm(offset[[0, 2]])),
                }
    return output


def server_controls():
    paths = {
        "military_roster_and_pair_volley": ROOT / "src/main/java/com/dynasty/blueprint/ArmyGameTests.java",
        "shield_sidestep_and_raid_priest": ROOT / "src/main/java/com/dynasty/blueprint/BlueprintAutonomyGameTests.java",
        "formation_body_selection": ROOT / "src/main/java/com/dynasty/blueprint/TemplateMob.java",
        "formation_slots": ROOT / "src/main/java/com/dynasty/blueprint/ArmyBehaviors.java",
    }
    return {scope: reference(path) for scope, path in paths.items()}


def main():
    distribution = ROOT / "build/libs/dynasty-1.4.0.jar"
    mrpack = ROOT / "dist/dynasty-1.4.0-modrinth.mrpack"
    pack_receipt = HERE.parents[1] / "resume-20261202/t35-t36-visual-clearance/bound-package-members.json"
    embedded = read(pack_receipt)["release_and_candidate"]["local_release"]
    assert reference(mrpack) == embedded["archive"]
    assert reference(distribution)["sha256"] == embedded["embedded_jar"]["sha256"]
    with ZipFile(RELEASE) as archive, ZipFile(REBUILD) as compiled, ZipFile(distribution) as packed:
        actors = tuple(FRAMES)
        content = {name: archive.read(name) for actor in actors for name in asset_paths(actor)}
        release_members = {}
        for name, payload in content.items():
            assert payload == compiled.read(name) == packed.read(name) == (RESOURCES / name).read_bytes()
            release_members[name] = digest(payload)
        mounts = {actor: {name: chain(bones(content[asset_paths(actor)[0]]), name)
                          for name in MOUNTS[actor]} for actor in actors}
    output = {"released_input": reference(RELEASE), "offline_rebuild": reference(REBUILD),
              "distribution_input": reference(distribution), "distribution_mrpack_receipt": reference(pack_receipt),
              "distribution_mrpack": embedded["archive"],
              "source_and_three_jar_carriers_same_members": release_members, "mount_chains": mounts,
              "cohorts": cohort_receipt(content), "isolated_originals": isolated_frames(content),
              "historical_secondary_motion": dual_secondary_motion(content),
              "authored_support_grip": held_support(content),
              "server_controls": server_controls(),
              "scope": "Original screen files and server/client logs, plus separate local pose simulation. No game starts."}
    (HERE / "evidence.json").write_text(json.dumps(output, indent=2, sort_keys=True, ensure_ascii=False) + "\n")


if __name__ == "__main__":
    main()
