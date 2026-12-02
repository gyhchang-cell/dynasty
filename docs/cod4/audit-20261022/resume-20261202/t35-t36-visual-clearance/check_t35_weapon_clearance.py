"""Combine retained GUARD poses and actual vanilla third-person item geometry without Java."""
import csv
from collections import defaultdict
import hashlib
import io
import itertools
import json
import math
from pathlib import Path
import re
from zipfile import ZipFile

import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent
AUDIT = HERE.parents[1]
ROOT = HERE.parents[4]
OLD = AUDIT / "resume-20261129"
STANCES = OLD / "turn-geometry/t35-guard-turn-geometry.csv"
PAIR = OLD / "t35-paired-turn.csv"
ART = ROOT / "docs/art/guard-proportion-v3/native/guard-proportion-final-02"
ADJACENT = [(i, j) for i, j in itertools.combinations(range(9), 2)
            if abs(i // 3 - j // 3) + abs(i % 3 - j % 3) == 1]
ALL_PAIRS = tuple(itertools.combinations(range(9), 2))
EQUIPPED = {"BLADE": (("iron_sword", 0),), "CROSSBOW": (("crossbow", 0),),
            "SHIELD": (("iron_sword", 0), ("shield", 1))}


def sha(data):
    return hashlib.sha256(data).hexdigest()


def pin(path):
    return {"path": str(path.relative_to(ROOT)), "sha256": sha(path.read_bytes())}


def axes(axis, angle):
    c, s = math.cos(angle), math.sin(angle)
    return np.array((
        ((1, 0, 0), (0, c, -s), (0, s, c)),
        ((c, 0, s), (0, 1, 0), (-s, 0, c)),
        ((c, -s, 0), (s, c, 0), (0, 0, 1)),
    )[axis])


def vertex_box(lo, hi):
    return np.asarray(list(itertools.product(*zip(lo, hi))))


def voxels(image):
    with Image.open(io.BytesIO(image)) as src:
        alpha = np.array(src.convert("RGBA").getchannel("A"))
    h, w = alpha.shape
    return np.concatenate([vertex_box([x/w, 1-(y+1)/h, 7.5/16], [(x+1)/w, 1-y/h, 8.5/16])
                           for y, x in np.argwhere(alpha > 0)])


def read_models(assets, source):
    client = "assets/minecraft/"
    classes = ("client/model/ShieldModel", "client/renderer/BlockEntityWithoutLevelRenderer",
               "client/renderer/block/model/ItemTransform", "client/renderer/block/model/ItemModelGenerator",
               "client/renderer/entity/ItemRenderer")
    raw_sources = {f"net/minecraft/{k}.java": source.read(f"net/minecraft/{k}.java") for k in classes}
    texts = [s.decode() for s in raw_sources.values()]
    assert '(1.0F, -1.0F, -1.0F)' in texts[1]
    assert "rotationXYZ" in texts[2] and "7.5F" in texts[3] and "8.5F" in texts[3]
    assert "(-0.5F, -0.5F, -0.5F)" in texts[4]
    cuboids = re.findall(r'"(plate|handle)",[^\n]*?\((-?[\d.]+F, -?[\d.]+F, -?[\d.]+F, [\d.]+F, [\d.]+F, [\d.]+F)\)', texts[0])
    assert [part for part, _ in cuboids] == ["plate", "handle"], cuboids
    meshes = {}
    entries = {}
    for name, side in (("iron_sword", 0), ("crossbow", 0), ("shield", 1)):
        model_id = name
        definitions = []
        while True:
            p = f"{client}models/item/{model_id}.json"
            data = assets.read(p)
            entries[p] = sha(data)
            model = json.loads(data)
            definitions.append(model)
            parent = model.get("parent", "").removeprefix("minecraft:")
            if not parent.startswith("item/"):
                break
            model_id = parent.split("/")[1]
        display = "thirdperson_lefthand" if side else "thirdperson_righthand"
        spec = next(d["display"][display] for d in definitions if display in d.get("display", {}))
        if name == "shield":
            points = []
            for raw in [value for _, value in cuboids]:
                values = np.asarray([float(n.removesuffix("F")) for n in raw.split(", ")]) / 16
                points.append(vertex_box(values[:3], values[:3]+values[3:]))
            vertices = np.concatenate(points) * [1, -1, -1]
        else:
            texture = definitions[0]["textures"]["layer0"].removeprefix("minecraft:")
            p = f"{client}textures/{texture}.png"
            data = assets.read(p)
            entries[p] = sha(data)
            vertices = voxels(data)
        # Base item layer uses transform.apply then (-.5,-.5,-.5), then custom
        # shield scaling (already reflected above) or generated item geometry.
        x, y, z = np.radians(spec["rotation"]) * ([1, -1, -1] if side else [1, 1, 1])
        translate = np.asarray(spec["translation"]) * ([-1, 1, 1] if side else [1, 1, 1]) / 16
        display_rotation = axes(0, x) @ axes(1, y) @ axes(2, z)
        in_hand = (vertices-.5) * np.asarray(spec["scale"])
        base = axes(0, -math.pi/2) @ axes(1, math.pi)
        meshes[name] = (in_hand @ display_rotation.T + translate) @ base.T
    return meshes, entries, {p: sha(raw) for p, raw in raw_sources.items()}


def hand_pose(row, side):
    frame, amount = int(row["frame"]), float(row["amount"])
    phase = (23 + (frame/12)*2)*.64
    stride = amount*.8
    t = 44.5 + (frame/12)*6
    sign = 1 if side else -1
    world = axes(1, math.radians(180-float(row["body_yaw"]))) @ np.diag([-1., -1., 1.])
    orient, offset = world, np.array([0, -1.501, 0]) @ world.T

    def follow(position, orientation=None):
        nonlocal orient, offset
        offset += orient @ np.asarray(position)/16
        if orientation is not None:
            orient = orient @ orientation

    follow((0, 24 - 12.6 + abs(math.sin(phase))*stride*.45, 0))
    follow((0, -1, 0), axes(1, math.sin(phase)*stride*.10))
    follow((0, -2.4, 0), axes(0, .055))
    follow((0, -4.6, 0), axes(0, math.sin(t*.065)*.018))
    if row["role"] == "CROSSBOW":
        grip = np.array([0, 3.8, -5.8 if side else -3])
        grip_rotation = axes(0, -1.44)
        wrist_from_shoulder = grip - grip_rotation @ [0, 1.1, -.12] - [sign*5.25, .65, 0]
        assert .5 < np.linalg.norm(wrist_from_shoulder) < 4.5 + 4.05 - .06
        follow(grip, grip_rotation)
    else:
        s = math.sin(phase + (math.pi if sign < 0 else 0))
        follow((sign*5.25, .65, 0), axes(2, -sign*.12))
        follow((0, 0, 0), axes(0, -s*stride*.5 - (.42 if sign < 0 else 0)))
        follow((0, 4.5, 0), axes(0, -.25-max(0, s)*stride*.35 - (.65 if sign < 0 else 0)))
        follow((0, 4.05, 0), axes(2, sign*.05 + math.sin(t*.08)*.012) @ axes(0, -.12 if sign < 0 else 0))
        follow((0, 1.1, -.12))
    return orient, offset


def interval_gap(a, b):
    alo, ahi = a
    blo, bhi = b
    distances = np.maximum(np.maximum(alo-bhi, blo-ahi), 0)
    return float(np.linalg.norm(distances))


def cuboid_separation(first, second):
    """Signed SAT margin of the closest cuboids in two rigid items."""
    a, b = first.reshape((-1, 8, 3)), second.reshape((-1, 8, 3))
    edge_axes = []
    for first_box in (a[0], b[0]):
        edges = first_box[[4, 2, 1]] - first_box[0]
        edge_axes.append(edges / np.linalg.norm(edges, axis=1)[:, None])
    ap, bp = edge_axes
    cross = np.cross(ap[:, None], bp[None, :]).reshape((9, 3))
    axes_to_try = np.concatenate((ap, bp, cross))
    lengths = np.linalg.norm(axes_to_try, axis=1)
    valid = lengths > 1e-9
    unit_axes = axes_to_try[valid] / lengths[valid, None]
    x, y = a @ unit_axes.T, b @ unit_axes.T
    first_before_second = y.min(axis=1)[None, :, :] - x.max(axis=1)[:, None, :]
    second_before_first = x.min(axis=1)[:, None, :] - y.max(axis=1)[None, :, :]
    return float(np.max(np.maximum(first_before_second, second_before_first), axis=2).min())


def scalar(row, field):
    return np.array([float(row[f"{field}_{a}"]) for a in "xyz"])


def slot_offset(slot, direction, spacing=2.5, formation=0):
    x, z = (slot%3-1)*2.5, 2.5+(slot//3)*2.5
    if formation == 1:
        x *= 1.5
        z += abs(x)*.45
    elif formation == 2:
        x *= 1.7
        z *= 1.3
    elif formation == 3:
        x, z = (slot-4)*2.3, 3
    elif formation == 4:
        angle = slot*math.tau/9
        x, z = 5*math.cos(angle), 5*math.sin(angle)
    return (axes(1, -math.radians(direction)) @ [x, 0, z]) * (spacing/2.5)


def measure_pair(group, actors, i, j):
    body_i, items_i = actors[i]
    body_j, items_j = actors[j]
    item_body = [(interval_gap(item[0], body_j), i, name) for name, item in items_i.items()]
    item_body += [(interval_gap(item[0], body_i), j, name) for name, item in items_j.items()]
    choices = [(interval_gap(a[0], b[0]), p, q)
               for p, a in items_i.items() for q, b in items_j.items()]
    weapon_weapon, weapon_i, weapon_j = min(choices)
    gap, slot, item = min(item_body)
    out = dict(zip(("track", "direction", "spacing", "frame"), group))
    out.update(slot_i=i, slot_j=j, item_body_gap_bound=round(gap, 7), item_body_owner=slot, item_body_item=item,
               weapon_weapon_gap_bound=round(weapon_weapon, 7), weapon_i=weapon_i, weapon_j=weapon_j,
               weapon_sat_margin=None, sat_weapon_i=None, sat_weapon_j=None)
    if weapon_weapon == 0:
        signature, p, q = min((cuboid_separation(items_i[p][1], items_j[q][1]), p, q)
                              for gap, p, q in choices if gap == 0)
        out.update(weapon_sat_margin=round(signature, 7), sat_weapon_i=p, sat_weapon_j=q)
    return out


def move_actor(actor, delta):
    body, items = actor
    return tuple(end+delta for end in body), {
        name: (tuple(end+delta for end in bound), vertices+delta) for name, (bound, vertices) in items.items()}


def project_formation(grouped, formation):
    rows = []
    for group, actors in grouped.items():
        if float(group[2]) != 2.5:
            continue
        direction = float(group[1])
        shifted = {slot: move_actor(actor, slot_offset(slot, direction, formation=formation) -
                                    slot_offset(slot, direction)) for slot, actor in actors.items()}
        rows.extend(measure_pair(group, shifted, i, j) for i, j in ALL_PAIRS)
    assert len(rows) == 156*36
    for row in rows:
        row.pop("spacing")
    return summarize_pairs(rows, formation=formation)


def guard_frames(meshes):
    grouped = defaultdict(dict)
    max_grip_error = defaultdict(float)
    hand_samples = 0
    with STANCES.open() as f:
        for row in csv.DictReader(f):
            group = tuple(row[k] for k in ("track", "direction", "spacing", "frame"))
            slot = int(row["slot"])
            center = slot_offset(slot, float(row["direction"]), float(row["spacing"]))
            poses = []
            for side, field in enumerate(("grip_r", "grip_l")):
                hand = scalar(row, field)
                basis, offset = hand_pose(row, side)
                poses.append((basis, hand))
                error = float(np.linalg.norm(center+offset-hand))
                max_grip_error[row["role"]] = max(error, max_grip_error[row["role"]])
                hand_samples += 1
            arms = {}
            for name, side in EQUIPPED[row["role"]]:
                basis, hand = poses[side]
                p = meshes[name] @ basis.T + hand
                arms[name] = ((p.min(axis=0), p.max(axis=0)), p)
            grouped[group][slot] = ((scalar(row, "body_min"), scalar(row, "body_max")), arms)
    assert hand_samples == 8424 and max(max_grip_error.values()) < 1e-5, max_grip_error

    results = []
    for group, actors in grouped.items():
        assert set(actors) == set(range(9))
        results.extend(measure_pair(group, actors, i, j) for i, j in ADJACENT)
    return (results, {"hands_checked": hand_samples, "max_reconstruction_error_by_role": dict(max_grip_error)},
            [project_formation(grouped, formation) for formation in range(5)])


def validate_grip_axis():
    # Independent retained native-class fixture used exactly the source
    # transforms at zero stride, age=40. Confirm the transform chain where it
    # can be compared. The turn samples use the same layer with varying age.
    data = AUDIT / "resume-20261126/t35-world-grip.csv"
    records = [r for r in csv.DictReader(data.open())
               if float(r["relative_head_yaw"]) == 0 and float(r["attack"]) == 0]
    assert len(records) == 20
    max_diff = 0.0
    # Substituting frame=-9 lands at the retained fixture's age 40, and at
    # amount=0 the exact unused limb phase does not affect the pose.
    for row in records:
        role = "CROSSBOW" if row["mode"] == "crossbow" else "BLADE"
        state = {"frame": -9, "amount": "0", "body_yaw": row["body_yaw"], "role": role}
        axes_held, _ = hand_pose(state, 1 if row["side"] == "left" else 0)
        actual = axes_held @ axes(0, -math.pi/2) @ axes(1, math.pi) @ [0,1,0]
        max_diff = max(max_diff, float(np.linalg.norm(actual-scalar(row, "item_up"))))
    assert max_diff < .000005, max_diff
    return {"samples": len(records), "max_basis_error": max_diff, "source": pin(data)}


def wrap(value):
    return (value+180) % 360-180


def retained_stationarity():
    retained = []
    common = None
    snapshots = []
    for sample in (80, 150, 300):
        path = ART / f"18-server-t{sample}.json"
        data = json.loads(path.read_bytes())
        actors = {r["id"]: r for r in data["entities"]}
        assert len(actors) == 18 and (common is None or set(actors) == common)
        common = set(actors)
        owner = np.asarray([float(x) for x in data["owner"][1:-1].split(",")])
        snapshots.append((sample, actors, owner))
        distances = [(math.dist(actors[a]["position"], actors[b]["position"]), a, b)
                     for a,b in itertools.combinations(sorted(actors), 2)]
        gap, a, b = min(distances)
        retained.append({"capture_counter": sample, "nearest_actual_center_gap": gap, "local_ids": [a,b],
                         "navigation_done": sum(r["navigationDone"] for r in actors.values()), "source": pin(path)})
    pairs = []
    for (t0,a,owner0),(t1,b,owner1) in zip(snapshots,snapshots[1:]):
        changes = [(float(np.linalg.norm((np.array(b[i]["position"])-owner1) -
                    (np.array(a[i]["position"])-owner0))), i) for i in a]
        distance, i = max(changes)
        pairs.append({"from": t0, "to": t1, "largest_owner_relative_position_change": distance, "numeric_id": i})
    return {"status": "REAL_ORDINARY_FOLLOWERS_ONLY", "snapshots": retained, "owner_relative_changes": pairs}


def settled_scripts():
    groups = defaultdict(lambda: defaultdict(list))
    with PAIR.open() as f:
        for row in csv.DictReader(f):
            if row["mode"] == "camera":
                continue
            groups[(row["formation"], row["mode"])][int(row["slot"])].append(row)
    out = []
    paired = []
    for (formation, mode), actors in groups.items():
        assert set(actors) == {1, 7}
        stops = {}
        for slot, data in sorted(actors.items()):
            last = data[-1]
            stop = max(int(r["tick"]) for r in data if float(r["step"]) > 0)+1
            stops[slot] = stop
            tail = [r for r in data if int(r["tick"]) >= stop]
            assert len({(r["x"],r["z"],r["goal_x"],r["goal_z"]) for r in tail}) == 1
            out.append({"formation": int(formation), "mode": mode, "slot": slot, "first_stopped_tick": stop,
                        "position_xz": [float(last["x"]), float(last["z"])],
                        "target_xz": [float(last["goal_x"]), float(last["goal_z"])],
                        "final_slot_error": float(last["goal_error"]),
                        "body_vs_formation_yaw_degrees": wrap(float(last["body_yaw"]) - float(last["saved_yaw"])),
                        "first_tick_stayed_below_walk_0_01": 1 + max(int(r["tick"]) for r in tail if float(r["walk_amount"]) >= .01)})
        phase_trace = []
        for first, second in zip(actors[1], actors[7], strict=True):
            tick = int(first["tick"])
            assert tick == int(second["tick"]) and first["saved_yaw"] == second["saved_yaw"]
            diff = lambda a,b: np.array([float(second[a])-float(first[a]), float(second[b])-float(first[b])])
            err = diff("x", "z") - diff("goal_x", "goal_z")
            yaw = math.radians(float(first["saved_yaw"]))
            across = err @ [math.cos(yaw), math.sin(yaw)]
            depth = err @ [-math.sin(yaw), math.cos(yaw)]
            phase_trace.append({"tick": tick, "gap": round(float(np.linalg.norm(diff("x", "z"))), 7),
                                "target_gap": round(float(np.linalg.norm(diff("goal_x", "goal_z"))), 7),
                                "slot7_minus_slot1_lateral_error": round(float(across), 7),
                                "slot7_minus_slot1_depth_error": round(float(depth), 7)})
        by_tick = {r["tick"]: r for r in phase_trace}
        tail = [r for r in phase_trace if r["tick"] >= max(stops.values())]
        assert len({tuple(r[k] for k in r if k != "tick") for r in tail}) == 1
        paired.append({"formation": int(formation), "mode": mode, "initial": phase_trace[0],
                       "closest_centers_during_route": min(phase_trace, key=lambda r:r["gap"]),
                       "when_first_actor_stopped": by_tick[min(stops.values())],
                       "when_both_stopped": by_tick[max(stops.values())]})
    return {"status": "REUSED_SCRIPTED_SAME_SLOT_NOT_NATIVE", "cases": out,
            "paired_slot_1_7_spacing": paired, "source": pin(PAIR)}


def summarize_pairs(rows, **label):
    candidates = [r for r in rows if r["weapon_sat_margin"] is not None]
    if label.get("spacing", 0) > 2:
        assert all(r["sat_weapon_i"] == r["sat_weapon_j"] == "shield" for r in candidates)
    return {**label, "pair_frames": len(rows),
            "closest_item_body": min(rows, key=lambda r:r["item_body_gap_bound"]),
            "closest_item_item": min(rows, key=lambda r:r["weapon_weapon_gap_bound"]),
            "zero_item_body_bounds": sum(r["item_body_gap_bound"] == 0 for r in rows),
            "zero_item_item_bounds": sum(r["weapon_weapon_gap_bound"] == 0 for r in rows),
            "item_cuboid_pair_frames_checked": len(candidates),
            "item_mesh_intersection_frames": sum(r["weapon_sat_margin"] < -1e-6 for r in candidates),
            "item_mesh_touching_frames": sum(abs(r["weapon_sat_margin"]) <= 1e-6 for r in candidates),
            "minimum_item_sat_case": min(candidates, key=lambda r:r["weapon_sat_margin"], default=None)}


def main():
    check_a = np.concatenate([vertex_box([0, 0, 0], [1, 1, 1])] * 2)
    assert math.isclose(cuboid_separation(check_a, check_a + [.9, 0, 0]), -.1)
    assert math.isclose(cuboid_separation(check_a, check_a + [1.1, 0, 0]), .1)
    old = json.loads((OLD / "t35-paired-turn-summary.json").read_bytes())
    forge = ROOT / old["inputs"]["forge"]["path"]
    cache = next(p for p in forge.parents if p.name == "caches")
    resource_file = cache / "forge_gradle/minecraft_repo/versions/1.20.1/client-extra.jar"
    memo = json.loads((ROOT/"build/cod6-t35-root-offline-20261120/result.json").read_bytes())["dependencies"]
    assert pin(resource_file)["sha256"] == memo[str(resource_file.relative_to(ROOT))]
    source_file = cache / "forge_gradle/minecraft_user_repo/mcp/1.20.1-20230612.114412/joined/patch/output.jar"
    with ZipFile(resource_file) as assets, ZipFile(source_file) as source:
        meshes, entries, src = read_models(assets, source)
    geometry = json.loads((OLD / "turn-geometry/t35-guard-turn-geometry.json").read_bytes())
    assert pin(STANCES)["sha256"] == geometry["sha256_csv"]
    roster = ROOT/"src/main/java/com/dynasty/army/ArmyRoster.java"
    for pattern in ('{x*=1.5;z+=Math.abs(x)*.45;}', '{x*=1.7;z*=1.3;}', '{x=(index-4)*2.3;z=3;}',
                    'radius=5+(index/9)*2.5;x=Math.cos(a)*radius;z=Math.sin(a)*radius;'):
        assert pattern in roster.read_text()
    rows, hand_origin, layout_projection = guard_frames(meshes)
    assert len(rows) == 5616
    mins = []
    for spacing in sorted({r["spacing"] for r in rows},key=float,reverse=True):
        ways = [r for r in rows if r["spacing"] == spacing]
        mins.append(summarize_pairs(ways, spacing=float(spacing)))
    assert mins[-1]["zero_item_body_bounds"] > 0 and mins[-1]["zero_item_item_bounds"] > 0
    output = HERE/"t35-guard-weapon-clearance.csv"
    with output.open("w", newline="") as f:
        writer = csv.DictWriter(f, rows[0].keys(), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    report = {"status": "ADJACENT_NEUTRAL_ITEM_BOUNDS_AND_RETAINED_STOPS",
              "standing_guards": pin(STANCES), "resources": pin(resource_file), "item_source": pin(source_file),
              "resource_entries": entries, "source_entries": src, "hand_basis_control": validate_grip_axis(),
              "hand_origin_control": hand_origin, "roster_source": pin(roster),
              "settled_layout_projection": {"scope": "fixed roots at actual authored slots; reuses GUARD turn poses",
                                            "layouts": layout_projection},
              "per_spacing": mins, "csv": pin(output), "retained_nonpaid_positions": retained_stationarity(),
              "settled_scripts": settled_scripts(), "current_paid_native_turn_sequences_observed": 0}
    (HERE/"t35-guard-weapon-clearance.json").write_text(json.dumps(report, indent=2)+"\n")
    print("Adjacent fixed-spacing samples:", len(rows), "Weapon crossings:",
          [r["item_mesh_intersection_frames"] for r in mins])
    print("Projected layouts:", [r["closest_item_body"]["item_body_gap_bound"] for r in layout_projection])


if __name__ == "__main__":
    main()
