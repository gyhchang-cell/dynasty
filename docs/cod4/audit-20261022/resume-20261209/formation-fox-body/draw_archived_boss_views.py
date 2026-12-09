"""Show the paired archived screenshots with their original state labels."""

from PIL import Image, ImageDraw, ImageOps

from draw_formation_feet import BACKGROUND, PANEL, MUTED, label
from read_formation_feet import HERE, ROOT, read


def main():
    fox = read(HERE / "t36-fox-split.json")["original_state_and_images"]
    mechanist = read(HERE / "t36-mechanist-launch.json")
    cases = (
        ("Fox tell", fox["two_view_independent_stage_photos"][0], "image"),
        ("Fox release fixture", fox["two_view_independent_stage_photos"][1], "image"),
        ("Mechanist spider launch fixture", mechanist["old_dual_view_fixtures"][-1], "original_image"),
    )
    canvas = Image.new("RGB", (1216, 685), BACKGROUND)
    draw = ImageDraw.Draw(canvas)
    label(draw, (25, 17), "Original Minecraft captures  /  October body versions", 26)
    label(draw, (26, 54), "Rows are the two clients. Each column is a separate fixture with its own UUID.", 17, MUTED)
    for col, (name, pair, field) in enumerate(cases):
        x = 25 + 394 * col
        label(draw, (x, 88), f"{name}   #{pair[0]['entityUUID'][:8]}", 17)
        for i, item in enumerate(pair):
            y = 119 + i * 258
            draw.rounded_rectangle((x, y - 3, x + 376, y + 240), radius=8, fill=PANEL)
            with Image.open(ROOT / item[field]["path"]) as source:
                w, h = source.size
                view = source.crop((0.12 * w, 0.27 * h, 0.88 * w, h)).convert("RGB")
                view = ImageOps.contain(view, (372, 208), Image.Resampling.LANCZOS)
                canvas.paste(view, (x + (376 - view.width) // 2, y + (208 - view.height) // 2))
            label(draw, (x + 10, y + 219), f"{item['role'].upper()}    AGE {item['age']}    {item['phase']}", 16)
    label(draw, (26, 648), "Cropped for inspection. Original, uncropped screenshot paths and hashes are in each receipt.", 16, MUTED)
    canvas.save(HERE / "t36-archived-dual-views.jpg", quality=91, optimize=True)


if __name__ == "__main__":
    main()
