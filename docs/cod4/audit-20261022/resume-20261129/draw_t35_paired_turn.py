"""Draw one comparison directly from the paired slot and pose CSV."""
import csv
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).resolve().parent
with (HERE / "t35-paired-turn.csv").open() as src:
    traces = {1: [], 7: []}
    for row in csv.DictReader(src):
        if row["formation"] == "0" and row["mode"] == "clockwise":
            traces[int(row["slot"])].append({k: float(row[k]) for k in
                ("tick", "x", "z", "goal_x", "goal_z", "step", "walk_amount")})

bg, ink, muted, grid = "#111b24", "#f6f4e8", "#b4c0cd", "#344552"
colors = {1: "#ffc074", 7: "#87d1ee"}
img = Image.new("RGB", (1080, 630), bg)
draw = ImageDraw.Draw(img)
font = ImageFont.load_default(size=16)
title = ImageFont.load_default(size=27)
draw.text((40, 26), "T35  |  Square formation, +90 degree saved turn", font=title, fill=ink)
draw.text((40, 67), "Offline  /  Real slot and GUARD pose functions, scripted positions and events", font=font, fill=muted)
draw.text((40, 113), "Top-down slot paths", font=font, fill=ink)
draw.text((450, 113), "Walking amount and actual injected movement", font=font, fill=ink)


def xy(x, z):
    return 255 + x * 24, 360 - z * 24


for i in range(-8, 9, 2):
    draw.line([xy(i, -8), xy(i, 8)], fill=grid)
    draw.line([xy(-8, i), xy(8, i)], fill=grid)
draw.text((330, 554), "Grid = 2 blocks", font=font, fill=muted)
for slot, rows in traces.items():
    color = colors[slot]
    draw.line([xy(r["x"], r["z"]) for r in rows], fill=color, width=4)
    start = xy(rows[0]["x"], rows[0]["z"])
    end = xy(rows[-1]["goal_x"], rows[-1]["goal_z"])
    for (x, y), label in ((start, f"{slot} start"), (end, f"{slot} slot")):
        draw.ellipse((x-4, y-4, x+4, y+4), fill=color)
        label_x = x + 8 if x < 380 else x - draw.textlength(label, font=font) - 8
        draw.text((label_x, y-19), label, font=font, fill=color)


def time(t):
    return 470 + t * 10.3


for y, slot in ((292, 1), (509, 7)):
    rows = [r for r in traces[slot] if 0 <= r["tick"] <= 52]
    color = colors[slot]
    draw.text((450, y - 131), f"Slot {slot}  /  Walk amount (0 to 1)", font=font, fill=color)
    draw.line((470, y, time(52), y), fill=grid)
    draw.line((470, y-90, time(52), y-90), fill=grid)
    draw.line([(time(r["tick"]), y - r["walk_amount"]*90) for r in rows], fill=color, width=4)
    for r in rows:
        if r["step"] > 0:
            draw.line((time(r["tick"]), y+7, time(r["tick"]), y+17), fill=color, width=4)
    for t in (0, 10, 20, 30, 40, 50):
        draw.text((time(t)-4, y+23), str(t), font=font, fill=muted)
    draw.text((time(50)-42, y+45), "tick", font=font, fill=muted)

draw.text((time(2)+7, 187), "hurt while stationary", font=font, fill=muted)
draw.text((450, 575), "Vertical dashes mark ticks with injected displacement.", font=font, fill=muted)
img.save(HERE / "t35-paired-turn.png")
