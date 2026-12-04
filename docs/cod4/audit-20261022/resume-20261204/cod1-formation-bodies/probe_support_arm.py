"""Check whether an on-shaft target introduces overlap in the existing support arm.

All remapped cuboids live only in memory. The release geometry and animation are the controls.
"""

import csv
import json
from zipfile import ZipFile

import numpy as np

from audit_formations import Box, HERE, RELEASE, SPEAR, Pose, asset_paths, bones

TARGETS = (-4.0, -3.5, -3.25)
CONTACTS = {
    "fist_to_torso": (("left_grip",), ("chest", "chest_front", "waist", "pelvis")),
    "fist_to_right_arm": (("left_grip",), ("right_forearm", "right_wrist", "right_grip")),
    "forearm_to_torso": (("left_forearm", "left_wrist"), ("chest", "chest_front", "waist", "pelvis")),
    "forearm_to_right_arm": (("left_forearm", "left_wrist"), ("right_forearm", "right_wrist", "right_grip")),
    "forearm_to_shaft": (("left_forearm",), ("spear_0", "spear_1", "spear_2")),
    "wrist_to_shaft": (("left_wrist",), ("spear_0", "spear_1", "spear_2")),
}


def link_transform(start, end, new_start, new_end):
    """Rotate the old link into the new direction and move its start."""
    a, b = (end - start), (new_end - new_start)
    a, b = a / np.linalg.norm(a), b / np.linalg.norm(b)
    x, y, z = np.cross(a, b)
    cross = np.array([[0, -z, y], [z, 0, -x], [-y, x, 0]])
    assert 1 + a @ b > 1e-6
    rotation = np.eye(3) + cross + cross @ cross / (1 + a @ b)
    return rotation, new_start - rotation @ start


def rotate_parts(pose, mapping, pivot, target, offset, arm_direction):
    shoulder, elbow, wrist = (pose.pivot("left_" + part) for part in ("shoulder", "elbow", "hand"))
    upper_len = np.linalg.norm(elbow - shoulder)
    lower_len = np.linalg.norm(wrist - elbow)
    unit = (target - shoulder) / offset
    bend_direction = arm_direction - unit * np.dot(arm_direction, unit)
    bend_direction /= np.linalg.norm(bend_direction)
    along = (offset * offset + upper_len * upper_len - lower_len * lower_len) / (2 * offset)
    bend = np.sqrt(upper_len * upper_len - along * along)
    new_elbow = shoulder + along * unit + bend * bend_direction
    for names, transform in (
        (("left_upper_arm",), link_transform(shoulder, elbow, shoulder, new_elbow)),
        (("left_elbow", "left_forearm"), link_transform(elbow, wrist, new_elbow, target)),
        (("left_wrist", "left_grip"), (np.eye(3), target - pivot)),
    ):
        r, v = transform
        for name in names:
            mapping[name] = [Box(box.vertices @ r.T + v) for box in pose.parts[name]]


def gaps(pose, mapping, groups):
    first, second = groups
    return pose.gap([b for part in first for b in mapping[part]],
                    [b for part in second for b in mapping[part]])


def main():
    with ZipFile(RELEASE) as jar:
        geo, animation = (jar.read(path) for path in asset_paths(SPEAR))
    rig = bones(geo)
    animations = json.loads(animation)["animations"]
    rest = Pose(rig, {}, 0)
    pole = rest.matrices["chest"][:3, :3].T @ (rest.pivot("left_elbow") - rest.pivot("left_shoulder"))
    result = {offset: {} for offset in ("released", *TARGETS)}
    rows = 0
    with (HERE / "support-arm-clearance.csv").open("w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(("clip", "tick", "shaft_target_offset_px", *CONTACTS))
        for key, clip in animations.items():
            name = key.rsplit(".", 1)[-1]
            for step in range(round(clip["animation_length"] * 40) + 1):
                tick = step / 2
                pose = Pose(rig, clip["bones"], tick)
                axis = pose.matrices["spear"][:3, 1]
                pivot = pose.pivot("left_grip")
                world_pole = pose.matrices["chest"][:3, :3] @ pole
                for offset, cases in result.items():
                    model = dict(pose.parts)
                    if offset != "released":
                        target = pose.pivot("spear") + axis * offset
                        reach = np.linalg.norm(target - pose.pivot("left_shoulder"))
                        rotate_parts(pose, model, pivot, target, reach, world_pole)
                    measures = [gaps(pose, model, group) for group in CONTACTS.values()]
                    writer.writerow((name, tick, offset, *[round(val, 8) for val in measures]))
                    rows += 1
                    for category, value in zip(CONTACTS, measures):
                        entry = cases.setdefault(category, {"minimum": (float("inf"), None, None),
                                                           "overlap_below_minus_point_one_pixels": 0})
                        entry["minimum"] = min(entry["minimum"], (value, name, tick))
                        entry["overlap_below_minus_point_one_pixels"] += int(value < -.1)
    (HERE / "support-arm-clearance.json").write_text(json.dumps({
        "scope": "Rigid-link diagnosis. Forearm and elbow orientation uses shortest rotation from released pose; not a Gecko bake. Wrist keeps the original world rotation. Signed SAT is in model pixels.",
        "rows": rows, "controls_and_targets": result,
    }, indent=2) + "\n")


if __name__ == "__main__":
    main()
