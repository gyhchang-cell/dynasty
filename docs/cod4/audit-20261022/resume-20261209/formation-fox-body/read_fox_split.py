"""Bind the historical split event chain and test present-day body overlap offline."""

import json
import math
import re
from uuid import UUID
from zipfile import ZipFile

import numpy as np

from read_formation_feet import HERE, ROOT, REBUILD, RELEASE, digest, read, reference
from evidence import bones, lookup
from poses import Box, Pose, box_gap


ARCHIVES = ROOT / "docs/blueprint-cod1/ingame"
COMBAT = ARCHIVES / "local-20261011-fox-combat-solo50"
RESUME = ARCHIVES / "local-20261011-fox-combat-solo50-resume"
NETWORK = ARCHIVES / "local-20261011-fox-poses-network48"
ACTOR_CLASS = "com/dynasty/blueprint/elite/FoxMatron.class"
ID = "baimian_huxiangu"
ASSETS = {
    "geometry": f"assets/dynasty/geo/boss_forms/{ID}.geo.json",
    "animation": f"assets/dynasty/animations/boss_forms/{ID}.animation.json",
}
PHASE_TICKS = (0, 4, 5, 5.5, 6, 6.5, 7, 9, 10, 12, 18, 24, 30, 31)
BODY = ("fox_body", "fox_neck", "fox_head", "forehead_knot")


def vector(value):
    return [float(v.strip().removesuffix("d")) for v in value.strip("()[]").split(",")]


def actor_sample(tick, actor):
    start = int(re.search(r"\bStarted:(\d+)L", actor["attack"])[1])
    fired = re.search(r"\bFired:\[I;([^\]]*)\]", actor["attack"])[1]
    return {
        "tick": tick, "started": start, "age": tick - start,
        "uuid": actor["uuid"], "runtime_id": actor["entityId"], "site": actor["site"],
        "skill": actor["skill"], "root_xyz_blocks": vector(actor["position"]),
        "consumed_frames": list(map(int, fired.split(","))) if fired else [],
    }


def clone_sample(raw):
    nbt = raw["nbt"]
    owner = re.search(r"\bFoxOwner:\[I;([^\]]+)\]", nbt)[1]
    owner_hex = "".join(f"{int(value) & 0xffffffff:08x}" for value in owner.split(","))
    assert "FoxDecoy:1b" in nbt and "NoAI:1b" in nbt and "Health:1.0f" in nbt
    return {
        "uuid": raw["uuid"], "owner_uuid": str(UUID(hex=owner_hex)),
        "root_xyz_blocks": vector(re.search(r"\bPos:(\[[^\]]+\])", nbt)[1]),
        "expires": int(re.search(r"\bFoxExpires:(\d+)L", nbt)[1]),
    }


