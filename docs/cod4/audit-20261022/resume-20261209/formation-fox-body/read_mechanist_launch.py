"""Compare same-actor historical launch positions with the six-legged body's authored pose."""

import json
import re
from uuid import UUID
from zipfile import ZipFile

import numpy as np

from read_fox_split import ARCHIVES, HERE, ROOT, REBUILD, RELEASE, Pose, bones, digest, lookup, read, reference, vector


MECH = "qianji_bailian_yanshi"
BODIES = {
    "geo": f"assets/dynasty/geo/boss_forms/{MECH}.geo.json",
    "animation": f"assets/dynasty/animations/boss_forms/{MECH}.animation.json",
}
BASE = "local-20261011-mechanist-"
NATIVE = ARCHIVES / (BASE + "combat-network22")
RESUMED = ARCHIVES / (BASE + "combat-network22-resume")
WHEEL_ARCHIVE = ARCHIVES / (BASE + "combat-network18")
VISUAL = ARCHIVES / (BASE + "entries-network14")
CLASSES = tuple(f"com/dynasty/blueprint/elite/{n}.class" for n in
                ("Mechanist", "MechanistWheel", "ClockworkSpider", "EliteContent"))


def summon(raw):
    tag = raw["nbt"]
    owner = re.search(r"\bOwner:\[I;([^\]]+)\]", tag)[1]
    owner_id = UUID(hex="".join(f"{int(v) & 0xffffffff:08x}" for v in owner.split(",")))
    return {
        "id": raw["id"], "uuid": raw["uuid"], "owner": str(owner_id),
        "born": int(re.search(r"\bBorn:(\d+)L", tag)[1]),
        "position": vector(re.search(r"\bPos:(\[[^\]]+\])", tag)[1]),
        "velocity": vector(re.search(r"\bMotion:(\[[^\]]+\])", tag)[1]),
    }


def actor_sample(entry):
    actor = entry["actor"]
    dx, dz = (float(re.search(rf"\bD{axis}:([^d,]+)d", actor["attack"])[1]) for axis in "XZ")
    row = {"tick": entry["tick"], "age": entry["tick"] - actor["start"], "skill": actor["skill"],
           "position": vector(actor["position"]), "horizontal_target_direction": [dx, dz],
           "phase": actor["phase"], "actor_uuid": actor["uuid"], "runtime_id": actor["entityId"],
           "initialized_frames": re.search(r"\bFired:\[I;([^\]]*)\]", actor["attack"])[1]}
    for raw in entry.get("summons", []):
        value = summon(raw)
        assert value["owner"] == actor["uuid"]
        row.setdefault("summons", []).append(value)
    return row


def archived_samples():
    front = NATIVE / "host/combat.json"
    checkpoint = NATIVE / "host/checkpoint.json"
    resume = RESUMED / "host/first-native-tick.json"
    wheel = WHEEL_ARCHIVE / "host/combat.json"
    release = [r for r in read(front)["samples"] if r["actor"]["skill"] == 323 and r["tick"] >= 563]
    assert [r["tick"] for r in release] == [563, 567, 571, 575, 579, 583]
    spider = [actor_sample(r) for r in (*release, read(checkpoint), read(resume))]
    assert len({r["actor_uuid"] for r in spider}) == 1 and len(spider[5]["summons"]) == 4
    assert all(not r.get("summons") for r in spider[:5]) and spider[5]["initialized_frames"] == "20"
    assert {r["uuid"] for r in spider[5]["summons"]} == {r["uuid"] for r in spider[6]["summons"]}
    assert spider[5]["position"] == spider[6]["position"] == spider[7]["position"]
    assert read(resume)["actor"]["attack"] == read(checkpoint)["actor"]["attack"]
    wheels = [actor_sample(r) for r in read(wheel)["samples"]
              if r["actor"]["skill"] == 322 and any("wheel" in s["id"] for s in r["summons"])]
    assert [(r["age"], len(r["summons"])) for r in wheels] == [(11, 2), (12, 1)]
    assert len({r["actor_uuid"] for r in wheels}) == 1
    assert len({c["uuid"] for r in wheels for c in r["summons"]}) == 3
    assert all(r["initialized_frames"] == "10" for r in wheels)
    pairs = []
    for stage, filename in ((5, "net-contact"), (7, "wheels-outgoing"), (8, "wheels-returning"),
                            (9, "spiders-tell"), (10, "spiders-launched")):
        raw = []
        for side in ("host", "peer"):
            state = VISUAL / side / f"{stage:02d}-state.json"
            data = read(state)
            image = VISUAL / side / f"{stage:02d}-mechanist-{filename}.png"
            raw.append({**data, "age": data["clientTime"] - data["start"],
                        "state_file": reference(state), "original_image": reference(image)})
        assert raw[0]["entityUUID"] == raw[1]["entityUUID"] and raw[0]["age"] == raw[1]["age"]
        pairs.append(raw)
    assert len({pair[0]["entityUUID"] for pair in pairs}) == len(pairs)
    assert pairs[-1][0]["phase"] == "RECOVERY" and pairs[-1][1]["phase"] == "ACTIVE"
    return spider, wheels, pairs, [reference(p) for p in (front, checkpoint, resume, wheel,
            WHEEL_ARCHIVE / "host/FAIL.txt", WHEEL_ARCHIVE / "peer/FAIL.txt")]


