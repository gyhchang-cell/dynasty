"""Show retained native samples with their actual capture clocks."""
import json
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[4]
OUT = json.loads((HERE / "retained-native-frame-index.json").read_bytes())
rows = (
    ("Golden Eagle | rain", "liefeng_jindiao_yushi", (0, 28, 44)),
    ("Ink Assassin | field", "mojia_jueying_cike", (0, 28, 44)),
    ("Spider Woman | eggs", "gudu_tianzhunv", (0, 28, 44)),
)
panel = Image.new("RGB", (1140, 832), "#141e27")
draw = ImageDraw.Draw(panel)
large = ImageFont.load_default(size=27)
small = ImageFont.load_default(size=16)
draw.text((30, 20), "T36 | Archived Forge frames", "#f6efe3", font=large)
draw.text((30, 55), "Capture counter and client entity tick shown. Server skill age is unrecorded.",
          "#c1cad2", font=small)
for line, (label, ident, targets) in enumerate(rows):
    entry = OUT["v35"]["assets"][ident]
    y = 97 + 241 * line
    draw.text((30, y), label, "#e9b472", font=small)
    with Image.open(ROOT / entry["webp"]["path"]) as webp:
        for col, target in enumerate(targets):
            frame = min(entry["frames"], key=lambda f: abs(f["capture_wait_minus_34"] - target))
            webp.seek(frame["webp_frame"])
            picture = webp.convert("RGB")
            w, h = picture.size
            picture = picture.crop((int(w*.20), int(h*.15), int(w*.80), int(h*.87)))
            picture.thumbnail((340, 186), Image.Resampling.NEAREST)
            x = 30 + 365 * col
            panel.paste(picture, (x, y+27))
            draw.text((x, y+215),
                      f"capture {frame['capture_wait_minus_34']}  |  entity tick {frame['client_entity_tick']}",
                      "#c1cad2", font=small)
panel.save(HERE / "retained-native-frames.png")
