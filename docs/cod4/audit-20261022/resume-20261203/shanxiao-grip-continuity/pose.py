"""Stateful reconstruction of the authored clip and the separate four-limb wall solve."""

import json
import math
import sys

import numpy as np

from archive import ARCHIVE, ASSETS, HERE, ID, OLD, ROOT, read, read_lines, ref

sys.path.insert(0, str(ROOT / "tools/art/cod2-voxel"))
from review import sample, transform


SIDES = ("right", "left")
FRONT = ("shoulder", "elbow", "wrist")
REAR = ("thigh", "knee", "ankle")
SIGNED_AXES = np.array([-1, -1, 1])
WRIST_OFFSETS = ((0, 1.95, 4.85), (0, 1.72, 1.95))
ENTITY_SOURCE = ROOT / "src/main/java/com/dynasty/blueprint/TemplateMob.java"
SOLVER_SOURCE = ROOT / "src/main/java/com/dynasty/blueprint/client/TemplateSecondaryMotion.java"
RENDER_SOURCE = ROOT / "src/main/java/com/dynasty/blueprint/client/TemplateMobRenderer.java"
PRIOR_CLOCK = HERE.parent / "shanxiao-climb-controller/release-clock.json"
HORIZONTAL = {"south": (0, 0, 1), "north": (0, 0, -1), "east": (1, 0, 0), "west": (-1, 0, 0)}


def rounded(value):
    return np.round(value, 7).tolist()


def unit(vector):
    return vector / np.linalg.norm(vector)


def signed_euler(matrix):
    # Inverse of the rotation convention used by both the mesh reviewer and Gecko.
    return np.array([math.atan2(matrix[2, 1], matrix[2, 2]),
                     math.asin(float(np.clip(-matrix[2, 0], -1, 1))),
                     math.atan2(matrix[1, 0], matrix[0, 0])])


def readback_pose(geo, animation, name, tick):
    bones = geo["minecraft:geometry"][0]["bones"]
    clip = animation["animations"][f"animation.{ID}.{name}"]
    return LocalPose(bones, clip["bones"], tick)


class LocalPose:
    def __init__(self, bones, tracks, tick):
        self.bones = {b["name"]: b for b in bones}
        self.pivots = {n: np.array(b["pivot"], dtype=float) for n, b in self.bones.items()}
        self.angles, self.transformations, self.matrices = {}, {}, {}
        for n, b in self.bones.items():
            parent = b.get("parent")
            rest = self.pivots[n] - (self.pivots[parent] if parent else np.zeros(3))
            tracks_here = tracks.get(n, {})
            values = {k: sample(track, tick / 20) for k, track in tracks_here.items() if k in ("position", "rotation", "scale")}
            self.angles[n] = np.radians(np.array(b.get("rotation", np.zeros(3))) + values.get("rotation", 0)) * SIGNED_AXES
            self.transformations[n] = (rest + values.get("position", 0), values.get("scale", np.ones(3)))

    def mat(self, name):
        if name is None:
            return np.eye(4)
        if name in self.matrices:
            return self.matrices[name]
        pos, scale = self.transformations[name]
        local = transform(pos, np.degrees(self.angles[name] * SIGNED_AXES), scale)
        m = self.mat(self.bones[name].get("parent")) @ local
        self.matrices[name] = m
        return m

    def point(self, name):
        return self.mat(name)[:3, 3].copy()

    def set_angle(self, n, axis, value):
        self.angles[n][axis] = value
        self.matrices.clear()

    def aim(self, joint, end, target, roll):
        pivot = self.point(joint)
        current, wanted = self.point(end) - pivot, target - pivot
        axis = unit(self.mat(self.bones[joint].get("parent"))[:3, 2] if roll else self.mat(joint)[:3, 0])
        current -= axis * (current @ axis)
        wanted -= axis * (wanted @ axis)
        if current @ current < 1e-8 or wanted @ wanted < 1e-8:
            return
        correction = math.atan2(axis @ np.cross(current, wanted), current @ wanted)
        component = 2 if roll else 0
        self.set_angle(joint, component, self.angles[joint][component] + correction)

    def solve(self, joints, target, rear):
        first, middle, end = joints
        for _ in range(6):
            a, b, d = (self.point(j) for j in joints)
            l1, l2 = float(np.linalg.norm(b-a)), float(np.linalg.norm(d-b))
            direction = target-a
            length = max(.001, min(l1+l2-.002, float(np.linalg.norm(direction))))
            if direction @ direction < 1e-8:
                continue
            direction = unit(direction)
            bend = np.array([0, 0, 1 if rear else -1], dtype=float)
            bend -= direction * (bend @ direction)
            if bend @ bend < 1e-8:
                continue
            along = (length*length + l1*l1 - l2*l2) / (2*length)
            elbow = a + direction * along + unit(bend) * math.sqrt(max(0, l1*l1-along*along))
            for _ in range(3):
                self.aim(first, middle, elbow, roll=False)
                self.aim(first, middle, elbow, roll=True)
            self.aim(middle, end, target, roll=False)
            parent = self.mat(self.bones[end]["parent"])[:3, :3]
            self.angles[end] = signed_euler(parent.T)
            self.matrices.clear()