def model_point(sample, position):
    x, y, z = np.array(position) - sample["position"]
    dx, dz = sample["horizontal_target_direction"]
    dx, dz = np.array([dx, dz]) / np.hypot(dx, dz)
    return 16 * np.array([-dz * x + dx * z, y, -(dx * x + dz * z)])


def signed_distance(box, point):
    edges = box.edges
    extent = np.linalg.norm(edges, axis=1) / 2
    basis = edges / (2 * extent[:, None])
    assert np.allclose(basis @ basis.T, np.eye(3), atol=1e-7)
    planes = np.abs(basis @ (point - box.center)) - extent
    return float(np.linalg.norm(np.maximum(planes, 0)) + min(0, planes.max())) / 16


def surface(pose, point, names):
    """Closest cuboid surface if exterior; deepest containing cuboid if interior."""
    value, bone, cube = min((signed_distance(box, point), name, i)
                            for name in names for i, box in enumerate(pose.parts[name]))
    return {"bone": bone, "cube": cube, "signed_distance_blocks": round(value, 6)}


def current_and_archived(spider, wheels, pairs, sources):
    packs = (RELEASE, REBUILD, ROOT / "build/libs/dynasty-1.4.0.jar")
    payloads, verified = {}, {}
    for jar in packs:
        with ZipFile(jar) as z:
            content = {p: z.read(p) for p in (*BODIES.values(), *CLASSES)}
        assert not payloads or payloads == content, jar
        payloads = content
        verified[str(jar.relative_to(ROOT))] = {p: digest(data) for p, data in content.items()}
    for p in BODIES.values():
        assert payloads[p] == (ROOT / "src/main/resources" / p).read_bytes()
    old = {}
    for directory in (NATIVE, RESUMED, WHEEL_ARCHIVE, VISUAL):
        manifest = directory / "native-runtime-manifest.json"
        members = lookup(manifest)
        assert not set(members) & set(BODIES.values())
        compared = {p: {"original": members[p], "current": digest(payloads[p])}
                    for p in CLASSES if p in members}
        old[directory.name] = {"manifest": reference(manifest), "actor_classes": compared}
    rig = bones(payloads[BODIES["geo"]])
    anim = json.loads(payloads[BODIES["animation"]])["animations"]
    solids = [name for name in rig if name in ("chassis", "pilot", "boiler", "drive_shaft")]
    arms = [name for name in rig if name.startswith(("manipulator_", "tool_"))]
    supports = [name for name in rig if name.startswith(("outrigger_", "link_"))]
    launch = []
    for clip, archive_rows in (("spiders", spider[5:7]), ("wheels", wheels)):
        channels = anim[f"animation.{MECH}.{clip}"]["bones"]
        for row in archive_rows:
            pose = Pose(rig, channels, row["age"])
            for child in row["summons"]:
                for mirror in (1, -1):
                    point = model_point(row, child["position"]) * np.array([mirror, 1, 1])
                    launch.append({
                        "clip": clip, "skill_age": row["age"], "summon_age": row["tick"] - child["born"],
                        "summon_uuid": child["uuid"], "relative_model_xyz_blocks": (point / 16).tolist(),
                        "lateral_model_sign": mirror, "central_structure": surface(pose, point, solids),
                        "manipulator_or_tool": surface(pose, point, arms),
                        "support_structure": surface(pose, point, supports),
                    })
        # Position well outside the body checks the distance sign.
        assert surface(pose, np.array([160., 100., 160.]), solids)["signed_distance_blocks"] > 0
    wheel_release = Pose(rig, anim[f"animation.{MECH}.wheels"]["bones"], 10)
    for side in (-1, 1):
        point = 16 * np.array([side * .9, .2, 0])
        launch.append({"clip": "wheels", "skill_age": 10, "summon_age": 0,
                       "current_source_nominal_birth": True, "relative_model_xyz_blocks": (point / 16).tolist(),
                       "central_structure": surface(wheel_release, point, solids),
                       "manipulator_or_tool": surface(wheel_release, point, arms),
                       "support_structure": surface(wheel_release, point, supports)})
    return {
        "original_spider_same_actor": spider, "original_wheel_separate_actor": wheels,
        "old_dual_view_fixtures": pairs, "original_archives": old, "original_sources": sources,
        "byte_exact_current_members": verified, "current_surfaces_under_old_root_positions": launch,
        "limits": [
            "The original wheel status archive failed its client view. Its sampled server position is not a visual success.",
            "Each dual-view stage uses a fresh fixture; no chain from outgoing to returning is implied.",
            "The signed score tests the summon root against visible cuboid volumes in a reconstructed frame, not a hitbox or a depth-buffer frame.",
            "A negative score inside a chassis or a foot is a cue to inspect launch visibility under the current renderer.",
        ],
    }


if __name__ == "__main__":
    result = current_and_archived(*archived_samples())
    (HERE / "t36-mechanist-launch.json").write_text(json.dumps(result, indent=2, sort_keys=True) + "\n")
