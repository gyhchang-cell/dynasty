"""Check two-view markers for one T35 deployment of the same paid guards."""
import argparse
from copy import deepcopy
import json
import math
from pathlib import Path
import runpy
from uuid import UUID

PREVIOUS_CHECK = Path(__file__).resolve().parents[1] / "resume-20261126/check_t35_pose_pairs.py"
STAGES = (
    "baseline", "camera_only", "turn_committed", "blocked",
    "hurt_stationary", "front_resumes", "settled",
)


def require(condition, message):
    if not condition:
        raise ValueError(message)


def same_yaw(a, b):
    return abs((a - b + 180) % 360 - 180) < .01


def check(data):
    pairs = runpy.run_path(str(PREVIOUS_CHECK))["join_pose_pairs"](data)
    server = data["server_samples"]
    require(len(server) == len(STAGES), "Expected exactly seven picked checkpoints")
    require(tuple(row["stage"] for row in server) == STAGES, "Wrong checkpoint order")
    baseline = server[0]
    owner = UUID(baseline["owner_uuid"])
    formation = baseline["formation"]
    require(type(formation) is int and formation in range(5), "Invalid formation")
    def roster(row):
        return {
            a["slot"]: (UUID(a["paid_id"]), UUID(a["entity_uuid"]), a["generation"])
            for a in row["actors"]
        }

    original = roster(baseline)
    require({1, 7} <= original.keys(), "Missing front or rear comparison slot")
    for row in server:
        require(UUID(row["owner_uuid"]) == owner and row["dimension"] == baseline["dimension"],
                f"Owner or dimension changed at {row['stage']}")
        require(row["formation"] == formation and roster(row) == original,
                f"Formation or paid carrier changed at {row['stage']}")
        require(math.isfinite(row["view_yaw"]) and math.isfinite(row["saved_yaw"]),
                f"Missing view or saved yaw at {row['stage']}")
    ticks = [row["server_tick"] for row in server]
    require(all(a < b for a, b in zip(ticks, ticks[1:])), "Server checkpoints out of order")
    camera, turn = server[1:3]
    require(same_yaw(camera["saved_yaw"], baseline["saved_yaw"])
            and not same_yaw(camera["view_yaw"], baseline["view_yaw"]),
            "Camera-only checkpoint does not isolate camera change")
    require(turn.get("accepted_menu_action") == 12
            and not same_yaw(turn["saved_yaw"], camera["saved_yaw"])
            and same_yaw(turn["saved_yaw"], turn["view_yaw"]),
            "Missing accepted formation turn")
    require(all(same_yaw(row["saved_yaw"], turn["saved_yaw"]) for row in server[3:]),
            "Saved yaw changed again during return")
    for side in ("host", "peer"):
        order = [(p["views"][side]["client_tick"], p["views"][side]["partial_tick"]) for p in pairs]
        require(all(a < b for a, b in zip(order, order[1:])),
                f"{side}: checkpoints out of order")
        require(len({p["views"][side]["frame_id"] for p in pairs}) == len(pairs),
                f"{side}: same frame reused at multiple checkpoints")
    return pairs


def self_test():
    """Use synthetic metadata to regression-test rejection paths, with no native credit."""
    actors = [
        {"slot": s, "paid_id": str(UUID(int=s)), "entity_uuid": str(UUID(int=s + 9)), "generation": 1}
        for s in (1, 7)
    ]
    digest = "a" * 64
    server = [
        {"marker": f"s{i}", "stage": stage, "server_tick": 100 + i * 5,
         "dimension": "minecraft:overworld", "owner_uuid": str(UUID(int=820)), "formation": 0,
         "saved_yaw": -100 if i >= 2 else 170, "view_yaw": -100 if i >= 1 else 170,
         "accepted_menu_action": 12 if i == 2 else None, "actors": deepcopy(actors)}
        for i, stage in enumerate(STAGES)
    ]
    data = {"core_sha256": digest, "run_id": "synthetic", "server_samples": server, "client_views": {}}
    for side, offset in (("host", 55), ("peer", 125)):
        data["client_views"][side] = {
            "core_sha256": digest, "run_id": "synthetic",
            "frames": [
                {"delivered_marker": row["marker"], "dimension": row["dimension"],
                 "client_tick": offset + i, "partial_tick": .5, "frame_id": f"{side}-{i}",
                 "actors": [{"entity_uuid": a["entity_uuid"], "body_yaw": 0,
                             "walk_amount": 0, "position": [0, 62, 0]} for a in actors]}
                for i, row in enumerate(server)
            ],
        }
    require(len(check(data)) == 7, "Valid synthetic pair rejected")

    def reject(name, edit):
        broken = deepcopy(data)
        edit(broken)
        try:
            check(broken)
        except ValueError as error:
            return {"case": name, "rejected": True, "reason": str(error)}
        raise AssertionError(f"Accepted {name}")

    def patch_server(i, **changes):
        return lambda d: d["server_samples"][i].update(changes)

    def patch_actor(**changes):
        return lambda d: d["server_samples"][4]["actors"][0].update(changes)

    def patch_peer(**changes):
        return lambda d: d["client_views"]["peer"]["frames"][4].update(changes)

    cases = [
        reject("replacement_paid_id", patch_actor(paid_id=str(UUID(int=300)))),
        reject("redeployment_generation", patch_actor(generation=2)),
        reject("wrong_owner", patch_server(5, owner_uuid=str(UUID(int=8200)))),
        reject("switched_formation_mid_run", patch_server(5, formation=4)),
        reject("camera_wrote_saved_yaw", patch_server(1, saved_yaw=-100)),
        reject("turn_without_accepted_action", patch_server(2, accepted_menu_action=None)),
        reject("server_time_reversed", patch_server(4, server_tick=100)),
        reject("peer_reused_frame", patch_peer(frame_id="peer-3")),
        reject("peer_time_reversed", patch_peer(client_tick=125)),
    ]
    return {"status": "SYNTHETIC_SELF_TEST_ONLY", "accepted_markers": 7, "rejections": cases}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("observation_bundle", type=Path, nargs="?")
    args = parser.parse_args()
    result = ({"status": "CONTINUITY_METADATA_ONLY", "pairs": check(json.loads(args.observation_bundle.read_bytes()))}
              if args.observation_bundle else self_test())
    print(json.dumps(result, indent=2))
