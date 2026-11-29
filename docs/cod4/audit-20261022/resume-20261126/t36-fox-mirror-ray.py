"""Compare the static server beam envelope with the visible cuboids at each clip age."""
import json
from pathlib import Path
import zipfile

import numpy as np

from importlib.util import spec_from_file_location, module_from_spec

PARENT = Path(__file__).resolve().parent
spec = spec_from_file_location("motion_probe", PARENT / "t36-charge-and-head-probe.py")
probe = module_from_spec(spec)
spec.loader.exec_module(probe)


def inverse_box_segment(start, end, low, high):
    near, far = 0., 1.
    for origin, delta, lo, hi in zip(start, end - start, low, high):
        if abs(delta) < 1e-9:
            if origin < lo or origin > hi:
                return None
            continue
        a, b = sorted(((lo - origin) / delta, (hi - origin) / delta))
        near, far = max(near, a), min(far, b)
        if near > far:
            return None
    return [round(near, 6), round(far, 6)]


def segment_against_body(bones, channels, tick, start, end):
    world = probe.matrices(bones, channels, tick / 20)
    hits = []
    for bone in bones:
        pivot = np.array(bone["pivot"], float)
        for i, cube in enumerate(bone.get("cubes", [])):
            origin = np.array(cube["origin"], float)
            size = np.array(cube["size"], float)
            cube_pivot = np.array(cube.get("pivot", pivot), float)
            matrix = world[bone["name"]] @ probe.r.transform(
                cube_pivot - pivot, cube.get("rotation", [0, 0, 0])
            )
            inverse = np.linalg.inv(matrix)
            p = (inverse @ np.r_[start * 16, 1])[:3]
            q = (inverse @ np.r_[end * 16, 1])[:3]
            xsign = np.array([-1, 1, 1])
            a, b = (origin - cube_pivot) * xsign, (origin + size - cube_pivot) * xsign
            interval = inverse_box_segment(p, q, np.minimum(a, b), np.maximum(a, b))
            if interval is not None:
                hits.append({"bone": bone["name"], "cube": i, "segment_fraction": interval})
    return hits


def main():
    old = probe.ROOT / "docs/cod4/audit-20261022/resume-20261123/t36-current-rebuilt-art-and-attack.json"
    baseline = json.loads(old.read_bytes())
    build = baseline["inputs"]["current_jar"]
    jar_path = probe.ROOT / build["path"]
    assert probe.fingerprint(jar_path.read_bytes()) == build["sha256"]
    with zipfile.ZipFile(jar_path) as archive:
        paths, bones, anim = probe.load_actor(archive, "baimian_huxiangu")
    key = "animation.baimian_huxiangu.mirror"
    phases = []
    for tick in range(20, 52):
        z = -(tick - 20) * .35
        start = np.array([0, 1.3, z])
        end = start + np.array([0, 0, -.35])
        phases.append({"tick": tick, "segment": [start.round(6).tolist(), end.round(6).tolist()],
                       "model_cuboid_overlaps": segment_against_body(bones, anim[key]["bones"], tick, start, end)})
    print(json.dumps({"scope": "Fixed level gaze, modeled cuboid overlaps only, not server hit or block checks.",
                      "build": build, "assets": {str(p.relative_to(probe.ROOT)): probe.fingerprint(p.read_bytes()) for p in paths},
                      "model_axis": "mirrored art X, up +Y, forward -Z", "clip": key, "samples": phases}, indent=2))


if __name__ == "__main__":
    main()
