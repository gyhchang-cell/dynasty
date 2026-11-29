"""Measure an already recorded T35 nine-carrier sequence without starting a client."""
import argparse
from copy import deepcopy
import itertools
import json
import math
from pathlib import Path
import re
from uuid import UUID

SLOTS = set(range(9))
ADJACENT = [(i, j) for i, j in itertools.combinations(sorted(SLOTS), 2)
            if abs(i // 3 - j // 3) + abs(i % 3 - j % 3) == 1]


def need(test, detail):
    if not test:
        raise ValueError(detail)


def delta(a, b):
    return (b - a + 180) % 360 - 180


def point(value):
    need(len(value) == 3 and all(math.isfinite(x) for x in value), "Invalid position")
    return value


def xz(a, b):
    return math.hypot(b[0] - a[0], b[2] - a[2])


def actors(frame):
    result = {row["slot"]: row for row in frame["actors"]}
    need(set(result) == SLOTS and len(frame["actors"]) == 9,
         "Expected all nine recorded slots in each world sample")
    return result


def angles(rows, old, new):
    return max(({"slot": slot, "value": abs(delta(rows[slot][old], rows[slot][new]))}
                for slot in rows), key=lambda m: m["value"])


def spacing(rows, pairs):
    records = []
    for a, b in pairs:
        p, q = rows[a], rows[b]
        distance = xz(p["position"], q["position"])
        records.append({"slots": [a, b], "center_distance_blocks": distance})
    return min(records, key=lambda item: item["center_distance_blocks"])


def check(data):
    need(re.fullmatch(r"[0-9a-f]{64}", data["core_sha256"]), "Invalid tested JAR hash")
    need(data["run_id"] and data["dimension"] and UUID(data["owner_uuid"]), "Missing deployment scope")
    source = data["deployment"]
    ids = {s: (UUID(row["paid_id"]), UUID(row["entity_uuid"]), row["generation"])
           for s, row in actors(source).items()}
    need(all(type(g) is int and g > 0 for _, _, g in ids.values())
         and len({p for p, _, _ in ids.values()}) == len({e for _, e, _ in ids.values()}) == 9,
         "Invalid deployment UUIDs or generation")
    cmd = data["command"]
    need(cmd["action"] == 12 and cmd["accepted"] is True, "Action 12 acceptance missing")
    need(cmd["revision_received"] == cmd["revision_before"], "Revision rejection cannot be a turn")
    need(math.isfinite(cmd["server_player_yaw"]) and math.isfinite(cmd["saved_yaw_before"])
         and abs(delta(cmd["saved_yaw_before"], cmd["server_player_yaw"])) > .01,
         "The captured command must actually change formation yaw")
    need(bool(cmd["receipt_marker"]), "Missing delivered command marker")
    need(source["formation"] == 0, "This capture is for the player-facing square formation")

    samples = {}
    for row in data["server_frames"]:
        tick = row["tick"]
        samples[tick] = actors(row)
        need(row["dimension"] == data["dimension"] and row["formation"] == 0, "Server scene changed")
        for i, a in samples[tick].items():
            need((UUID(a["paid_id"]), UUID(a["entity_uuid"]), a["generation"]) == ids[i],
                 f"Server slot {i} changed carrier")
            expected_yaw = cmd["server_player_yaw"] if row["after_command"] else cmd["saved_yaw_before"]
            need(math.isfinite(a["saved_yaw"]) and abs(delta(a["saved_yaw"], expected_yaw)) < .01,
                 f"Slot {i} saved yaw differs from the action")
            point(a["position"])
            point(a["resolved_slot"])
    ticks = list(samples)
    need(len(ticks) == len(data["server_frames"]) and len(ticks) >= 3
         and all(b == a + 1 for a, b in zip(ticks, ticks[1:])),
         "Server sequence has duplicate, missing, or reordered ticks")
    need(ticks[0] < cmd["server_tick"] < ticks[-1], "Need server context before and after command")
    markers = {row["marker"]: row for row in data["server_frames"]}
    receipt = markers.get(cmd["receipt_marker"])
    need(len(markers) == len(ticks) and receipt is not None and receipt["tick"] == cmd["server_tick"]
         and receipt["after_command"] is True and
         all(row["after_command"] == (row["tick"] >= cmd["server_tick"]) for row in markers.values()),
         "Command marker must identify the server sample taken after acceptance")
    settled = samples[ticks[-1]]
    after = [t for t in ticks if t >= cmd["server_tick"]]
    per_actor = {}
    for slot in sorted(SLOTS):
        errors = [(t, math.dist(samples[t][slot]["position"], samples[t][slot]["resolved_slot"])) for t in after]
        # 0.35 is the historical flat-platform measure. This is an observed
        # suffix within the supplied capture, never a guarantee after its end.
        last_above = max((t for t, err in errors if err > .35), default=after[0]-1)
        stays_through_end = last_above + 1 if last_above < after[-1] else None
        per_actor[slot] = {"first_server_tick_within_0_35": next((t for t, e in errors if e <= .35), None),
                           "first_server_tick_within_0_35_through_capture_end": stays_through_end,
                           "last_observed_error": errors[-1][1]}

    views = {}
    need(set(data["views"]) == {"host", "peer"}, "Both client views required")
    for side, view in data["views"].items():
        need(view["core_sha256"] == data["core_sha256"] and view["run_id"] == data["run_id"],
             "Wrong client capture provenance")
        numbers, trace = set(), []
        previous, phase_seen = None, False
        for f in view["frames"]:
            now = f["tick"] + f["partial"]
            need(f["frame_id"] and 0 <= f["partial"] <= 1 and f["frame_id"] not in numbers, "Duplicate or invalid client frame")
            need(f["dimension"] == data["dimension"] and f["delivered_marker"] in markers, "Wrong client world or marker")
            need(previous is None or now > previous["client_time"], "Client frames out of order")
            numbers.add(f["frame_id"])
            phase = markers[f["delivered_marker"]]["after_command"]
            phase_seen |= not phase
            need(previous is None or not previous["after_command"] or phase, "Client marker went backward")
            frame = actors(f)
            differences = []
            for slot, a in frame.items():
                need(UUID(a["entity_uuid"]) == ids[slot][1], f"{side}: wrong UUID at slot {slot}")
                point(a["position"])
                for k in ("old_body_yaw", "body_yaw", "render_body_yaw"):
                    need(math.isfinite(a[k]), f"Invalid {k}")
                expected = a["old_body_yaw"] + f["partial"] * delta(a["old_body_yaw"], a["body_yaw"])
                differences.append({"slot": slot, "value": abs(delta(expected, a["render_body_yaw"]))})
            row = {"frame_id": f["frame_id"], "client_time": now, "after_command": phase,
                   "adjacent_minimum": spacing(frame, ADJACENT),
                   "all_pair_minimum": spacing(frame, itertools.combinations(range(9), 2)),
                   "largest_tick_body_rotation_degrees": angles(frame, "old_body_yaw", "body_yaw"),
                   "largest_render_vs_short_arc_degrees": max(differences, key=lambda m: m["value"])}
            if previous is not None:
                last = actors(previous["source"])
                row["largest_between_recorded_frames_degrees"] = max(
                    ({"slot": i, "value": abs(delta(last[i]["render_body_yaw"], frame[i]["render_body_yaw"]))}
                     for i in sorted(SLOTS)), key=lambda m: m["value"])
                row["elapsed_client_ticks"] = now - previous["client_time"]
            trace.append(row)
            previous = {**row, "source": f}
        need(trace and phase_seen and trace[-1]["after_command"], f"{side}: missing pre or post command")
        need(view["frames"][-1]["delivered_marker"] == data["server_frames"][-1]["marker"],
             f"{side}: missing delivery of the final server marker")
        views[side] = trace
    return {"status": "RECORDED_TRACE_MEASUREMENTS", "server_tick_count": len(ticks),
            "command_server_tick": cmd["server_tick"], "per_actor_return_through_capture_end": per_actor,
            "server_spacing_at_last_tick": spacing(settled, ADJACENT),
            "views": views, "native_acceptance_asserted": False}


def self_test():
    sample = {"run_id": "synthetic", "core_sha256": "0"*64, "dimension": "minecraft:overworld",
              "owner_uuid": str(UUID(int=999)), "deployment": {"formation": 0, "actors": []},
              "command": {"action": 12, "accepted": True, "server_tick": 51, "revision_before": 7,
                          "revision_received": 7, "saved_yaw_before": 170, "server_player_yaw": -170,
                          "receipt_marker": "m51"}, "server_frames": [], "views": {}}
    for i in range(9):
        sample["deployment"]["actors"].append({"slot": i, "paid_id": str(UUID(int=i+1)),
                   "entity_uuid": str(UUID(int=101+i)), "generation": 1})
    for tick in range(50, 53):
        actors_by_tick = []
        for i, actor in enumerate(sample["deployment"]["actors"]):
            p = [2.5*(i%3), 64, 2.5*(i//3)]
            actors_by_tick.append({**actor, "position": p, "resolved_slot": p,
                                   "saved_yaw": 170 if tick == 50 else -170})
        sample["server_frames"].append({"tick": tick, "actors": actors_by_tick, "formation": 0,
            "dimension": sample["dimension"], "marker": f"m{tick}", "after_command": tick >= 51})
    for role, offset in (("host", 29), ("peer", 83)):
        frames = []
        for i, server in enumerate(sample["server_frames"]):
            pose = {0: (170, 170, 170), 1: (170, -170, 180), 2: (-170, -170, -170)}[i]
            frames.append({"frame_id": f"{role}-{i}", "tick": offset+i, "partial": .5,
                           "delivered_marker": server["marker"], "dimension": sample["dimension"],
                           "actors": [{**a, **dict(zip(
                               ("old_body_yaw", "body_yaw", "render_body_yaw"), pose))}
                                      for a in server["actors"]]})
        sample["views"][role] = {"core_sha256": sample["core_sha256"], "run_id": "synthetic", "frames": frames}
    r = check(sample)
    metric = r["views"]["host"][1]
    assert metric["largest_tick_body_rotation_degrees"]["value"] == 20
    assert metric["largest_render_vs_short_arc_degrees"]["value"] == 0
    assert metric["adjacent_minimum"]["center_distance_blocks"] == 2.5
    assert r["per_actor_return_through_capture_end"][0]["first_server_tick_within_0_35_through_capture_end"] == 51
    unfinished = deepcopy(sample)
    unfinished["server_frames"][-1]["actors"][0]["position"] = [1, 64, 0]
    u = check(unfinished)["per_actor_return_through_capture_end"][0]
    assert u["first_server_tick_within_0_35"] == 51 and u["first_server_tick_within_0_35_through_capture_end"] is None
    a = deepcopy(sample)
    a["views"]["host"]["frames"][1]["actors"][0]["render_body_yaw"] = 0
    bad = check(a)["views"]["host"][1]
    assert bad["largest_render_vs_short_arc_degrees"]["value"] == 180
    rejects = []
    for name, mutate in (
        ("missing_paid_actor", lambda d: d["views"]["peer"]["frames"][1]["actors"].pop()),
        ("wrong_deployment_generation", lambda d: d["server_frames"][1]["actors"][2].update(generation=2)),
        ("rejected_revision", lambda d: d["command"].update(revision_received=6)),
        ("lost_server_tick", lambda d: d["server_frames"].pop(1)),
        ("first_marker_reused", lambda d: d["server_frames"][1].update(marker="m50")),
    ):
        changed = deepcopy(sample)
        mutate(changed)
        try:
            check(changed)
        except ValueError as e:
            rejects.append({"test": name, "message": str(e)})
        else:
            raise AssertionError(f"Accepted {name}")
    return {"status": "SYNTHETIC_SELF_TEST_ONLY", "short_arc_degrees": 20,
            "wrong_interpolation_degrees": 180, "adjacency_blocks": 2.5,
            "transient_entry_not_treated_as_return": True, "rejected": rejects}


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("capture", type=Path, nargs="?")
    a = cli.parse_args()
    print(json.dumps(check(json.loads(a.capture.read_bytes())) if a.capture else self_test(), indent=2))
