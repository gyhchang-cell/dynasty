"""Compare preserved Dynasty v15 controls against the five untouched wear sets."""
import hashlib
import json
from pathlib import Path

from PIL import Image, ImageDraw

DEST = Path(__file__).resolve().parent
ROOT = DEST.parents[2]
AUDIT = ROOT / "docs/art/armor-registered-coverage-20261120/registered-armor-audit.json"
SCOPE = ROOT / "docs/art/armor-open-face-waist-20261120/five-set-uv-scope.json"
PAIRS = {
    "bronze": "bamboo",
    "general": "silver",
    "jade": "qilin",
    "sky": "qinglong",
    "xuantian": "dragon_scale",
}
RECTS = {
    "head_north": (1, (8, 8, 16, 16)),
    "hat_north": (1, (40, 8, 48, 16)),
    "waist_north": (2, (20, 20, 28, 32)),
    "waist_upper_model_y_min": (2, (20, 16, 28, 20)),
    "waist_lower_model_y_max": (2, (28, 16, 36, 20)),
}
SCALE = 6
STARTS = (96, 166, 236, 306, 376)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def rows(crop):
    return [sum(crop.getpixel((x, y))[3] > 0 for x in range(crop.width))
            for y in range(crop.height)]


def main():
    audit = json.loads(AUDIT.read_bytes())["worn_atlases"]
    scopes = json.loads(SCOPE.read_bytes())["family_scopes"]
    report = {}
    sheet = Image.new("RGB", (440, 805), "#c5cbd2")
    draw = ImageDraw.Draw(sheet)
    for x, label in zip(STARTS, ("Head N", "Hat N", "Waist N", "Y min", "Y max")):
        draw.text((x, 6), label, fill="#232d36")
    for i, (target, control) in enumerate(PAIRS.items()):
        for j, family in enumerate((target, control)):
            atlases = []
            for n in (1, 2):
                key = f"src/main/resources/assets/dynasty/textures/models/armor/{family}_layer_{n}.png"
                item = audit[key]
                path = ROOT / key
                assert digest(path) == item["sha256"]
                if j == 0:
                    assert scopes[family]["uv_work"][n - 1]["sha256"] == item["sha256"]
                else:
                    assert item["status"] == "redraw_verified_v15_install"
                    assert item["install"]["installed_sha256"] == item["sha256"]
                atlases.append(item)
            textures = [Image.open(ROOT / a["path"]).convert("RGBA") for a in atlases]
            y = 22 + (i * 2 + j) * 78
            draw.text((5, y + 5), family, fill="#232d36")
            draw.text((5, y + 22), "V15 control" if j else "Old target", fill="#2d3b4e")
            coverage = {}
            for x, (label, (layer, box)) in zip(STARTS, RECTS.items()):
                tex = textures[layer - 1]
                assert tex.size == (64, 32)
                crop = tex.crop(box)
                coverage[label] = rows(crop)
                preview = crop.resize((crop.width * SCALE, crop.height * SCALE), Image.Resampling.NEAREST)
                draw.rectangle((x, y, x + preview.width - 1, y + preview.height - 1), fill="#7e8891")
                sheet.paste(preview, (x, y), preview)
            report[family] = {
                "role": "v15 installed control" if j else "preserved old wear target",
                "atlases": [{k: a[k] for k in ("path", "sha256")} for a in atlases],
                "nontransparent_pixels_by_row": coverage,
            }
    assert len(report) == 10
    sheet.save(DEST / "local-atlas-controls.png")
    (DEST / "local-controls-readback.json").write_text(json.dumps({
        "pairs": PAIRS, "rectangles": RECTS, "families": report,
        "input_sha256": {str(p.relative_to(ROOT)): digest(p) for p in (AUDIT, SCOPE)},
        "new_external_credit": 0, "game_verified": False, "production_changed": False
    }, indent=2) + "\n")


if __name__ == "__main__":
    main()
