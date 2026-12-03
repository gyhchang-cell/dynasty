"""Compare the current Jinwu clips and qualify the two different old frame extractors."""

import hashlib
import importlib.util
import json
import re
from pathlib import Path
from zipfile import ZipFile

import numpy as np
from PIL import Image


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[4]
ID = "pilin_zhijinwu"
ASSETS = ROOT / "src/main/resources/assets/dynasty"
HISTORY = ROOT / "docs/blueprint-cod1/ingame"
PARTS = {
    "chassis": {"beast_body"},
    "neck_and_mask": {"beast_neck", "beast_mask"},
    "tail": {"beast_tail"},
    "front_supports": {"front_-1", "front_1", "front_paw_-1", "front_paw_1",
                       "front_paw_-1_sole", "front_paw_1_sole"},
    "rear_supports": {"rear_-1", "rear_1", "rear_paw_-1", "rear_paw_1",
                      "rear_paw_-1_sole", "rear_paw_1_sole"},
}


def read(path):
    return json.loads(path.read_bytes())


def ref(path):
    return {"path": str(path.relative_to(ROOT)), "sha256": hashlib.sha256(path.read_bytes()).hexdigest()}


def bind_frame(path):
    with Image.open(path) as raw:
        size = list(raw.size)
        raw.verify()
    return {**ref(path), "pixel_size": size}


def observed_restart(run, role):
    folder = HISTORY / f"local-20261011-jinwu-combat-{run}-resume"
    path = folder / role / "observed-native.json"
    observation = read(path)
    actor = observation["actor"]
    raw_deadline = re.search(r"StunUntil:(-?\d+)L", actor["attack"])
    assert raw_deadline is not None
    restart = folder / "host/restart.json"
    same = [s["tick"] for s in read(restart)["samples"] if s["actor"] == actor]
    assert same, path
    return {
        "render_presence_file": ref(path), "shared_server_inputs_file": ref(restart),
        "server_ticks_with_identical_actor_snapshot": same,
        "client_world_tick": observation["tick"], "server_stun_until": int(raw_deadline[1]),
        "server_reported_phase_in_copied_actor": actor["phase"], "uuid": actor["uuid"],
        "final_frame": bind_frame(folder / role / "combat-final.png"),
        "frame_same_tick_as_presence_file_proven": False,
        "independent_client_clip_or_phase": False,
    }


def historical_fixtures():
    folder = HISTORY / "local-20261011-jinwu-network22"
    stage_frames = {"00": "front", "07": "charge-tell", "08": "charge-active", "11": "hurt"}
    stages = {}
    for stage, suffix in stage_frames.items():
        rows = {}
        for role in ("host", "peer"):
            state = folder / role / f"{stage}-state.json"
            joints = folder / role / f"{stage}-joints.json"
            rows[role] = {
                "state": ref(state), "joints": ref(joints), "recorded": read(state),
                "body_bones_reported": list(read(joints)),
                "frame": bind_frame(folder / role / f"{stage}-jinwu-{suffix}.png"),
            }
        assert rows["host"]["recorded"]["entityUUID"] == rows["peer"]["recorded"]["entityUUID"]
        stages[stage] = rows
    assert len({v["host"]["recorded"]["entityUUID"] for v in stages.values()}) == len(stages)
    return {"manifest": ref(folder / "native-runtime-manifest.json"), "stages_with_distinct_uuids": stages}


def dependency_sources():
    source = ROOT / "docs/art/armor-gecko-bake-20261111/geckolib-4.8.4-sources.jar"
    needles = {
        "RawAnimation.java": "return then(animation, Animation.LoopType.HOLD_ON_LAST_FRAME);",
        "Animation.java": "controller.animationState = AnimationController.State.PAUSED;",
        "AnimationController.java": "if (this.animationState != State.PAUSED)",
    }
    anchors = {}
    with ZipFile(source) as jar:
        for name, needle in needles.items():
            member = "software/bernie/geckolib/core/animation/" + name
            content = jar.read(member)
            rows = content.decode().splitlines()
            anchors[member] = {"line": next(i for i, t in enumerate(rows, 1) if needle in t),
                               "sha256": hashlib.sha256(content).hexdigest()}
    return {"archive": ref(source), "members": anchors, "dependency_declaration": ref(ROOT / "build.gradle")}


def poses():
    helper = ROOT / "tools/art/secondary-cuboid/review_models.py"
    spec = importlib.util.spec_from_file_location("dynasty_pose", helper)
    render = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(render)
    render.CATEGORY = "boss_forms"
    geo = ASSETS / "geo/boss_forms" / f"{ID}.geo.json"
    animation = ASSETS / "animations/boss_forms" / f"{ID}.animation.json"
    clips = read(animation)["animations"]
    resting = render.geometry(ID)
    indices = {name: [i for i, (_, _, bone) in enumerate(resting) if bone in parts]
               for name, parts in PARTS.items()}
    assert all(indices.values())
    base = np.array([points for points, _, _ in resting])
    series, cache = {}, {}
    for clip in ("hurt", "idle", "walk"):
        key = f"animation.{ID}.{clip}"
        end = clips[key]["animation_length"] * 20
        rows = []
        for tick in sorted(set(np.arange(0, end, .5)).union({end, *({1.6, 4.4} if clip == "hurt" else ())})):
            quads = render.geometry(ID, clip=key, tick=tick)
            assert [bone for _, _, bone in quads] == [bone for _, _, bone in resting]
            points = np.array([vertices for vertices, _, _ in quads])
            cache[clip, tick] = points
            distance = np.linalg.norm(points - base, axis=2) / 16
            rows.append({"clip_tick": tick, "all_max": round(float(distance.max()), 8),
                         **{group: round(float(distance[rows].max()), 8) for group, rows in indices.items()}})
        series[clip] = rows
    end = series["hurt"][-1]["clip_tick"]
    parked = cache["hurt", end]
    idle_index = next(i for i, row in enumerate(series["idle"]) if row["clip_tick"] == 20)
    idle_delta = np.linalg.norm(cache["idle", 20] - cache["idle", 0], axis=2) / 16
    return {
        "geometry": ref(geo), "clips": ref(animation), "sampler": ref(helper),
        "units": "local blocks at 16 geo units per block; clip only, no runtime blending, yaw or procedural bones",
        "quad_count": len(resting), "max_vertex_displacement_from_bind_pose": series,
        "end_hurt_vs_start_max": round(float((np.linalg.norm(parked - cache["hurt", 0], axis=2) / 16).max()), 8),
        "idle_0_to_20_max": {group: round(float(idle_delta[rows].max()), 8) for group, rows in indices.items()},
        "idle_20_authored_pose": series["idle"][idle_index],
    }


def main():
    result = {
        "restart_receipts": [observed_restart(run, role) for run, role in
                             (("network24", "host"), ("network24", "peer"), ("solo24", "host"))],
        "prior_fixture": historical_fixtures(), "current_controller": ref(ROOT / "src/main/java/com/dynasty/blueprint/elite/Jinwu.java"),
        "active_render_binding": ref(ROOT / "src/main/java/com/dynasty/client/BossEightArtBindings.java"),
        "current_renderer": ref(ROOT / "src/main/java/com/dynasty/client/BossFormsRenderer.java"),
        "native_qa": [ref(ROOT / ("tools/blueprint/qa-src/com/dynasty/client/" + filename))
                      for filename in ("JinwuCombatClientQa.java", "JinwuClientQa.java")],
        "geckolib_4_8_4": dependency_sources(), "current_clip_pose_comparison": poses(),
    }
    print(json.dumps(result, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