def history():
    combat, checkpoint, observed = (read(COMBAT / "host" / f"{name}.json")
                                    for name in ("combat", "checkpoint", "observed-native"))
    first, restart = (read(RESUME / "host" / f"{name}.json")
                      for name in ("first-native-tick", "restart"))
    sources = [(COMBAT, "host", n + ".json") for n in ("combat", "checkpoint", "observed-native")]
    sources += [(RESUME, "host", n + ".json") for n in ("first-native-tick", "restart")]
    grouped = {entry["tick"]: entry for entry in combat["samples"]}
    hits = [event for event in combat["events"] if event["event"] == "actual_bronze_heavy_hit"]
    consumed_clip = [grouped[333], grouped[337], checkpoint]
    reload_event = next(event for event in combat["events"] if event["event"] == "actual_resource_reload")
    records = sorted([*hits, *consumed_clip, observed, reload_event, first], key=lambda r: r["tick"])
    actor_rows = [actor_sample(row["tick"], row["actor"]) for row in records]
    assert {row["uuid"] for row in actor_rows} == {hits[0]["actor"]["uuid"]}
    assert {row["site"] for row in actor_rows} == {"dynasty:herbal_retreat@0"}
    assert all(row["skill"] == 353 for row in actor_rows)
    assert [r["consumed_frames"] for r in actor_rows] == [[], [], [6], [6], [], [], [6], [6]]
    assert first["actor"]["attack"] == checkpoint["actor"]["attack"]
    assert first["actor"]["position"] == checkpoint["actor"]["position"]
    earlier, later = [[clone_sample(raw) for raw in entry["summons"]]
                      for entry in consumed_clip[1:]]
    assert len(earlier) == 1 and len(later) == 2

    after_exit = []
    for entry in restart["samples"]:
        restored = [clone_sample(raw) for raw in entry["summons"]]
        assert sorted(restored, key=lambda c: c["uuid"]) in (sorted(later, key=lambda c: c["uuid"]), [])
        after_exit.append({"tick": entry["tick"], "decoy_uuids": sorted(c["uuid"] for c in restored)})
    last_with = max(row["tick"] for row in after_exit if row["decoy_uuids"])
    first_without = min(row["tick"] for row in after_exit if not row["decoy_uuids"])
    assert all(last_with < c["expires"] <= first_without for c in later)
    for row, clones in zip((actor_rows[2], actor_rows[6]), (earlier, later), strict=True):
        for clone in clones:
            assert clone["owner_uuid"] == row["uuid"] and clone["expires"] == row["started"] + 126
            clone["relative_xyz_blocks"] = [b - a for a, b in zip(row["root_xyz_blocks"],
                                                                   clone["root_xyz_blocks"])]
        row["decoys"] = clones
    for origin, destination in ((actor_rows[0], actor_rows[2]), (actor_rows[4], actor_rows[6])):
        destination["root_displacement_from_hit_blocks"] = [
            b - a for a, b in zip(origin["root_xyz_blocks"], destination["root_xyz_blocks"])
        ]
    old_bindings = {}
    for run in (COMBAT, RESUME, NETWORK):
        manifest = run / "native-runtime-manifest.json"
        stored = lookup(manifest)
        stale = {name: path.replace("boss_forms", "blueprint/elite") for name, path in ASSETS.items()}
        assert not set(stored).intersection(ASSETS.values())
        old_bindings[run.name] = {"manifest": reference(manifest), "entity_class": stored[ACTOR_CLASS],
                                 "old_body_members": {path: stored[path] for path in stale.values()}}
    photos = []
    for stage, title in ((9, "tell"), (10, "release")):
        pair = []
        for side in ("host", "peer"):
            folder = NETWORK / side
            state = folder / f"{stage:02d}-state.json"
            picture = folder / f"{stage:02d}-foxMatron-split-{title}.png"
            data = read(state)
            assert data["skill"] == 353 and data["clip"].endswith(".split")
            pair.append({**data, "age": data["clientTime"] - data["start"],
                         "state": reference(state), "image": reference(picture)})
        assert pair[0]["entityUUID"] == pair[1]["entityUUID"] and pair[0]["age"] == pair[1]["age"]
        photos.append(pair)
    assert photos[0][0]["entityUUID"] != photos[1][0]["entityUUID"]
    result = {
        "same_fox_state_chain": actor_rows, "hit_damage": [event["acceptedDamage"] for event in hits],
        "resumed_samples": after_exit, "expiry_bracket": [last_with, first_without],
        "historical_body_bindings": old_bindings, "two_view_independent_stage_photos": photos,
        "state_sources": [reference(folder / side / name) for folder, side, name in sources],
        "state_source_limit": "The old client observation logs server actor state. It records no current body joints.",
    }
    return result, earlier, later


def closest_pair(real, decoy, names_a, names_b, offset):
    first = [(f"{name}:{i}", box) for name in names_a for i, box in enumerate(real.parts[name])]
    second = [(f"{name}:{i}", Box(box.vertices + offset))
              for name in names_b for i, box in enumerate(decoy.parts[name])]
    gap, a, b = min((box_gap(aa, bb), a, b) for a, aa in first for b, bb in second)
    return {"separating_axis_gap_blocks": round(gap / 16, 6), "real_cube": a, "decoy_cube": b}