def limbs():
    for idx, side in enumerate(SIDES):
        for rear in (0, 1):
            roles = REAR if rear else FRONT
            wrapper = tuple(f"{side}_climb_{part}" for part in roles)
            authored = tuple(f"{side}_{part}" for part in roles)
            contact = side + ("_foot_contact" if rear else "_claw_contact")
            yield idx, rear, wrapper, authored, contact


def offset_deltas(old, new):
    outputs = {}
    for _, rear, wrapper, _, contact in limbs():
        exact = [pose.pivots[wrapper[-1]] - pose.pivots[contact] for pose in (old, new)]
        error = np.array(WRIST_OFFSETS[rear]) - exact[1]
        outputs[contact] = {"archive_joint_minus_locator": rounded(exact[0]),
                            "current_joint_minus_locator": rounded(exact[1]),
                            "release_ik_target_offset": WRIST_OFFSETS[rear],
                            "current_wrist_target_offset_error_local": rounded(error),
                            "current_offset_error_in_blocks": rounded(error / 16)}
    return outputs


class FootPlants:
    def __init__(self):
        self.face = None
        self.stance = {}
        self.height = {}

    def targets(self, row):
        face = row.get("climbFace")
        if face != self.face or not face or row["skill"] != 0:
            self.stance.clear()
        self.face = face
        if not face or row["skill"] != 0:
            return {}
        phase = (row["tick"] - row["climbStart"]) % 6 / 6
        y = row["position"][1]
        targets = {}
        for side, rear, _, _, contact in limbs():
            p = (phase + (0 if side == rear else .5)) % 1
            on = p < .5
            centre = 4.85 if rear else -10.45
            forward = centre - 3.5
            fresh = on and not self.stance.get(contact, False)
            if fresh:
                self.height[contact] = y - p*6*row["velocity"][1]
            if on:
                z, lift = forward + 16*(y-self.height[contact]), .16
            else:
                swing = (p-.5)*2
                z, lift = (centre+3.5)*(1-swing)+forward*swing, .16+math.sin(math.pi*swing)*1.28
            self.stance[contact] = on
            position = np.array([(-1 if side else 1)*(2.8 if rear else 5.4), lift, np.clip(z, centre-3.6, centre+3.6)])
            targets[contact] = (on, fresh, self.height[contact] if on else None, position)
        return targets


def solve_set(geo, clips, name, tick, targets, *, socket_offsets=False):
    pose = readback_pose(geo, clips, name, tick)
    values = {}
    for _, rear, wrapper, authored, contact in limbs():
        if targets:
            stance, new_plant, planted_y, want = targets[contact]
            offset = pose.pivots[wrapper[-1]] - pose.pivots[contact] if socket_offsets else WRIST_OFFSETS[rear]
            pose.solve(wrapper, want + offset, rear)
        chain = {n: rounded(pose.point(n)/16) for n in (*authored, contact)}
        angles = {n: rounded(np.degrees(pose.angles[n])) for n in (*wrapper, *authored)}
        item = {"pose_chain_local_blocks": chain, "rotations_degrees": angles}
        if targets:
            error = (pose.point(contact) - want) / 16
            item.update(stance=stance, new_plant=new_plant, planted_y_input=planted_y, goal_local_blocks=rounded(want/16),
                        contact_error_local_blocks=rounded(error), error_norm_blocks=round(float(np.linalg.norm(error)), 7),
                        palm_or_sole_outward_dot=round(float(unit(pose.mat(contact)[:3, 1])[1]), 7))
        values[contact] = item
    return values


