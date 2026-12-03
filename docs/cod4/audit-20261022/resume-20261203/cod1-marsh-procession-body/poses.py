"""Compare released and pre-polish cuboid contacts at true authored action ages."""

from dataclasses import dataclass
from itertools import combinations, product
import json
import sys
from zipfile import ZipFile

import numpy as np

from evidence import ACTORS, HERE, ROOT, RELEASE, bones, digest, from_git, members, read

sys.path.insert(0, str(ROOT / "tools/art/cod2-voxel"))
from review import sample, transform


CORNERS = np.array(list(product((0, 1), repeat=3)))
FLIP_X = np.array([-1, 1, 1])
CASE_CLIPS = {
    "yinyang_zhijiao_youhun": ("walk", "run", "attack", "hold", "death"),
    "muxue_feilu": ("attack", "blood", "death"),
    "chimu_zhuha": ("attack", "leap", "burst"),
    "kumu_shujing": ("camouflage", "wake", "attack", "roots", "death"),
    "mingsha_shixie": ("burrow", "emerge", "attack", "song"),
    "bishui_xuanjiao_youzi": ("attack", "coil", "death"),
    "xueju_mangguyu": ("attack", "resonance", "death"),
    "baimu_mowu": ("walk", "attack", "gaze", "death"),
    "tongbi_feitian_yecha": ("attack", "grab", "death"),
}
NATIVE_CONTROLS = {
    "yinyang_zhijiao_youhun": "spirits-procession1",
    "muxue_feilu": "shield-details3",
    "chimu_zhuha": "beasts-priest2",
    "kumu_shujing": "army-details2",
    "mingsha_shixie": "mechanical-details3",
    "bishui_xuanjiao_youzi": "beasts-priest2",
    "xueju_mangguyu": "floaters3",
    "baimu_mowu": "beast-details3",
    "tongbi_feitian_yecha": "solo3",
}


@dataclass
class Box:
    vertices: np.ndarray

    @property
    def edges(self):
        return self.vertices[[4, 2, 1]] - self.vertices[0]

    @property
    def center(self):
        return self.vertices.mean(axis=0)


def box_gap(first, second):
    """Positive separates the cuboids; negative needs every tested axis to overlap."""
    ae, be = first.edges, second.edges
    axes = np.concatenate((
        np.cross(ae[[0, 1, 2]], ae[[1, 2, 0]]),
        np.cross(be[[0, 1, 2]], be[[1, 2, 0]]),
        np.cross(ae[:, None, :], be[None, :, :]).reshape((-1, 3)),
    ))
    lengths = np.linalg.norm(axes, axis=1)
    valid = lengths > 1e-8
    if not valid.any():
        return float(np.linalg.norm(first.center - second.center))
    axes = axes[valid] / lengths[valid, None]
    a, b = first.vertices @ axes.T, second.vertices @ axes.T
    gaps = np.maximum(a.min(axis=0) - b.max(axis=0), b.min(axis=0) - a.max(axis=0))
    return float(gaps.max())


class Pose:
    def __init__(self, rig, channels, tick, wrapper_scales=None):
        self.matrices = {}
        self.parts = {}
        wrapper_scales = wrapper_scales or {}
        for name, bone in rig.items():
            pivot = np.array(bone["pivot"], dtype=float)
            parent = bone.get("parent")
            track = channels.get(name, {})
            local_pivot = pivot - rig[parent]["pivot"] if parent else pivot.copy()
            rotation = np.array(bone.get("rotation", [0, 0, 0]), dtype=float)
            if "position" in track:
                local_pivot += sample(track["position"], tick / 20)
            if "rotation" in track:
                rotation += sample(track["rotation"], tick / 20)
            scale = sample(track["scale"], tick / 20) if "scale" in track else [1, 1, 1]
            if name in wrapper_scales:
                assert "scale" not in track  # The live wrapper owns the scale.
                scale = wrapper_scales[name]
            rest = self.matrices[parent] if parent else np.eye(4)
            matrix = rest @ transform(local_pivot, rotation, scale)
            self.matrices[name] = matrix
            self.parts[name] = []
            for cube in bone.get("cubes", ()):
                center = np.array(cube.get("pivot", pivot))
                basis = matrix @ transform(center - pivot, cube.get("rotation", [0, 0, 0]))
                inflate = cube.get("inflate", 0)
                points = (np.array(cube["origin"]) - inflate - center
                          + CORNERS * (np.array(cube["size"]) + inflate * 2)) * FLIP_X
                self.parts[name].append(Box(points @ basis[:3, :3].T + basis[:3, 3]))

    def points(self, names):
        return np.concatenate([box.vertices for n in names for box in self.parts[n]])

    def pivot(self, name):
        return self.matrices[name][:3, 3]

    def gap(self, first, second):
        return min(box_gap(a, b) for a in first for b in second)