def current_body(earlier, later):
    classes = (ACTOR_CLASS, "com/dynasty/client/BossFormsRenderer$Elite.class",
               "com/dynasty/client/BossFormsRenderer$Model.class", "com/dynasty/client/BossEightArtBindings.class")
    jars = (RELEASE, REBUILD, ROOT / "build/libs/dynasty-1.4.0.jar")
    proof, payloads = {}, {}
    for jar in jars:
        with ZipFile(jar) as pack:
            found = {path: pack.read(path) for path in (*ASSETS.values(), *classes)}
            assert not payloads or payloads == found, jar
            payloads = found
            proof[str(jar.relative_to(ROOT))] = {path: digest(data) for path, data in found.items()}
    for path in ASSETS.values():
        assert payloads[path] == (ROOT / "src/main/resources" / path).read_bytes()
    rig = bones(payloads[ASSETS["geometry"]])
    anim = json.loads(payloads[ASSETS["animation"]])["animations"]
    split, idle = (anim[f"animation.{ID}.{name}"] for name in ("split", "idle"))
    assert math.isclose(split["animation_length"] * 20, 31)
    soles = [n for n in rig if n.endswith("_sole")]
    tail = [n for n in rig if n.startswith("tail_")]
    assert len(soles) == 4 and not set(soles) & set(split["bones"]) and len(tail) == 9
    assert set(split["bones"]) == {"fox_neck", *[n for n in tail if not n.endswith("_tip")]}
    idle_poses = {age: Pose(rig, idle["bones"], age) for age in (0, 20, 40, 60)}
    rest = idle_poses[0]
    geometry_rows, overlap = [], []
    offsets = {
        "clear_near_side_positive_model_x": [.5, 0, 0],
        "clear_near_side_negative_model_x": [-.5, 0, 0],
        "observed_first_split_relative": earlier[0]["relative_xyz_blocks"],
        "observed_second_split_near_relative": min(later, key=lambda r: abs(r["relative_xyz_blocks"][0]))["relative_xyz_blocks"],
        "observed_second_split_far_relative": max(later, key=lambda r: abs(r["relative_xyz_blocks"][0]))["relative_xyz_blocks"],
        "six_block_spacing": [-6, 0, 0],
        "twelve_block_negative_control": [-12, 0, 0],
    }
    for tick in PHASE_TICKS:
        pose = Pose(rig, split["bones"], tick)
        actual_y = [float(pose.points([name])[:, 1].min()) for name in soles]
        assert np.allclose(actual_y, [rest.points([name])[:, 1].min() for name in soles])
        geometry_rows.append({
            "skill_age": tick, "head_pivot_xyz_model_pixels": pose.pivot("fox_head").tolist(),
            "soles_min_y_model_pixels": actual_y,
            "tail_envelope_x_blocks": (pose.points(tail)[:, 0].min() / 16, pose.points(tail)[:, 0].max() / 16),
        })
        if tick not in (5.5, 6, 6.5, 9, 10, 24, 31):
            continue
        for case, delta in offsets.items():
            for idle_age, clone in idle_poses.items():
                # Apply the measured lateral spacings in the model basis.
                # Idle phase is an independent sample, not a reconstructed client clock.
                offset = 16 * np.array(delta)
                overlap.append({
                    "skill_age": tick, "decoy_idle_age": idle_age, "root_offset": case,
                    "body_to_body": closest_pair(pose, clone, BODY, BODY, offset),
                    "tail_to_tail": closest_pair(pose, clone, tail, tail, offset),
                })
    control = [r for r in overlap if r["root_offset"] == "twelve_block_negative_control"]
    assert all(r[group]["separating_axis_gap_blocks"] > 0 for r in control for group in ("body_to_body", "tail_to_tail"))
    evidence = ROOT / "src/main/java/com/dynasty"
    return {
        "matching_members_per_jar": proof, "geometry_bone_count": len(rig), "soles_order": soles,
        "phase_rows": geometry_rows, "offsets_blocks": offsets, "overlap_rows": overlap,
        "current_binding_sources": [reference(evidence / name) for name in (
            "blueprint/elite/FoxMatron.java", "client/BossEightArtBindings.java", "client/BossFormsRenderer.java")],
        "overlap_limit": "Signed SAT scores for visible cuboids in a same-facing setup. Negative means overlap on all tested axes, not world collision, penetration depth, or frame visibility.",
    }


def main():
    historical, earlier, later = history()
    data = {"original_state_and_images": historical, "current_offline_body": current_body(earlier, later)}
    (HERE / "t36-fox-split.json").write_text(json.dumps(data, indent=2, sort_keys=True) + "\n")


if __name__ == "__main__":
    main()
