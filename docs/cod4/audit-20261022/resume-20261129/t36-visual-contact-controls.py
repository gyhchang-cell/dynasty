"""Compare released visual geometry to local, scripted wall and terrain controls."""
import csv
import hashlib
import io
import itertools
import json
import math
from pathlib import Path
import runpy
import zipfile

import numpy as np
from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
AUDIT = HERE.parent
PRIOR = AUDIT / "resume-20261126"
BASE = runpy.run_path(str(PRIOR / "t36-boss-contact-probe.py"))
REBUILD = BASE["REBUILD"]
ASSETS = ROOT / "src/main/resources/assets/dynasty"
JAVA = ROOT / "src/main/java/com/dynasty/blueprint/elite"
HISTORY = ROOT / "docs/art/creature-mc-v35"
ELITE = "blueprint/elite"
GORILLA = "hanshan_tongjia_juyuan"
JUDGE = "qingdeng_panguan_guichai"
STROKE = "judge_ink_stroke"


def sha(data):
    return hashlib.sha256(data).hexdigest()


def digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def rounded(n):
    return round(float(n), 7)


def resource_paths(name):
    return [f"geo/{ELITE}/{name}.geo.json", f"animations/{ELITE}/{name}.animation.json"]


def resource_bindings(jar):
    historical_manifest = json.loads((HISTORY / "runtime-manifest.json").read_bytes())["resources"]
    files = [*resource_paths(GORILLA), *resource_paths(JUDGE), *resource_paths(STROKE),
             *(f"textures/entity/{ELITE}/{name}.png" for name in (GORILLA, JUDGE))]
    bindings = {}
    for path in files:
        key = f"assets/dynasty/{path}"
        data = jar.read(key)
        h = sha(data)
        assert h == digest(ASSETS / path), path
        historical = historical_manifest.get(key)
        if path not in resource_paths(STROKE):
            assert h == historical, path
        bindings[key] = {"current": h, "v35": historical, "v35_exact_match": h == historical}
    return bindings


def stroke_controls(geo, anim, atlas):
    # Root scale is applied in the runtime renderer, while yaw is set by launch.
    root, = geo["minecraft:geometry"][0]["bones"]
    assert root["name"] == "root" and root["pivot"] == [0, 0, 0]
    assert not anim["animations"][f"animation.{STROKE}.idle"]["bones"]
    vertices = []
    for cube in root["cubes"]:
        texels = []
        for face in cube["uv"].values():
            u, v = face["uv"]
            du, dv = face["uv_size"]
            texels.append(atlas.crop((u, v, u + du, v + dv)).getchannel("A").getextrema())
        assert all(bits == (255, 255) for bits in texels)
        for corner in itertools.product((0, 1), repeat=3):
            vertices.append([(cube["origin"][i] + corner[i] * cube["size"][i]) / 16
                             * (-1 if i in (0, 2) else 1) for i in range(3)])
    vertices = np.asarray(vertices)
    assert (vertices.min(axis=0) == [-.25, 0, 0]).all()
    assert (vertices.max(axis=0) == [.25, .3125, 5.5]).all()

    rows = []
    for panel in ("front_z", "side_x"):
        for yaw in (0, 10, 20):
            a = math.radians(yaw)
            forward = np.array([-math.sin(a), 0, math.cos(a)])
            right = np.array([math.cos(a), 0, math.sin(a)])
            normal = np.array([0, 0, 1]) if panel == "front_z" else np.array([-1, 0, 0])
            approach = float(forward @ normal)
            if approach <= 0:
                continue
            length = 5.5
            # The plane positions are expressed as centre-ray distances, and
            # represent filled vertical walls, not single-cell colliders.
            for age, (state, hit) in enumerate((("open", None), ("wall_added", 3.0),
                                                  ("wall_removed", None), ("wall_moved_closer", 1.3))):
                length = min(length, 5.5 if hit is None else max(0, hit - .05))
                scaled = vertices[:, 0, None] * right + vertices[:, 2, None] * (length / 5.5) * forward
                tip = length * forward
                extent = float((scaled @ normal).max())
                depth = None if hit is None else rounded(extent - hit * approach)
                if hit is not None:
                    assert abs(float(tip @ normal) - hit * approach + .05 * approach) < 1e-7
                rows.append({"wall_plane": panel, "yaw": yaw, "sample": age, "state": state,
                             "ray_wall_distance": hit, "synced_length": rounded(length),
                             "center_clearance": None if hit is None else rounded(hit * approach - tip @ normal),
                             "furthest_render_corner_past_wall": depth})
    return rows


def hull(points):
    def det(a, b, c):
        return (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])

    def half(points):
        chain = []
        for point in points:
            while len(chain) >= 2 and det(chain[-2], chain[-1], point) <= 1e-10:
                chain.pop()
            chain.append(point)
        return chain

    values = sorted(set(map(tuple, points)))
    return half(values)[:-1] + half(reversed(values))[:-1]


