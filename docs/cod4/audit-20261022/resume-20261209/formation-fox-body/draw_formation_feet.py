"""Place each original walk frame beside its own measured model-space sole segments."""

from PIL import Image, ImageDraw, ImageFont

from read_formation_feet import HERE, ROOT, read


BACKGROUND = "#111b21"
PANEL = "#1b2a32"
TEXT = "#edf1ec"
MUTED = "#b2c1be"
LEFT = "#f2be69"
RIGHT = "#78cde0"
GUIDE = "#516368"


def label(draw, point, value, size=17, fill=TEXT):
    draw.text(point, value, font=ImageFont.load_default(size=size), fill=fill)


def chart(draw, row, reference, x, y):
    scale = 302
    x0, y0 = x + 205, y + 125
    baseline = reference["left"]["lowest_sole_y_model_down"]

    def axes(point):
        _, down, forward = point
        return x0 + forward * scale, y0 + (down - baseline) * scale

    draw.line((x + 24, y0, x + 323, y0), fill=GUIDE, width=2)
    label(draw, (x + 24, y + 138), "Standing sole on the same rig", 13, MUTED)
    draw.line((x0, y + 17, x0, y0), fill=GUIDE)
    label(draw, (x0 + 4, y + 17), "Z=0", 13, MUTED)
    for side, color in (("left", LEFT), ("right", RIGHT)):
        foot = row["feet"][side]
        toe, heel = (axes(foot[name]) for name in ("sole_toe", "sole_heel"))
        draw.line((*toe, *heel), fill=color, width=5)
        tx, ty = toe
        hx, hy = heel
        draw.ellipse((tx - 5, ty - 5, tx + 5, ty + 5), fill=color)
        draw.rectangle((hx - 3, hy - 3, hx + 3, hy + 3), outline=color)
    label(draw, (x + 24, y + 162), "Forward -Z  /  dots mark toes", 13, MUTED)
    label(draw, (x + 24, y + 190), f"L {row['feet']['left']['toe_down_pitch_degrees']:+.1f}°", 17, LEFT)
    label(draw, (x + 112, y + 190), f"R {row['feet']['right']['toe_down_pitch_degrees']:+.1f}°", 17, RIGHT)
    label(draw, (x + 199, y + 190), f"Gap {row['longitudinal_boot_separation_blocks']:.3f} blocks", 16)


def main():
    data = read(HERE / "t35-original-boots.json")
    reference = data["guard_stationary_control"]["feet"]
    canvas = Image.new("RGB", (1240, 694), BACKGROUND)
    draw = ImageDraw.Draw(canvas)
    label(draw, (27, 15), "Crossbow guard feet in four archived walk frames", 26)
    label(draw, (28, 55), "Each card has its own entity and camera. All charts use the same model-space scale.", 17, MUTED)
    for i, row in enumerate(data["four_original_close_frames"]):
        x, y = 24 + (i % 2) * 604, 90 + (i // 2) * 277
        draw.rounded_rectangle((x, y, x + 588, y + 261), 12, fill=PANEL)
        label(draw, (x + 16, y + 13), f"{row['view'].upper()}   #{row['fixture_entity_id']}", 18)
        image = next(v["path"] for v in row["original_files"] if v["path"].endswith(".png"))
        with Image.open(ROOT / image) as original:
            cropped = original.crop((730, 245, 2070, 1585)).convert("RGB")
            canvas.paste(cropped.resize((205, 205), Image.Resampling.LANCZOS), (x + 16, y + 42))
        chart(draw, row, reference, x + 230, y + 36)
    label(draw, (28, 659), "Ground height was not recorded. Sole heights use a stationary model reference.", 16, MUTED)
    canvas.save(HERE / "t35-walk-sole-views.jpg", quality=90, optimize=True)


if __name__ == "__main__":
    main()
