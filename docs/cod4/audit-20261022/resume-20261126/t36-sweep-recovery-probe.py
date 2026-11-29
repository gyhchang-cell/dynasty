"""Read previously unsampled whip and wing cut windows from the private candidate."""
from importlib.util import module_from_spec, spec_from_file_location
from io import BytesIO
import json
import math
from pathlib import Path
import zipfile

import numpy as np

HERE = Path(__file__).resolve().parent
INV = spec_from_file_location("boss", HERE / "t36-boss-contact-probe.py")
boss = module_from_spec(INV)
INV.loader.exec_module(boss)


def whip_sample(bones, tracks, age):
    world = boss.matrices(bones, tracks, age / 20)
    pts = np.array([world[f"bone_whip_{i}"][:3, 3] for i in range(12)]) * [-1, 1, -1] / 16
    origin = np.array([27 / 16, 15 / 16, 0])
    angle = math.radians(max(-135, min(135, -135 + (age - 18) * 270 / 29)))
    direction = np.array([-math.sin(angle), 0, math.cos(angle)])
    along = (pts - origin) @ direction
    lateral = (pts - origin) @ np.array([direction[2], 0, -direction[0]])
    return {
        "age": age, "callback": age in range(18, 44, 5),
        "root_offset_blocks": boss.xyz(pts[0] - origin),
        "far_pivot_blocks": boss.xyz(pts[-1]),
        "far_pivot_in_damage_axes_along_height_lateral":
            boss.xyz(np.array([along[-1], pts[-1, 1] - origin[1], lateral[-1]])),
        "pivot_span_blocks": round(float(np.linalg.norm(pts[-1] - pts[0])), 6),
    }


def wing_sample(bones, tracks, age):
    world = boss.matrices(bones, tracks, age / 20)
    by_name = {bone["name"]: bone for bone in bones}
    origin = np.array([-2.8, 1.75, -.8125])
    tip = by_name["right_folding_rail_4"]
    probe = boss.point(world, tip, (-72, 29, 0))
    # This is a reference point in the outer rail's modeled cuboid, not an entity hit simulation.
    along, elevation, across = (probe - origin) * [-1, 1, 1]
    active = 24 <= age < 56
    epsilon = 1e-8  # Treat the authored endpoint at 1.7 blocks as on the inclusive boundary.
    return {
        "age": age, "active_query": active, "right_rail_probe": boss.xyz(probe),
        "right_rail_point_damage_axes": boss.xyz(np.array([along, elevation, across])),
        "rail_point_inside_raw_strip": bool(-epsilon <= along <= 1.7 + epsilon
                                            and abs(across) <= 1.05 + epsilon
                                            and abs(elevation) <= .25 + epsilon),
    }


def main():
    release = json.loads(boss.PRIVATE.read_text())
    file = boss.ROOT / release["package"]["path"]
    assert boss.file_sha(file) == release["package"]["sha256"]
    assert boss.file_sha(boss.REBUILD) == boss.REBUILD_SHA256
    with zipfile.ZipFile(file) as pack:
        blob = pack.read("overrides/mods/dynasty-1.4.0.jar")
    assert boss.sha(blob) == release["core_sha256"]
    report = {}
    with zipfile.ZipFile(BytesIO(blob)) as jar, zipfile.ZipFile(boss.REBUILD) as rebuild:
        for actor, suffix, atlas_suffix, clip, sample, end in (
            ("taoyan_zhishi", "", "_body", "whip", whip_sample, 88),
            ("taoyan_zhishi", "_phase2", "_body", "whip", whip_sample, 88),
            ("luban_yisha", "", "", "wing_cut", wing_sample, 72),
            ("luban_yisha", "_metal", "", "wing_cut", wing_sample, 72),
        ):
            form = actor + suffix
            bones, clips, metadata = boss.load_form(jar, rebuild, form, form + atlas_suffix)
            motion = clips[f"animation.{actor}.{clip}"]
            assert motion["animation_length"] * 20 == end
            report[form] = {"assets": metadata, "clip": clip,
                            "ages": [sample(bones, motion["bones"], age) for age in range(end)]}
    print(json.dumps({"private_pack": release["package"], "core_sha256": release["core_sha256"],
                      "coordinate_scope": "+Z facing, fixed actor; server strips have separate target padding and checks.",
                      "samples": report}, indent=2))


if __name__ == "__main__":
    main()
