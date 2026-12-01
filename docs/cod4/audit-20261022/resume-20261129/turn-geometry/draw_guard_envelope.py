"""Draw the sampled full-body bounds and foot/grip markers for one pinned view."""
import csv
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).resolve().parent
with (HERE/"t35-guard-turn-geometry.csv").open() as f:
    rows = [r for r in csv.DictReader(f) if r["track"] == "stationary"
            and r["direction"] == "45" and abs(float(r["spacing"])-2.5) < 1e-6]
out = Image.new("RGB", (1230, 600), "#14202a")
d = ImageDraw.Draw(out)
large = ImageFont.load_default(size=26)
small = ImageFont.load_default(size=15)
text, subtle, cyan, amber = "#f6eee1", "#b2c1cc", "#81c6e7", "#f2b472"
d.text((33, 18), "T35 | Nine GUARD models during a stationary turn", text, font=large)
d.text((33, 57), "Top-down world bounds and sampled anchors | Fixed 2.50-block formation spacing", subtle, font=small)


x_center = (min(float(r["body_min_x"]) for r in rows) + max(float(r["body_max_x"]) for r in rows)) / 2
z_center = (min(float(r["body_min_z"]) for r in rows) + max(float(r["body_max_z"]) for r in rows)) / 2


def panel(x, z, left):
    return left + 177 + (x-x_center)*39, 341 - (z-z_center)*39


for col, frame in enumerate((0, 6, 12)):
    left = (28, 428, 828)[col]
    d.rounded_rectangle((left, 102, left+358, 535), 10, outline="#385060")
    d.text((left+14, 120), f"Frame {frame} / 12", text, font=small)
    for r in rows:
        if int(r["frame"]) != frame:
            continue
        p = lambda x, z: panel(float(r[x]), float(r[z]), left)
        x0, y0 = p("body_min_x", "body_max_z")
        x1, y1 = p("body_max_x", "body_min_z")
        d.rectangle((x0, y0, x1, y1), outline=cyan, width=2)
        for name, fill in (("left", text), ("right", text), ("grip_r", amber)):
            x, y = p(name+"_x", name+"_z")
            d.ellipse((x-2.4, y-2.4, x+2.4, y+2.4), fill=fill)
        d.text((x1+4, y0), r["slot"], subtle, font=small)
d.text((34, 558), "Blue: body bounds     White: boot centers     Amber: main-hand grip     Numbers: formation slots", subtle, font=small)
out.save(HERE/"t35-guard-turn-geometry.png")
