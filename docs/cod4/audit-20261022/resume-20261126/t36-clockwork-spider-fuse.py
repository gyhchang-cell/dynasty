"""Inspect the actual renderer-bound clockwork spider fuse assets and old native frames."""
import hashlib
import json
from pathlib import Path
import sys
from zipfile import ZipFile

import numpy as np

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT / "tools/art/boss-forms"))
from ground import matrices, r

ACTOR = "yanshi_clockwork_spider"
ASSETS = ROOT / "src/main/resources"
OLD = ROOT / "docs/art/cod2-voxel-v1/native/elites6"
PACK = ROOT / "build/dynasty-gradle-offline-check-20261122/output/libs/dynasty-1.4.0.jar"
PACK_SHA = "6af93944a9059913213977218430a875a80b5087e62dcd0645d3774bafa4e3fa"


def hash_bytes(data):
    return hashlib.sha256(data).hexdigest()


def hash_file(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def captures():
    for row in json.loads((OLD / "samples.json").read_text()):
        if row.get("id") != ACTOR:
            continue
        images = sorted(OLD.glob(f"{row['stage']:02d}-{ACTOR}-*.png"))
        assert len(images) == 1
        image = images[0]
        yield {
            "stage": row["stage"], "uuid": row["uuid"], "frame_age_since_stage_published": row["age"],
            "fuse_epoch": row["start"], "clip": row["clip"], "boiler_scale_y": row["boilerScaleY"],
            "owner_launch_verified": row["actualOwnerLaunch"], "sampled_target_health": row["actualTargetHealth"],
            "image": str(image.relative_to(ROOT)), "sha256": hash_file(image),
        }


def main():
    assert hash_file(PACK) == PACK_SHA
    keys = [f"assets/dynasty/{folder}/blueprint/cod2_voxel/{ACTOR}{suffix}"
            for folder, suffix in (("geo", ".geo.json"), ("animations", ".animation.json"), ("textures/entity", ".png"))]
    old_hashes = {row["path"]: row["sha256"] for tree in json.loads(
        (OLD / "runtime-manifest.json").read_text()) for row in tree["files"] if row["path"] in keys}
    with ZipFile(PACK) as jar:
        raw_geo, raw_anims, raw_texture = [jar.read(name) for name in keys]
    assets = {name: hash_bytes(raw) for name, raw in zip(keys, (raw_geo, raw_anims, raw_texture))}
    assert assets == old_hashes
    assert all(hash_file(ASSETS / name) == digest for name, digest in assets.items())

    bones = json.loads(raw_geo)["minecraft:geometry"][0]["bones"]
    clips = json.loads(raw_anims)["animations"]
    poses = []
    # Clip ticks are local poses, sampled over the ten-tick server window.
    # No claim that the client playback epoch equals the fuse epoch.
    for quarter in range(40):
        elapsed = quarter / 4
        tick = elapsed % 6
        clip = f"animation.{ACTOR}.fuse"
        channels = clips[clip]["bones"]
        assert clips[clip]["loop"] and clips[clip]["animation_length"] == .3
        pose = matrices(bones, channels, tick / 20)
        mesh = r.geometry(ACTOR, clip, tick, geo_path=ASSETS / keys[0], animation_path=ASSETS / keys[1])
        feet = {}
        for i in range(8):
            name = f"leg_{i}_tip"
            ymin = min(float(v[:, 1].min()) for v, _, key in mesh if key == name)
            feet[name] = round(ymin / 16, 6)
        boiler_y = float(r.sample(channels["boiler"]["scale"], tick / 20)[1])
        poses.append({
            "hypothetical_elapsed_ticks_if_started_at_server_age0": elapsed,
            "fuse_loop_tick": tick,
            "boiler_scale_y": round(boiler_y, 6),
            "root_y_model_blocks": round(float(pose["root"][1, 3] / 16), 6),
            "mandible_pivot_y_model_blocks": round(float(pose["mandibles"][1, 3] / 16), 6),
            "toe_lowest_y_model_blocks": feet,
        })
    print(json.dumps({
        "assets": assets, "rebuilt_pack_sha256": PACK_SHA,
        "historical_native_unpaired_frames": list(captures()),
        "pose_samples": poses,
        "clock_limit": "The production controller selects fuse by synced FUSE but does not adjust "
                       "local animation age using FUSE. The old fixture log age is since stage publication.",
    }, indent=2))


if __name__ == "__main__":
    main()
