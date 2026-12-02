"""Compare fixed armor atlases without loading Java or writing production assets."""
from collections import Counter
from hashlib import sha256
from importlib.util import module_from_spec, spec_from_file_location
import json
from pathlib import Path
import sys

from PIL import Image, ImageDraw

HERE = Path(__file__).resolve().parent
ART = HERE.parent
ROOT = HERE.parents[2]
BASE = ART / "armor-vanilla-alignment-20261202"
sys.dont_write_bytecode = True
spec = spec_from_file_location("armor_uv_alignment", BASE / "audit.py")
alignment = module_from_spec(spec)
spec.loader.exec_module(alignment)

TARGETS = tuple("dynasty:" + name for name in alignment.SUITES)
REFERENCES = (
    "cyclic:copper", "deep_aether:stormforged", "aether:valkyrie",
    "caverns_and_chasms:silver", "werewolves:silver",
    "twilightforest:steeleaf", "blue_skies:diopside",
    "undergarden:cloggrum", "undergarden:utherium",
    "divinerpg:eden", "divinerpg:tormented",
)


def sha(path):
    return sha256(path.read_bytes()).hexdigest()


def visible_colors(image):
    pixels = iter(image.tobytes())
    colors = Counter((r, g, b) for r, g, b, a in zip(pixels, pixels, pixels, pixels) if a)
    return [{"rgb": list(rgb), "pixels": count} for rgb, count in colors.most_common(5)]


def spatial_pixel_hash(pair):
    return [sha256(image.tobytes()).hexdigest() for image in pair]


def main():
    protection = alignment.read(alignment.INTAKE / "protected-dynasty.json")
    for name, digest in protection["frozen_files"].items():
        assert sha(ROOT / name) == digest, name

    masks = alignment.read(BASE / "uv-mask-audit.json")
    rects = masks["coordinates"]
    references, inputs = alignment.previous()
    pairs = {name: references[name] for name in REFERENCES}
    for name in TARGETS:
        pairs[name] = [alignment.checked(protection["targets"][name + suffix]["asset"])
                       for suffix in ("_helmet", "_leggings")]

    cells = (
        ("Head", 1, rects["head"]), ("Hat", 1, rects["hat"]),
        ("Chest front", 1, rects["NORTH"]), ("Chest side", 1, rects["WEST"]),
        ("Waist front", 2, [20, 27, 28, 32]), ("Waist back", 2, [32, 27, 40, 32]),
        ("Chest + arms UV", 1, [16, 16, 56, 32]), ("Hip + leg UV", 2, [0, 16, 40, 32]),
    )
    assert len(pairs) == len(TARGETS) + len(REFERENCES)
    metrics = {}
    sheet = Image.new("RGB", (899, 38 + 67 * len(pairs)), "#2f373c")
    draw = ImageDraw.Draw(sheet)
    draw.text((10, 8), "Pinned worn atlas crops / closest neighbors / nearest neighbor x3", fill="#faf9f6")
    starts = [207, 243, 279, 349, 419, 489, 559, 729]
    for x, (label, _, _) in zip(starts, cells):
        draw.text((x, 23), label, fill="#faf9f6")
    for row, (name, pair) in enumerate(pairs.items()):
        data, _ = alignment.measure(pair, rects)
        assert data == masks["coverage"][name]
        y = 40 + 67 * row
        draw.line((8, y - 4, 884, y - 4), fill="#576169")
        draw.text((10, y + 5), name, fill="#faf9f6")
        region_metrics = {}
        for x, (label, layer, rect) in zip(starts, cells):
            tile = pair[layer - 1].crop(rect)
            region_metrics[label] = {
                "atlas": layer, "xyxy": rect,
                "dominant_rgb": visible_colors(tile),
                "visible": sum(1 for a in tile.getchannel("A").tobytes() if a),
            }
            tile = tile.resize((tile.width * 3, tile.height * 3), Image.Resampling.NEAREST)
            draw.rectangle((x, y, x + tile.width - 1, y + tile.height - 1), fill="#899196")
            sheet.paste(tile, (x, y), tile)
        metrics[name] = {"rgba_layer_sha256": spatial_pixel_hash(pair), "regions": region_metrics}

    baselines = {
        BASE / "uv-mask-audit.json",
        ART / "armor-valkyrie-whole-20261114/coordinator-delivery.json",
        ART / "armor-silver-whole-20261114/coordinator-delivery.json",
        ART / "armor-reference-reconstruction-20261202/registry-reconstruction.json",
        alignment.INTAKE / "protected-dynasty.json",
        ROOT / "docs/cod4/audit-20261022/resume-20261202/coordinator-shadow-and-charoite-review.json",
    }
    inputs.update({str(path.relative_to(ROOT)): sha(path) for path in baselines})
    sheet.save(HERE / "pinned-uv-crops.png")
    report = {
        "input_sha256": inputs,
        "original_target_files_verified": len(protection["frozen_files"]),
        "distinct_full_atlas_pairs_in_sheet": len({tuple(row["rgba_layer_sha256"]) for row in metrics.values()}),
        "new_formally_accepted": 0,
        "gate_met": False,
        "formal_total_and_gap": None,
        "prior_shadow_charoite_disposition_reused": True,
        "runtime_visual_verification": False,
        "metrics": metrics,
    }
    (HERE / "source-readback.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
    for name, digest in protection["frozen_files"].items():
        assert sha(ROOT / name) == digest, name


if __name__ == "__main__":
    main()
