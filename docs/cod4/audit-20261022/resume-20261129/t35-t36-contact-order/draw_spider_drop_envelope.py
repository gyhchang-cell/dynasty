"""Plot current clip clearance, with the archived capture ages as reference markers."""
import csv
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).resolve().parent
with (HERE / "t36-spider-drop-envelope.csv").open() as f:
    rows = [(float(r["clip_tick_input"]), float(r["upright_needed_feet_clearance_to_floor"]))
            for r in csv.DictReader(f)]
output = Image.new("RGB", (960, 400), "#17212b")
d = ImageDraw.Draw(output)
title = ImageFont.load_default(size=26)
small = ImageFont.load_default(size=15)
muted = "#b9c9d7"
grid = "#3c4e5e"
bright = "#ffe3bd"
warm = "#efaa58"


def pos(t, height):
    return 78 + 26*t, 308 - 425*height


d.text((34, 22), "T36 | Spider Woman drop clearance", "#f3f3ee", font=title)
d.text((34, 64), "Current clip geometry only. Heights measure how much clearance the upright mesh needs.",
       muted, font=small)
for h in (0, .1, .2, .3, .4, .5):
    d.line([pos(0, h), pos(30, h)], fill=grid)
    d.text((38, pos(0, h)[1]-6), f"{h:.1f}", muted, font=small)
for t in range(0, 31, 5):
    x, y = pos(t, 0)
    d.line((x, 101, x, y), fill=grid)
    d.text((x-4, y+8), str(t), muted, font=small)
d.text((pos(30, 0)[0]+13, 316), "tick", muted, font=small)
for t, label, c in ((8, "8: old tell", muted), (12, "12: detach callback", bright),
                    (22, "22: old landed label", muted)):
    x, _ = pos(t, 0)
    for y in range(115, 306, 12):
        d.line((x, y, x, y+6), fill=c)
    d.text((x+5, 102), label, c, font=small)
d.line([pos(t, h) for t, h in rows if 12 <= t <= 30], fill=warm, width=4)
d.text((35, 367), "Archived markers came from separate actors on an earlier mesh. No ground-contact event is shown.",
       muted, font=small)
output.save(HERE / "t36-spider-drop-envelope.png")