def in_cell(poly, cell):
    # Clip the projected knuckle hull to the one-block excavation cell.
    for axis, sign, edge in ((0, 1, cell[0]), (0, -1, cell[0] + 1),
                            (1, 1, cell[1]), (1, -1, cell[1] + 1)):
        clipped = []
        for a, b in zip(poly[-1:] + poly[:-1], poly):
            da, db = (a[axis] - edge) * sign, (b[axis] - edge) * sign
            if (da >= 0) != (db >= 0):
                t = da / (da - db)
                clipped.append(tuple(a[i] + (b[i] - a[i]) * t for i in range(2)))
            if db >= 0:
                clipped.append(b)
        poly = clipped
    if len(poly) < 3:
        return 0.0
    return abs(sum(a[0] * b[1] - a[1] * b[0]
                   for a, b in zip(poly, poly[1:] + poly[:1]))) / 2


def gorilla_controls():
    geo, anim = [ASSETS / p for p in resource_paths(GORILLA)]
    old = json.loads((PRIOR / "t36-elite-motion-samples.json").read_bytes())["actors"]["BronzeGorilla"]["motions"]["smash"]
    ages = old["server_callback_ages"]
    assert ages == list(range(24, 81, 8))
    rows = []
    for n, age in enumerate(ages):
        selected = "right" if n % 2 == 0 else "left"
        points = {}
        other = "right" if selected == "left" else "left"
        other_tell = None
        for tag, sample in (("tell", age - 4), ("impact", age), ("recover", age + 1)):
            mesh = BASE["r"].geometry(GORILLA, old["clip"], sample, geo_path=geo, animation_path=anim)
            local = np.concatenate([p for p, _, bone in mesh if bone == f"{selected}_knuckles"])
            points[tag] = local * [-1, 1, -1] / 16
            opposite = np.concatenate([p for p, _, bone in mesh if bone == f"{other}_knuckles"])
            opposite = opposite * [-1, 1, -1] / 16
            if tag == "tell":
                other_tell = float(opposite[:, 1].min())
            elif tag == "impact":
                points["opposite"] = opposite
        for yaw in (0, 35, 90, 135, 225, 305):
            y = math.radians(yaw)
            rotation = np.array([[math.cos(y), -math.sin(y)], [math.sin(y), math.cos(y)]])
            for origin_x, origin_z in itertools.product((-.03, .31, .94), repeat=2):
                # Open path, 0.125 blocks advanced before each callback. Actual
                # pose matrices are reused when varying grid offsets and support.
                origin = np.array([origin_x, origin_z])
                origin += rotation @ np.array([0., (age - 23) * .125])
                hit = origin + rotation @ np.array([-.8 if n % 2 == 0 else .8, 1.2])
                cell = tuple(map(math.floor, hit))
                poly = hull(points["impact"][:, [0, 2]] @ rotation.T + origin)
                area = in_cell(poly, cell)
                opposite_poly = hull(points["opposite"][:, [0, 2]] @ rotation.T + origin)
                opposite_area = in_cell(opposite_poly, cell)
                for label, entity_y, surface_world_y in (
                    ("flat", 64., 64.), ("lower_slab_support", 64.5, 64.5),
                    ("fractional_height_airborne", 64.5, 64.)):
                    floor_y = math.floor(entity_y) - 1
                    knuckle_y = entity_y + float(points["impact"][:, 1].min())
                    # Compare to the displayed support plane. No terrain block
                    # destruction is executed and a slab is not on the allowlist.
                    rows.append({"age": age, "motion_side": selected, "opposite_side": other, "yaw": yaw, "start_x": origin_x,
                                 "start_z": origin_z, "support": label,
                                 "entity_x": rounded(origin[0]), "entity_y": entity_y, "entity_z": rounded(origin[1]),
                                 "break_cell_x": cell[0], "break_cell_y": floor_y, "break_cell_z": cell[1],
                                 "surface_y": surface_world_y, "knuckle_above_surface": rounded(knuckle_y - surface_world_y),
                                 "motion_side_hull_cell_overlap": rounded(area),
                                 "opposite_side_hull_cell_overlap": rounded(opposite_area),
                                 "opposite_tell_above_root": rounded(other_tell),
                                 "tell_knuckle_above_root": rounded(points["tell"][:, 1].min()),
                                 "recovery_knuckle_above_root": rounded(points["recover"][:, 1].min())})
    return rows


