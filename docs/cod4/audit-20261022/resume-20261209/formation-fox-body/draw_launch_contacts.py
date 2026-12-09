"""Overlay silhouettes and recorded spawn points on current cuboid poses."""

import json
from itertools import product

import numpy as np
from PIL import Image, ImageChops, ImageDraw

from draw_formation_feet import BACKGROUND, PANEL, MUTED, RIGHT, LEFT, label
from read_fox_split import ASSETS, HERE, ID, ROOT, Pose, bones, read
from read_mechanist_launch import BODIES, MECH


def load_rig(identifier, geo, animation):
    base = ROOT / "src/main/resources"
    rig = bones((base / geo).read_bytes())
    data = json.loads((base / animation).read_bytes())["animations"]
    return rig, {name.removeprefix(f"animation.{identifier}."): clip["bones"] for name, clip in data.items()}


def project(points, axes, center, scale):
    """The projected coordinates are in display order, horizontal then vertical up."""
    return np.asarray(points) @ axes.T * [scale, -scale] + center


def silhouette(size, pose, names, center, axes, scale, offset=(0, 0, 0)):
    mask = Image.new("L", size)
    draw = ImageDraw.Draw(mask)
    # Each filled side contributes to the silhouette. Shared edges merge within a single mask.
    index = list(product(range(2), repeat=3))
    ring = [0, 1, 3, 2]
    for name in names:
        for box in pose.parts[name]:
            points = project(box.vertices + offset, axes, center, scale)
            for direction, value in product(range(3), range(2)):
                face = [i for i, v in enumerate(index) if v[direction] == value]
                draw.polygon([tuple(points[face[j]]) for j in ring], fill=255)
    return mask


def mix(first, second):
    view = Image.new("RGB", first.size, PANEL)
    view.paste(RIGHT, mask=first)
    view.paste(LEFT, mask=second)
    view.paste("#f091a2", mask=ImageChops.multiply(first, second))
    return view


def cross(draw, point, color):
    x, y = point
    draw.line((x - 5, y, x + 5, y), fill=color, width=2)
    draw.line((x, y - 5, x, y + 5), fill=color, width=2)


def main():
    canvas = Image.new("RGB", (1200, 720), BACKGROUND)
    draw = ImageDraw.Draw(canvas)
    label(draw, (26, 16), "Current boss bodies at the archived launch spacings", 26)
    label(draw, (27, 51), "Model-space projections at one scale. Outlines come from the actual current cuboids.", 17, MUTED)
    rig, clips = load_rig(ID, ASSETS["geometry"], ASSETS["animation"])
    data = read(HERE / "t36-fox-split.json")["current_offline_body"]
    scenarios = (
        ("First split / age 6 / gap 0.50", 6, "observed_first_split_relative"),
        ("Second split / age 10 / gap 2.05", 10, "observed_second_split_near_relative"),
        ("Separation control / age 6 / gap 12", 6, "twelve_block_negative_control"),
    )
    top = np.array([[1, 0, 0], [0, 0, 1]])
    size, scale = (372, 208), 1.08
    for i, (title, age, key) in enumerate(scenarios):
        pos = (26 + 388 * i, 119)
        delta = 16 * np.array(data["offsets_blocks"][key])
        center = [size[0] / 2 - delta[0] * scale / 2, 102]
        fox = Pose(rig, clips["split"], age)
        decoy = Pose(rig, clips["idle"], 20)
        a = silhouette(size, fox, rig, center, top, scale)
        b = silhouette(size, decoy, rig, center, top, scale, delta)
        panel = mix(a, b)
        pd = ImageDraw.Draw(panel)
        cross(pd, center, "#f6ffff")
        cross(pd, project(delta, top, center, scale), "#493923")
        label(draw, (pos[0], 92), title, 17)
        canvas.paste(panel, pos)
    label(draw, (26, 339), "Fox top views", 17)
    label(draw, (160, 339), "True body", 17, RIGHT)
    label(draw, (278, 339), "Decoy", 17, LEFT)
    label(draw, (369, 339), "Projected overlap", 17, "#f091a2")

    rig, clips = load_rig(MECH, BODIES["geo"], BODIES["animation"])
    data = read(HERE / "t36-mechanist-launch.json")["current_surfaces_under_old_root_positions"]
    side = np.array([[1, 0, 0], [0, 1, 0]])
    options = (
        ("Spiders / birth, age 20", "spiders", 20, "#f091a2"),
        ("Spiders / archived age 27", "spiders", 27, "#f091a2"),
        ("Wheels / nominal birth, age 10", "wheels", 10, "#f091a2"),
    )
    structure = [b for b in rig if b in ("chassis", "drive_shaft", "boiler", "pilot")]
    base = [b for b in rig if b not in structure]
    for i, (title, clip, age, color) in enumerate(options):
        pos = (26 + 388 * i, 414)
        panel = Image.new("RGB", size, PANEL)
        center = (size[0] / 2, 169)
        pose = Pose(rig, clips[clip], age)
        panel.paste("#50626c", mask=silhouette(size, pose, base, center, side, scale))
        panel.paste(RIGHT, mask=silhouette(size, pose, structure, center, side, scale))
        pd = ImageDraw.Draw(panel)
        for r in data:
            if r["clip"] == clip and r["skill_age"] == age and r.get("lateral_model_sign", 1) == 1:
                point = project(np.array(r["relative_model_xyz_blocks"]) * 16, side, center, scale)
                cross(pd, point, color)
        label(draw, (pos[0], 386), title, 17)
        canvas.paste(panel, pos)
    label(draw, (26, 635), "Mechanist front projection", 17)
    label(draw, (266, 635), "Chassis assembly", 17, RIGHT)
    label(draw, (440, 635), "Summon root  +", 17, "#f091a2")
    label(draw, (26, 678), "Crosses show summon origins or checkpoint positions. Exact 3D measurements are in the JSON receipt.", 16, MUTED)
    canvas.save(HERE / "t36-boss-launch-contacts.png", optimize=True)


if __name__ == "__main__":
    main()