def procession(pose):
    beams = pose.parts["cabin"][6:8]
    shoulders = [pose.parts[f"bearer_{i}_chest"][1:2] for i in range(4)]
    torso = [pose.parts[f"bearer_{i}_chest"][:1] for i in range(4)]
    hands = [pose.points([f"{s}_ghost_hand"]) for s in ("left", "right")]
    curtain = ["curtain_0", "curtain_1", "curtain_2"]
    return {
        "beam_to_shoulder_slabs": [pose.gap([b], ch) for b, ch in zip(beams * 2, shoulders)],
        "beam_to_upper_torsos": [pose.gap([b], ch) for b, ch in zip(beams * 2, torso)],
        "front_constrained_by_curtain": float(pose.points(curtain)[:, 2].min()),
        "ghost_hands_front_z": [float(p[:, 2].min()) for p in hands],
        "end_to_end_hands": pose.gap(pose.parts["left_ghost_hand"], pose.parts["right_ghost_hand"]),
    }


def flying_skull(pose):
    stalks = [n for n in pose.parts if n.startswith("viscera_") and pose.parts[n]]
    return {
        "head_front_z": float(pose.points(["head"])[:, 2].min()),
        "jaw_front_z": float(pose.points(["jaw"])[:, 2].min()),
        "jaw_low_y": float(pose.points(["jaw"])[:, 1].min()),
        "stalk_low_y": float(pose.points(stalks)[:, 1].min()),
    }


def toad(pose):
    chain = [f"tongue_{i}" for i in range(5)]
    jac = pose.pivot("tongue_root")
    tip = pose.parts[chain[-1]][-1].vertices[[0, 2, 4, 6]].mean(axis=0)
    feet = [n for n in pose.parts if n.endswith("_foot")]
    return {
        "tongue_axis_span_from_root": float(np.linalg.norm(tip - jac)),
        "tongue_max_segment_gap": max(pose.gap(pose.parts[a], pose.parts[b]) for a, b in zip(chain, chain[1:])),
        "jaw_front": float(pose.points(["mouth_jaw"])[:, 2].min()),
        "tongue_front_minus_jaw_front": float(tip[2] - pose.points(["mouth_jaw"])[:, 2].min()),
        "feet_bottom_y": [float(pose.points([n])[:, 1].min()) for n in feet],
        "throat_vertical_size": float(np.ptp(pose.points(["throat_sac"])[:, 1])),
    }


def tree(pose):
    arms = ("left_root_club", "right_root_club")
    roots = [n for n in pose.parts if pose.parts[n] and n.startswith("root_")]
    return {
        "roots_low_y": float(pose.points(roots)[:, 1].min()),
        "club_front_z": [float(pose.points([n])[:, 2].min()) for n in arms],
        "club_spread_x": float(np.ptp(pose.points(arms)[:, 0])),
        "heart_height_y": float(np.ptp(pose.points(["tree_heart"])[:, 1])),
    }


def scorpion(pose):
    feet = [n for n in pose.parts if n.startswith("leg_foot_")]
    return {
        "shell_high_y": float(pose.points(["carapace"])[:, 1].max()),
        "feet_bottom_y": [float(pose.points([n])[:, 1].min()) for n in feet],
        "claws_front_z": [float(pose.points([f"{s}_pincer", f"{s}_pincer_tip"])[:, 2].min())
                          for s in ("left", "right")],
        "pincer_gap": [pose.gap(pose.parts[f"{s}_pincer"], pose.parts[f"{s}_pincer_tip"])
                       for s in ("left", "right")],
        "stinger_center": pose.parts["tail_stinger"][0].center.tolist(),
    }


def spinal_metrics(pose, spine):
    return {
        "adjacent_segment_max_gap": max(pose.gap(pose.parts[a], pose.parts[b]) for a, b in zip(spine, spine[1:])),
        "nearest_non_neighboring_pivots": min(float(np.linalg.norm(pose.pivot(a) - pose.pivot(b)))
                                              for a, b in combinations(spine[::3], 2)),
        "tail_tip": pose.pivot(spine[-1]).tolist(),
    }


def serpent(pose):
    return {**spinal_metrics(pose, [f"spine_{i}" for i in range(14)]),
            "head_low_y": float(pose.points(["head", "jaw"])[:, 1].min())}


def blind_fish(pose):
    spines = [f"spine_{i}" for i in range(8)]
    fins = [f"dorsal_{i}" for i in range(1, 7)]
    return {
        **spinal_metrics(pose, spines),
        "jaw_low_y": float(pose.points(["jaw"])[:, 1].min()),
        "dorsal_vertical_extents": [float(np.ptp(pose.points([n])[:, 1])) for n in fins],
        "tail_plane_span_x": float(np.ptp(pose.points(["tail_fin", "tail_tip"])[:, 0])),
    }