def project_wall(row, limbs_now):
    """Only the known wall transform from the renderer, applied to archived server inputs."""
    normal = np.array(HORIZONTAL[row["climbFace"]], dtype=float)
    up = np.array([0, 1, 0])
    horizontal = np.cross(up, -normal)
    axis = 0 if normal[0] else 2
    origin = np.array(row["position"]) + normal * max(0, row["contactDistance"]-.02) + up * .88
    wall = row.get("wall")
    for contact, data in limbs_now.items():
        data["projected_wall_chain_world_blocks"] = {}
        data["recorded_server_wall_plane"] = wall["coordinate"] if wall else None
        for joint, point in data["pose_chain_local_blocks"].items():
            x, y, z = point
            world = origin + x*horizontal - (y+.01)*normal - z*up
            data["projected_wall_chain_world_blocks"][joint] = rounded(world)
            if joint == contact and wall:
                data["projected_contact_wall_gap_blocks"] = round(float((wall["coordinate"]-world[axis])*normal[axis]), 7)


def saved_trajectory(run, ranges, old, new):
    source = ARCHIVE / run / "coord/encounter-trace.jsonl"
    plants, results = FootPlants(), []
    for line, row in read_lines(source):
        t = row["tick"]
        if not any(low <= t <= high for low, high in ranges):
            continue
        targets = plants.targets(row)
        age = t-row["climbStart"] if targets else None
        assert row["skill"] == 0, row
        speed = row["velocity"][0]**2 + row["velocity"][2]**2
        clip = "climb" if targets else "walk" if speed > .001 else "idle"
        # Full authored animation only on the wall. The off-wall state is shown at entry pose.
        loop = (age % 12) if targets else 0
        release = (0 if age >= 12 else age) if targets else 0
        poses = {"current_release": solve_set(*new, clip, release, targets)}
        if targets:
            poses["current_periodic_control"] = solve_set(*new, clip, loop, targets)
            poses["current_locator_offset_control"] = solve_set(*new, clip, release, targets, socket_offsets=True)
            poses["old_geometry_release_clock_fixture"] = solve_set(*old, clip, release, targets)
            for limbs_now in poses.values():
                project_wall(row, limbs_now)
        results.append({"server_line": line, "server_tick": t, "uuid": row["uuid"], "face": row.get("climbFace"),
                        "server_position": row["position"], "wall_epoch": row["climbStart"], "wall_age": age,
                        "server_on_ground": row["onGround"], "offline_clip": clip, "offline_release_clip_tick": release,
                        "periodic_control_tick": loop, "poses": poses})
    return {"server_trace": ref(source), "selected_trajectory": results}


def main():
    old_files = [OLD / f"original.{suffix}.json" for suffix in ("geo", "animation")]
    files = [ASSETS / f"{folder}/blueprint/{ID}.{ext}.json" for folder, ext in (("geo", "geo"), ("animations", "animation"))]
    old, new = [list(map(read, x)) for x in (old_files, files)]
    assert all(clip["animation_length"] == .6 for clip in (data[1]["animations"][f"animation.{ID}.climb"] for data in (old, new)))
    periods = read(PRIOR_CLOCK)
    assert all(row["sampled_keyframe_tick"] == 0 for row in periods["wall_climb"] if row["wall_age"] >= 12)
    nominal = lambda data: readback_pose(*data, "climb", 0)
    print(json.dumps({
        "scope": "Offline joint geometry using recorded server positions/epochs as input for the client solve and wall rotation. Animations are linearly sampled; client partial pose, network updates, native renderer output and collision are outside the reconstruction.",
        "assets": [ref(p) for p in (*old_files, *files)],
        "source": [ref(p) for p in (ENTITY_SOURCE, SOLVER_SOURCE, RENDER_SOURCE, PRIOR_CLOCK,
                                    ROOT / "tools/art/cod2-voxel/review.py", ROOT / "tools/blueprint/climb_ik_math.mjs")],
        "offsets": offset_deltas(nominal(old), nominal(new)),
        "original_network": saved_trajectory("local-20261010-first-four-network", [(1087, 1113)], old, new),
        "previously_unjoined_solo_repeat": saved_trajectory("solo-20261003-refine22b", [(955, 982), (1042, 1061), (1471, 1491)], old, new),
        "controls": "Same server fixture and plant targets; periodic changes only authored phase. Locator offset changes only the joint target vector. The archived geometry control shares current controller and solver assumptions.",
    }, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