def save_csv(name, rows):
    with (HERE / name).open("w", newline="") as out:
        writer = csv.DictWriter(out, fieldnames=rows[0], lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def main():
    assert digest(REBUILD) == BASE["REBUILD_SHA256"]
    tests = {r"JudgeSpell.java": ("distanceTo(wall.getLocation())-.05", "Math.min(strokeLength(),length)"),
             r"client/LampJudgeRenderer.java": ("e.strokeLength()/5.5F", "e.getYRot()"),
             r"BronzeGorilla.java": ("scale(.125)", "scale(1.2)", "BlockPos.containing(point).below()")}
    for file, markers in tests.items():
        code = (JAVA / file).read_text()
        assert all(item in code for item in markers), file
    with zipfile.ZipFile(REBUILD) as jar:
        assets = resource_bindings(jar)
        code = {file: sha(jar.read(f"com/dynasty/blueprint/elite/{file}"))
                for file in ("JudgeSpell.class", "LampJudge.class", "BronzeGorilla.class",
                             "client/LampJudgeRenderer$SpellRenderer.class",
                             "client/LampJudgeRenderer$SpellRenderer$1.class", "client/BronzeGorillaRenderer.class")}
        geo, anim = [json.loads(jar.read("assets/dynasty/" + p)) for p in resource_paths(STROKE)]
        atlas = Image.open(io.BytesIO(jar.read(f"assets/dynasty/textures/entity/{ELITE}/{JUDGE}.png"))).convert("RGBA")
        stroke = stroke_controls(geo, anim, atlas)
    gorilla = gorilla_controls()
    assert len(gorilla) == 1296
    assert all(a["motion_side_hull_cell_overlap"] > 0 for a in gorilla)
    assert all(a["opposite_side_hull_cell_overlap"] == 0 for a in gorilla)
    assert all(a["tell_knuckle_above_root"] > 1 and a["opposite_tell_above_root"] < .002
               for a in gorilla if a["age"] >= 32)
    flats = [a for a in gorilla if a["support"] == "flat"]
    assert max(abs(a["knuckle_above_surface"]) for a in flats) < .002
    assert all(a["knuckle_above_surface"] > .49 for a in gorilla if a["support"] == "fractional_height_airborne")
    for panel, yaw, should_cross in (("front_z", 0, False), ("front_z", 20, True), ("side_x", 10, True)):
        rows = [a for a in stroke if (a["wall_plane"], a["yaw"]) == (panel, yaw)]
        assert rows[1]["synced_length"] == rows[2]["synced_length"] == 2.95
        assert (rows[1]["furthest_render_corner_past_wall"] > 0) == should_cross
    save_csv("t36-judge-stroke-wall-controls.csv", stroke)
    save_csv("t36-gorilla-ground-controls.csv", gorilla)
    gecko = ROOT / "build/ui-client-20261020-final/mods/geckolib-forge-1.20.1-4.8.4.jar"
    with zipfile.ZipFile(gecko) as lib:
        gecko_classes = {k: sha(lib.read(k)) for k in ("software/bernie/geckolib/renderer/GeoEntityRenderer.class",)}
    history = json.loads((HISTORY / "native-checks.json").read_bytes())
    outputs = {
        "status": "MODEL_GEOMETRY_AND_SCRIPTED_CONTROL_INPUTS_ONLY",
        "jar": {"path": str(REBUILD.relative_to(ROOT)), "sha256": BASE["REBUILD_SHA256"]},
        "bound_assets": assets, "jar_code_classes": code,
        "local_gecko": {"path": str(gecko.relative_to(ROOT)), "sha256": digest(gecko), "classes": gecko_classes},
        "source_inputs": {str(p.relative_to(ROOT)): digest(p) for p in [
            Path(__file__), *(JAVA / f for f in tests), JAVA / "LampJudge.java",
            JAVA / "LampJudgeGameTests.java", JAVA / "BronzeGorillaGameTests.java",
            PRIOR / "t36-elite-motion-samples.json", PRIOR / "t36-boss-contact-probe.py",
            ROOT / "tools/art/secondary-cuboid/review_models.py", HISTORY / "runtime-manifest.json",
            HISTORY / "native-checks.json",
        ]},
        "v35_images": {name: {
            "image": str((HISTORY / name / "native-action.png").relative_to(ROOT)),
            "sha256": digest(HISTORY / name / "native-action.png"),
            "sampled_ticks": history["entities"][name]["sampledTicks"],
        } for name in (GORILLA, JUDGE)},
        "stroke": {"rows": len(stroke), "worst_corner_past_plane": max(
            (r for r in stroke if r["furthest_render_corner_past_wall"] is not None),
            key=lambda r: r["furthest_render_corner_past_wall"])},
        "gorilla": {"rows": len(gorilla), "flat_controls": len(flats), "motion_side_overlaps": len(flats),
            "opposite_side_overlaps": 0, "minimum_motion_side_flat_hull_cell_overlap": min(
            flats, key=lambda r: r["motion_side_hull_cell_overlap"]),
            "maximum_flat_knuckle_height": max(r["knuckle_above_surface"] for r in flats)},
        "new_native_frames": 0, "game_starts": 0, "production_edits": 0,
    }
    (HERE / "t36-visual-contact-controls-summary.json").write_text(json.dumps(outputs, indent=2) + "\n")
    print(outputs["stroke"], outputs["gorilla"])


if __name__ == "__main__":
    main()
