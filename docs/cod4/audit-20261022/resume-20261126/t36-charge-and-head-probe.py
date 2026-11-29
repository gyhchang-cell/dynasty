"""Inspect packaged motion keyframes through the existing offline model transforms."""
import hashlib
import json
from pathlib import Path
import sys
import zipfile

import numpy as np

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT / "tools/art/boss-forms"))
from ground import matrices, r


def fingerprint(data):
    return hashlib.sha256(data).hexdigest()


def load_actor(jar, name):
    geo_key = f"assets/dynasty/geo/boss_forms/{name}.geo.json"
    anim_key = f"assets/dynasty/animations/boss_forms/{name}.animation.json"
    paths = [ROOT / "src/main/resources" / key for key in (geo_key, anim_key)]
    data = [p.read_bytes() for p in paths]
    assert [jar.read(key) for key in (geo_key, anim_key)] == data
    geo, anim = map(json.loads, data)
    return paths, geo["minecraft:geometry"][0]["bones"], anim["animations"]


def find_subtree(bones, name):
    result = {name}
    for bone in bones:
        if bone.get("parent") in result:
            result.add(bone["name"])
    return result


def sample(jar, actor, motion, ages, selector):
    paths, bones, clips = load_actor(jar, actor)
    name = f"animation.{actor}.{motion}"
    selected = [bone["name"] for bone in bones if selector(bone["name"])]
    assert selected
    frames = []
    for age in ages:
        mesh = r.geometry(actor, name, age, geo_path=paths[0], animation_path=paths[1])
        world = matrices(bones, clips[name]["bones"], age / 20)
        probes = {}
        for bone in selected:
            region = find_subtree(bones, bone)
            vertices = np.concatenate([v for v, _, k in mesh if k in region])
            probes[bone] = {
                "pivot": np.round(world[bone][:3, 3] / 16, 7).tolist(),
                "lowest_y": round(float(vertices[:, 1].min() / 16), 7),
            }
        frames.append({"skill_age": age, "bones": probes})
    return {"assets": {str(p.relative_to(ROOT)): fingerprint(p.read_bytes()) for p in paths},
            "clip": name, "samples": frames}


def main():
    receipt = ROOT / "docs/cod4/audit-20261022/resume-20261123/t36-elite-three-rebuilt.json"
    build = json.loads(receipt.read_bytes())["inputs"]["rebuilt"]
    assert fingerprint((ROOT / build["path"]).read_bytes()) == build["sha256"]
    with zipfile.ZipFile(ROOT / build["path"]) as jar:
        charge = sample(jar, "pilin_zhijinwu", "charge", range(14, 35),
                        lambda key: key.endswith("_sole"))
        throw = sample(jar, "xianzhen_duantoujiang", "throw", [0, 12, 19, 20, 21, 30, 49],
                       lambda key: key in {"bound_head", "forearm_1"})
    for row in charge["samples"]:
        # Idealized straight, collision-free server movement after this tick.
        travel = .5 * min(16, max(0, row["skill_age"] - 15))
        row["fixture_actor_forward_after_move"] = travel
        for probe in row["bones"].values():
            probe["fixture_world_forward"] = round(travel - probe["pivot"][2], 7)
    print(json.dumps({"rebuilt": build, "charge": charge, "throw": throw,
                      "coordinate_limits": "Model blocks, model forward -Z; server translation is an illustrative open fixture, not an observed entity."},
                     indent=2))


if __name__ == "__main__":
    main()
