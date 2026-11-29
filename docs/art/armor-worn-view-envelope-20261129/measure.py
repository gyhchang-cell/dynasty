"""Read-only texture study of the Xuantian gem's projected hat-face footprint."""
import hashlib
import json
import math
import re
from pathlib import Path
from zipfile import ZipFile

from PIL import Image, ImageDraw

DEST = Path(__file__).resolve().parent
ROOT = DEST.parents[2]
PRIOR = ROOT / "docs/art/armor-five-slot-provenance-20261126/xuantian-layer-depth.json"
LAYER = ROOT / "src/main/java/com/dynasty/client/DivineArmorLightLayer.java"
VIEWS = ((0, 0), (-45, 0), (45, 0), (0, -20), (0, 20),
         (-45, -20), (45, -20), (-45, 20), (45, 20))
STRESS_VIEWS = ((-60, -30), (60, -30), (-60, 30), (60, 30))


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def clip(points, axis, edge, sign):
    output = []
    for a, b in zip(points, points[1:] + points[:1]):
        start = sign * (a[axis] - edge)
        end = sign * (b[axis] - edge)
        if start >= 0:
            output.append(a)
        if (start >= 0) != (end >= 0):
            weight = start / (start - end)
            output.append(tuple(x + (y - x) * weight for x, y in zip(a, b)))
    return output


def intersects(polygon, x, y):
    for axis, edge, sign in ((0, x, 1), (0, x + 1, -1), (1, y, 1), (1, y + 1, -1)):
        polygon = clip(polygon, axis, edge, sign)
    area = sum(a[0] * b[1] - a[1] * b[0]
               for a, b in zip(polygon, polygon[1:] + polygon[:1]))
    return abs(area) > 1e-10


def footprint(x, y, z, radius, plane, axis_center, units, yaw, pitch):
    yaw, pitch = map(math.radians, (yaw, pitch))
    depth = z - plane
    x += depth * math.tan(yaw)
    y += depth * math.tan(pitch) / math.cos(yaw)
    u = axis_center[0] + x * units
    v = axis_center[1] + y * units
    r = radius * units
    polygon = [(u, v - r), (u - r, v), (u, v + r), (u + r, v)]
    cells = [(a, b) for b in range(8, 16) for a in range(40, 48)
             if intersects(polygon, a, b)]
    return polygon, cells


def main():
    previous = json.loads(PRIOR.read_bytes())
    texture_path = ROOT / previous["texture"]["path"]
    contract_path = ROOT / previous["uv_contract"]["path"]
    assert sha(LAYER) == previous["overlay"]["sha256"]
    assert sha(texture_path) == previous["texture"]["sha256"]
    assert sha(contract_path) == previous["uv_contract"]["sha256"]
    contract = json.loads(contract_path.read_bytes())
    native = {}
    for name in ("HumanoidModel", "ModelPart", "LayerDefinitions"):
        source = contract["sources"][name]
        with ZipFile(source["jar"]) as archive:
            raw = archive.read(source["entry"])
        assert hashlib.sha256(raw).hexdigest() == source["sha256"], name
        native[name] = raw.decode()
    assert 'addBox(-4.0F, -8.0F, -4.0F, 8.0F, 8.0F, 8.0F, p_170682_.extend(0.5F))' in native["HumanoidModel"]
    assert 'OUTER_ARMOR_DEFORMATION = new CubeDeformation(1.0F)' in native["LayerDefinitions"]
    assert 'new ModelPart.Vertex(f, p_273777_, p_273748_' in native["ModelPart"]
    assert 'new ModelPart.Vertex(f, f1, p_273748_' in native["ModelPart"]
    hat = next(f for f in contract["parts"]["hat"]["faces"] if f["direction"] == "NORTH")
    u0, v0, u1, v1 = hat["rect"]
    dilation = contract["deformation"]["outer"] + contract["deformation"]["hat_addition"]
    side_px = contract["parts"]["hat"]["size"][0] + 2 * dilation
    units = 16 * (u1 - u0) / side_px
    # ModelPart puts the north-face V minimum at local Y=-8-dilation.
    # The Y origin is the bottom of the undeformed head, not the face center.
    center = ((u0 + u1) / 2, v0 + (8 + dilation) * (v1 - v0) / side_px)
    args = re.search(r"m\.head,([^,]+),([^,]+),([^,]+),([^,]+),pulse", LAYER.read_text())
    x, y, z, radius = [float(value.rstrip("f")) for value in args.groups()]
    plane = -(side_px / 2) / 16
    assert plane == previous["bounds"]["hat"]["z"]
    image = Image.open(texture_path).convert("RGBA")
    scale = 14
    panel = (8 * scale + 12, 8 * scale + 26)
    sheet = Image.new("RGB", (3 * panel[0], 3 * panel[1]), "#d6d9dc")
    ink = ImageDraw.Draw(sheet)
    rows = []
    for i, (yaw, pitch) in enumerate((*VIEWS, *STRESS_VIEWS)):
        poly, cells = footprint(x, y, z, radius, plane, center, units, yaw, pitch)
        rows.append({"yaw_degrees": yaw, "pitch_degrees_model_y_down": pitch,
                     "polygon": poly, "intersected_texels": [list(c) for c in cells],
                     "all_opaque": all(image.getpixel(c)[3] == 255 for c in cells)})
        if i >= len(VIEWS):
            continue
        left = (i % 3) * panel[0] + 6
        top = (i // 3) * panel[1] + 20
        patch = image.crop(tuple(hat["rect"])).resize((8 * scale, 8 * scale), Image.Resampling.NEAREST)
        sheet.paste(patch, (left, top), patch)
        ink.text((left, top - 17), f"yaw {yaw:+}  pitch {pitch:+}", fill="#202830")
        for a, b in cells:
            cx, cy = left + (a - u0) * scale, top + (b - v0) * scale
            ink.rectangle((cx, cy, cx + scale - 1, cy + scale - 1), outline="#ffb950")
        contour = [(left + (u - u0) * scale, top + (v - v0) * scale) for u, v in poly]
        ink.line([*contour, contour[0]], fill="#c9ffff", width=2)
    union = {tuple(c) for row in rows[:len(VIEWS)] for c in row["intersected_texels"]}
    stress_union = {tuple(c) for row in rows[len(VIEWS):] for c in row["intersected_texels"]}
    front = {tuple(c) for c in rows[0]["intersected_texels"]}
    assert all(row["all_opaque"] for row in rows)
    sheet.save(DEST / "xuantian-hat-front-projection.png")
    (DEST / "xuantian-angle-readback.json").write_text(json.dumps({
        "scope": "Orthographic projection in head-local coordinates for nine regular and four stress directions, front hat plane only.",
        "inputs": {str(p.relative_to(ROOT)): sha(p) for p in (LAYER, PRIOR, texture_path, contract_path)},
        "native_sources": {name: contract["sources"][name] for name in native},
        "north_face_uv_axes": {
            "model_x": [-5.5, 5.5], "mapped_u": [40, 48],
            "model_y_down": [-9.5, 1.5], "mapped_v": [8, 16]
        },
        "prior_front_hat_uv_envelope": previous["bounds"]["hat"]["uv_texel_bounds"],
        "hat_front_uv": hat["rect"], "hat_plane_z": plane, "gem_z": z,
        "sampled_views": rows[:len(VIEWS)], "union_texels": sorted(union),
        "additional_to_front": sorted(set(union) - front),
        "stress_views": rows[len(VIEWS):], "stress_additional_texels": sorted(stress_union - union),
        "game_verified": False, "production_changed": False
    }, indent=2) + "\n")


if __name__ == "__main__":
    main()
