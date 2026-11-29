"""Join normalized paid-guard observations by delivered marker, never by guessed frame time."""
import argparse
import json
import math
from pathlib import Path
from uuid import UUID


def valid_uuid(value):
    return str(UUID(value))


def join_pose_pairs(data):
    bundle = data["core_sha256"]
    if len(bundle) != 64 or any(c not in "0123456789abcdef" for c in bundle):
        raise ValueError("Invalid core SHA-256")
    server = data["server_samples"]
    views = data["client_views"]
    if not server or set(views) != {"host", "peer"}:
        raise ValueError("Expected server samples and both client views")
    keys = {}
    for row in server:
        key = row["marker"]
        if key in keys:
            raise ValueError(f"Duplicate server marker {key}")
        actors = {}
        slots = set()
        paid = set()
        for actor in row["actors"]:
            entity = valid_uuid(actor["entity_uuid"])
            identity = valid_uuid(actor["paid_id"])
            slot = actor["slot"]
            if entity in actors or identity in paid or slot in slots or actor["generation"] < 1:
                raise ValueError(f"Invalid roster sample {key}")
            actors[entity] = slot
            slots.add(slot)
            paid.add(identity)
        if not actors:
            raise ValueError(f"No paid actors at {key}")
        keys[key] = {**row, "actors": actors}

    paired = {key: {} for key in keys}
    for side, view in views.items():
        if view["core_sha256"] != bundle or view["run_id"] != data["run_id"]:
            raise ValueError(f"{side}: wrong run or JAR")
        for frame in view["frames"]:
            key = frame["delivered_marker"]
            target = keys.get(key)
            if target is None or side in paired[key] or frame["dimension"] != target["dimension"]:
                raise ValueError(f"{side}: wrong or duplicate frame for {key}")
            if not frame["frame_id"] or not 0 <= frame["partial_tick"] <= 1:
                raise ValueError(f"{side}: incomplete frame metadata for {key}")
            actors = [valid_uuid(actor["entity_uuid"]) for actor in frame["actors"]]
            if len(set(actors)) != len(actors) or set(actors) != set(target["actors"]):
                raise ValueError(f"{side}: rendered roster differs at {key}")
            for actor in frame["actors"]:
                if (not math.isfinite(actor["body_yaw"])
                        or not 0 <= actor["walk_amount"] <= 1
                        or len(actor["position"]) != 3 or not all(map(math.isfinite, actor["position"]))):
                    raise ValueError(f"{side}: invalid pose fields at {key}")
            paired[key][side] = {
                "frame_id": frame["frame_id"],
                "client_tick": frame["client_tick"],
                "partial_tick": frame["partial_tick"],
            }
    if any(set(value) != {"host", "peer"} for value in paired.values()):
        raise ValueError("Missing client frame for one or more markers")
    return [{"marker": key, "server_tick": keys[key]["server_tick"],
             "stage": keys[key]["stage"], "actors": len(keys[key]["actors"]), "views": pair}
            for key, pair in paired.items()]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("observation_bundle", type=Path)
    data = json.loads(parser.parse_args().observation_bundle.read_bytes())
    print(json.dumps({"status": "POSE_MARKERS_PAIRED_ONLY",
                      "run_id": data["run_id"], "pairs": join_pose_pairs(data)}, indent=2))


if __name__ == "__main__":
    main()
