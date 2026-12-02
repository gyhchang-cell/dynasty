"""Read fixed references and verify the existing Dynasty UV protection envelope."""
import hashlib
import json
from pathlib import Path
import re

from PIL import Image, ImageDraw

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
ART = HERE.parent
SLOTS = ("helmet", "chestplate", "leggings", "boots")
HEAD = {"head_front": (8, 8, 16, 16), "hat_front": (40, 8, 48, 16)}
BODY = {"front": (20, 20, 28, 32), "back": (32, 20, 40, 32),
        "side_w": (16, 20, 20, 32), "side_e": (28, 20, 32, 32),
        "top": (20, 16, 28, 20), "bottom": (28, 16, 36, 20)}


def read(path):
    return json.loads(path.read_text())


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def dump(name, data):
    (HERE / name).write_text(json.dumps(data, indent=2) + "\n")


def protection():
    provenance = ART / "armor-five-slot-provenance-20261126/slot-provenance.json"
    packet = ART / "armor-existing-group-applicability-20261129/ten-target-packet.json"
    angle = ART / "armor-worn-view-envelope-20261129/xuantian-angle-readback.json"
    frozen = {}
    for row in read(provenance)["rows"]:
        for asset in (row["icon"], row["model"], row["worn"], *row["icon_history"].values()):
            if isinstance(asset, dict) and "path" in asset and "sha256" in asset:
                existing = frozen.setdefault(asset["path"], asset["sha256"])
                assert existing == asset["sha256"], asset
    protected = read(angle)
    for path, value in protected["inputs"].items():
        assert frozen.setdefault(path, value) == value, path
    for path, value in frozen.items():
        assert digest(ROOT / path) == value, path
    targets = {}
    for key, row in read(packet)["targets"].items():
        worn = row["worn"]
        asset = worn["current"]
        assert frozen[asset["path"]] == asset["sha256"], asset
        image = Image.open(ROOT / asset["path"]).convert("RGBA")
        assert image.size == (64, 32)
        locked = image.copy()
        area = set()
        for x0, y0, x1, y1 in worn["scope"].values():
            assert 0 <= x0 < x1 <= 64 and 0 <= y0 < y1 <= 32
            for y in range(y0, y1):
                for x in range(x0, x1):
                    assert (x, y) not in area, (key, x, y)
                    area.add((x, y))
                    locked.putpixel((x, y), (0, 0, 0, 0))
        assert 64 * 32 - len(area) == worn["locked_pixels_outside_scope"]
        targets[key] = {"asset": asset, "possible_edit_rectangles": worn["scope"],
                        "locked_pixels_outside_rectangles": 64 * 32 - len(area),
                        "locked_pixels_rgba_sha256": hashlib.sha256(locked.tobytes()).hexdigest()}
        if key == "dynasty:xuantian_helmet":
            envelope = protected["union_texels"] + protected["stress_additional_texels"]
            assert len(envelope) == len(set(map(tuple, envelope))) == 10
            targets[key]["locked_hat_texels"] = [
                {"uv": uv, "rgba": image.getpixel(tuple(uv))} for uv in envelope
            ]
            assert all(tuple(uv) in area and image.getpixel(tuple(uv))[3] == 255 for uv in envelope)
    assert len(targets) == 10
    dump("protected-dynasty.json", {"frozen_files": frozen, "targets": targets,
                                  "receipts": {str(p.relative_to(ROOT)): digest(p) for p in (provenance, packet, angle)}})


def atlas_stats(image, rectangles):
    assert image.width % 64 == 0 and image.width == image.height * 2
    scale = image.width // 64
    return {name: image.crop(tuple(v * scale for v in box)) for name, box in rectangles.items()}


def reference():
    manifest = read(HERE / "pinned-originals.json")
    prior = ART / "armor-arcane-gold-whole-20261112/combined-semantic-ledger.json"
    historical = read(prior)["case_to_group"]
    sheet = Image.new("RGB", (760, 99 * 9 + 33), "#42494d")
    draw = ImageDraw.Draw(sheet)
    draw.text((9, 9), "Fixed 1.20.1 source PNG crops / nearest-neighbor / no game rendering", fill="white")
    rows = {}
    for namespace, record in manifest.items():
        for row in record["files"]:
            assert digest(HERE / row["local_path"]) == row["sha256"], row
        source = HERE / "originals" / namespace
        item = (source / ("UGItems.java" if namespace == "undergarden" else "ItemRegistry.java")).read_text()
        for design in record["design_ids"]:
            key = f"{namespace}:{design}"
            registrations = {}
            for slot in SLOTS:
                registrations[slot], = (i for i, line in enumerate(item.splitlines(), 1)
                                        if re.search(f'"{design}_{slot}"', line) and
                                        f"Type.{slot.upper()}" in line)
            layers = [Image.open(source / f"{design}_layer_{n}.png").convert("RGBA") for n in (1, 2)]
            regions = {**atlas_stats(layers[0], HEAD), **atlas_stats(layers[1], BODY)}
            y = 33 + len(rows) * 99
            draw.text((9, y + 4), key, fill="white")
            x = 9
            for region, crop in regions.items():
                target = crop.resize((crop.width * 5 * 64 // layers[1 if region in BODY else 0].width,
                                      crop.height * 5 * 64 // layers[1 if region in BODY else 0].width),
                                     Image.Resampling.NEAREST)
                draw.rectangle((x, y + 20, x + target.width - 1, y + 20 + target.height - 1), fill="#8e9699")
                sheet.paste(target, (x, y + 20), target)
                draw.text((x, y + 83), region.replace("_front", ""), fill="white")
                x += max(target.width + 12, 40)
            for layer in layers:
                full = layer.resize((120, 60), Image.Resampling.NEAREST)
                sheet.paste(full, (x, y + 20), full)
                x += 127
            rows[key] = {
                "historical_group": historical.get(key),
                "dimensions": [layer.size for layer in layers],
                "registration_lines": registrations,
                "alpha_pair_sha256": [hashlib.sha256(layer.getchannel("A").tobytes()).hexdigest() for layer in layers],
                "regions": {name: {
                    "size": region.size,
                    "opaque_pixels_per_row": [
                        sum(region.getpixel((x, y))[3] > 0 for x in range(region.width))
                        for y in range(region.height)
                    ],
                } for name, region in regions.items()},
            }
    dump("reference-readback.json", {"historical_ledger": str(prior.relative_to(ROOT)), "sets": rows})
    sheet.save(HERE / "wear-uv-contact.png")


if __name__ == "__main__":
    protection()
    reference()