def centipede(pose):
    body = [f"segment_{i}" for i in range(16)]
    eyes = [f"eye_{i}" for i in range(16)]
    feet = [n for n in pose.parts if n.endswith("_foot")]
    return {
        **spinal_metrics(pose, body),
        "eye_mesh_height": [float(np.ptp(pose.points([n])[:, 1])) for n in eyes],
        "feet_low_y": [float(pose.points([n])[:, 1].min()) for n in feet],
        "jaw_gap": pose.gap(pose.parts["left_jaw"], pose.parts["right_jaw"]),
    }


def winged_grabber(pose):
    arm = [f"giant_arm_{i}" for i in range(5)] + ["palm"]
    fingers = [f"finger_{i}" for i in range(3)]
    return {
        "arm_to_palm_gaps": [pose.gap(pose.parts[a], pose.parts[b]) for a, b in zip(arm, arm[1:])],
        "palm_pivot": pose.pivot("palm").tolist(),
        "fingertip_forward_z": [float(pose.points([n])[:, 2].min()) for n in fingers],
        "left_and_right_wingtip_y": [float(pose.points([f"{s}_wing_2"])[:, 1].min()) for s in ("left", "right")],
    }


FUNCTIONS = dict(zip(ACTORS, (procession, flying_skull, toad, tree, scorpion, serpent, blind_fish,
                            centipede, winged_grabber), strict=True))


def round_values(metrics):
    return {k: [round(x, 5) for x in v] if isinstance(v, list) else round(v, 5) for k, v in metrics.items()}


def solve(actor, timestamp, rig, channels, tongue_scale=None):
    scale = {"tongue_reach": [1, 1, tongue_scale]} if tongue_scale is not None else None
    pose = Pose(rig, channels, timestamp, scale)
    points = pose.points([name for name, cubes in pose.parts.items() if cubes])
    values = {"mesh_floor_y": float(points[:, 1].min()), "mesh_ceiling_y": float(points[:, 1].max()),
              **FUNCTIONS[actor](pose)}
    return round_values(values)


def change_scope(old, current):
    changed = {}
    for name, info in current.items():
        before = [{k: v for k, v in c.items() if k != "uv"} for c in old[name].get("cubes", ())]
        after = [{k: v for k, v in c.items() if k != "uv"} for c in info.get("cubes", ())]
        if before != after:
            changed[name] = [len(before), len(after)]
    return changed


def main():
    evidence = read(HERE / "evidence.json")
    output = {}
    with ZipFile(RELEASE) as archive:
        for actor, clips in CASE_CLIPS.items():
            path = members(actor)
            current = bones(archive.read(path["geo"]))
            control = evidence["pose_archives"][NATIVE_CONTROLS[actor]]["assets"][actor]
            retained = control.get("retained_native_geo")
            old_bytes = (ROOT / retained["path"]).read_bytes() if retained else from_git(path["geo"])
            assert digest(old_bytes) == control["geo"]["sha256"]
            assert control["animation"]["same_as_release"] and control["skeleton_identical_to_release"]
            older = bones(old_bytes)
            tracks = json.loads(archive.read(path["animation"]))["animations"]
            assert list(current) == list(older)
            result = {}
            for clip in clips:
                animation = tracks[f"animation.{actor}.{clip}"]
                times = range(round(animation["animation_length"] * 80) + 1)
                result[clip] = [
                    {"tick": t * .25, "release": solve(actor, t * .25, current, animation["bones"]),
                     "before_polish": solve(actor, t * .25, older, animation["bones"])}
                    for t in times
                ]
            scale_controls = []
            if actor == "chimu_zhuha":
                track = tracks[f"animation.{actor}.attack"]["bones"]
                scale_controls = [
                    {"logical_reach_blocks": reach,
                     "metrics": solve(actor, 10, current, track, tongue_scale=reach / 5)}
                    for reach in (1, 2.1, 3, 4, 5)
                ]
            output[actor] = {
                "cubes_changed_since_native_rig": change_scope(older, current),
                "clip_samples": result,
                "release_bindings": evidence["current_resources"][actor],
                "matched_native_control": {"run": NATIVE_CONTROLS[actor], "spec": control},
                "tongue_reach_controls": scale_controls,
            }
    print(json.dumps({
        "scope": "Linear authored clip tracks, cuboid poses in model units. Excludes external pose interpolation, procedural legs/fins/springs, and entity motion. Tongue controls inject the documented wrapper scale.",
        "controls": "Same authored tracks at the same ages for release bodies and their verified archived native meshes. Signed gap uses separating axes in model units, with positive meaning separation.",
        "actors": output,
    }, separators=(",", ":"), ensure_ascii=False, allow_nan=False))


if __name__ == "__main__":
    main()
