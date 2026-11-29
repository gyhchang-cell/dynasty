"""Render a compact diagram from the three offline T36 control tables."""
import csv
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).resolve().parent


def rows(name):
    with (HERE / name).open() as f:
        return list(csv.DictReader(f))


gorilla = rows("t36-gorilla-ground-controls.csv")
judge = rows("t36-judge-stroke-wall-controls.csv")
orb = rows("t36-alchemist-socket-controls.csv")
panel = Image.new("RGB", (1200, 688), "#151d24")
draw = ImageDraw.Draw(panel)
color = "#efe9db"
quiet = "#a8b7c3"
blue = "#6ec3ed"
gold = "#f0b361"
green = "#9ed6a9"
red = "#f38c90"
font = ImageFont.load_default(size=18)
small = ImageFont.load_default(size=15)
title = ImageFont.load_default(size=29)


def text(x, y, value, fill=color, style=font):
    draw.text((x, y), value, font=style, fill=fill)


def dot(x, y, fill):
    draw.ellipse((x-5, y-5, x+5, y+5), fill=fill)


text(36, 22, "T36 | Contact geometry controls", style=title)
text(36, 62, "Offline diagrams from released model resources and scripted inputs", quiet)
for x in (34, 426, 818):
    draw.rounded_rectangle((x, 108, x+348, 645), radius=10, outline="#374858", width=2)

text(55, 130, "Bronze Gorilla")
text(55, 168, "Body-relative knuckle height", quiet, small)
points = [r for r in gorilla if r["support"] == "flat" and r["yaw"] == "0"
          and float(r["start_x"]) == float(r["start_z"]) == .31]
for index, row in enumerate(points):
    x = 67 + 39 * index
    for f, s in (("tell_knuckle_above_root", gold), ("opposite_tell_above_root", blue)):
        shift = -4 if s == gold else 4
        draw.line((x+shift, 395, x+shift, 395-110*float(row[f])), fill=s, width=6)
    text(x-9, 414, row["age"], quiet, small)
draw.line((60, 396, 355, 396), fill=quiet)
text(56, 469, "Gold  |  striking side tell", gold, small)
text(56, 496, "Blue  |  opposite side tell", blue, small)
text(56, 564, "Floor overlap: 432 / 432 hits", green, small)
text(56, 590, "Wrong fist: 0 / 432 hits", red, small)

text(447, 130, "Lamp Judge")
text(447, 168, "Stroke mesh vs wall plane", quiet, small)
wall_rows = [next(r for r in judge if r["wall_plane"] == plane and r["yaw"] == yaw
                  and r["state"] == "wall_added")
             for plane, yaw in (("front_z", "0"), ("front_z", "20"), ("side_x", "10"))]
wall_x = 577
draw.line((wall_x, 242, wall_x, 461), fill=quiet, width=2)
text(wall_x-20, 210, "Wall", quiet, small)
for y, row, tag in zip((278, 353, 427), wall_rows, ("Front 0 deg", "Front 20 deg", "Side 10 deg")):
    text(452, y-23, tag, quiet, small)
    value = float(row["furthest_render_corner_past_wall"])
    tip = wall_x + 480 * value
    draw.line((wall_x-80, y+3, tip, y+3), fill=green if value <= 0 else red, width=6)
    dot(tip, y+3, green if value <= 0 else red)
    text(tip+8, y-8, f"{value:+.3f}", quiet, small)
text(447, 564, "Synced ray ends before wall", green, small)
text(447, 590, "Mesh can extend across it", red, small)

text(839, 130, "Alchemist")
text(839, 168, "Y/X projection at spawn", quiet, small)
first = [r for r in orb if r["orb_age"] == "0" and r["pitch"] == "0"]
for row, fill in zip(first, (gold, blue)):
    x0 = 994 + 183 * float(row["nozzle_x"])
    x1 = 994 + 183 * float(row["orb_visible_core_x"])
    y0 = 445 - 230 * (float(row["nozzle_y"]) - 1.3)
    y1 = 445 - 230 * (float(row["orb_visible_core_y"]) - 1.3)
    draw.line((x0, y0, x1, y1), fill=fill, width=3)
    draw.rectangle((x0-5, y0-5, x0+5, y0+5), outline=fill, width=2)
    dot(x1, y1, fill)
text(839, 469, "Square: port   Dot: orb core", quiet, small)
text(839, 564, "Matching side: 0.221 blocks", green, small)
text(839, 590, "Swapped side: 1.294 blocks", red, small)
panel.save(HERE / "t36-visual-contact-controls.png")
