"""Test paper-carrier support constraints without exporting any mesh or animation."""

import json
from zipfile import ZipFile

import numpy as np

from evidence import HERE, RELEASE, bones, members, reference
from poses import Box, Pose


ACTOR = "yinyang_zhijiao_youhun"


def shifted(boxes, matrix):
    return [Box(box.vertices @ matrix[:3, :3].T + matrix[:3, 3]) for box in boxes]


def support(geometry, tracks, ticks):
    rest_cabin = Pose(geometry, tracks, 0).matrices["cabin"]
    result = []
    for tick in ticks:
        pose = Pose(geometry, tracks, tick)
        # Both attack root and its cabin have their own tracks. Keep root motion once.
        base = pose.matrices["root"] @ rest_cabin
        direct_parent_transform = pose.matrices["cabin"] @ np.linalg.inv(base)
        poles = pose.parts["cabin"][6:8]
        rows = []
        for i, pole in enumerate(poles * 2):
            name = f"bearer_{i}"
            inner_arm = "left" if i % 2 == 0 else "right"
            original = {
                "shoulder": pose.parts[f"{name}_chest"][1:2],
                "smoke": pose.parts[f"{name}_smoke"],
                "inner_arm": pose.parts[f"{name}_{inner_arm}"],
                "waist": pose.parts[f"{name}_waist"] + pose.parts[f"{name}_pelvis"],
            }

            def inspect(boxes):
                return {
                    "shoulder_pole_gap": round(pose.gap([pole], boxes["shoulder"]), 5),
                    "inner_arm_pole_gap": round(pose.gap([pole], boxes["inner_arm"]), 5),
                    "waist_pole_gap": round(pose.gap([pole], boxes["waist"]), 5),
                    "smoke_min_y": round(float(min(b.vertices[:, 1].min() for b in boxes["smoke"])), 5),
                }

            rigid_follow = {key: shifted(boxes, direct_parent_transform) for key, boxes in original.items()}
            minimum = min(box.vertices[:, 1].min() for box in rigid_follow["smoke"])
            lift_back = max(0, -minimum)
            # This is a constraint control, not proposed keyframes. Clear the plane
            # along +Y, then observe whether contact remains.
            from_ground = np.eye(4)
            from_ground[1, 3] = lift_back
            above_ground = {key: shifted(boxes, from_ground) for key, boxes in rigid_follow.items()}
            rows.append({
                "bearer": name, "original": inspect(original), "direct_cabin_parent": inspect(rigid_follow),
                "direct_parent_plus_floor_constraint": inspect(above_ground),
                "minimum_lift_for_floor_model_units": round(float(lift_back), 5),
            })
        result.append({"tick": tick, "bearers": rows})
    return result


def main():
    art = members(ACTOR)
    with ZipFile(RELEASE) as jar:
        rig = bones(jar.read(art["geo"]))
        clips = json.loads(jar.read(art["animation"]))["animations"]
    attack = clips[f"animation.{ACTOR}.attack"]
    assert attack["bones"]["root"].get("rotation") is None
    assert attack["bones"]["root"].get("scale") is None
    rows = support(rig, attack["bones"], [i / 4 for i in range(round(attack["animation_length"] * 80) + 1)])
    peak = next(row for row in rows if row["tick"] == 16)
    assert all(b["original"]["shoulder_pole_gap"] > 0 for b in peak["bearers"][:2])
    assert all(b["direct_cabin_parent"]["shoulder_pole_gap"] <= 0 for b in peak["bearers"])
    assert min(b["direct_cabin_parent"]["smoke_min_y"] for r in rows for b in r["bearers"]) < 0
    print(json.dumps({
        "scope": "Rigid parent counterfactual and local ground-plane control applied to existing sampled boxes. No exported change. Signed projection gap in model units.",
        "carrier": reference(RELEASE), "clip": "attack",
        "impact_tick": 16, "clip_and_bones": art, "frames": rows,
    }, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
