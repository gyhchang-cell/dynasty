"""Pin the existing Gingerbread references and compare known palette variants."""
from collections import defaultdict
import hashlib
import io
from pathlib import Path

from PIL import Image, ImageDraw

from review import ART, HERE, ROOT, dump, read

CACHE = ROOT / "build/creature-reference-1000/AlexModGuy__AlexsCaves"
JAVA = "src/main/java/com/github/alexmodguy/alexscaves"
PNG = "src/main/resources/assets/alexscaves/textures/armor"
PIN = "4718f4287c65b810aecb211789b45f54d405a94d"


def same_palette_pattern(project, first, second):
    folder = HERE / "originals" / project
    layers = []
    for layer in (1, 2):
        a, b = (Image.open(folder / f"{name}_layer_{layer}.png").convert("RGBA") for name in (first, second))
        assert a.size == b.size
        colors = defaultdict(set)
        differences = 0
        for left, right in zip(a.get_flattened_data(), b.get_flattened_data(), strict=True):
            differences += left[3] != right[3]
            if left[3] and right[3]:
                colors[left].add(right)
        layers.append({"layer": layer, "alpha_differences": differences,
                       "visible_source_colors": len(colors),
                       "source_colors_mapping_to_multiple_colors": sum(len(v) > 1 for v in colors.values())})
    return layers


def gingerbread():
    tree = read(CACHE / "research-tree.json")
    assert tree["sha"] == PIN and not tree["truncated"]
    blobs = {entry["path"]: entry for entry in tree["tree"] if entry["type"] == "blob"}
    local_registry = ROOT / "tools/cod4/immune-feedback-research/sources/AlexModGuy__AlexsCaves"
    local_pngs = ROOT / "build/art-reference-20261101/local-batch11/alexscaves"
    paths = {
        f"{JAVA}/server/item/ACItemRegistry.java": local_registry / f"{JAVA}/server/item/ACItemRegistry.java",
        f"{JAVA}/server/item/GingerbreadArmorItem.java": HERE / "originals/alexscaves/GingerbreadArmorItem.java",
        f"{JAVA}/client/model/layered/GingerbreadArmorModel.java": CACHE / f"{JAVA}/client/model/layered/GingerbreadArmorModel.java",
        f"{JAVA}/client/model/layered/ACModelLayers.java": CACHE / f"{JAVA}/client/model/layered/ACModelLayers.java",
        f"{JAVA}/client/render/item/ACArmorRenderProperties.java": CACHE / f"{JAVA}/client/render/item/ACArmorRenderProperties.java",
        **{f"{PNG}/gingerbread_armor_{i}.png": local_pngs / f"gingerbread_armor_{i}.png" for i in (0, 1)},
    }
    files = {}
    png_data = []
    for upstream, local in paths.items():
        data = local.read_bytes()
        expected = blobs[upstream]
        assert len(data) == expected["size"]
        assert hashlib.sha1(f"blob {len(data)}\0".encode() + data).hexdigest() == expected["sha"], local
        files[upstream] = {"local_path": str(local.relative_to(ROOT)), "git_blob": expected["sha"],
                           "sha256": hashlib.sha256(data).hexdigest()}
        if upstream.endswith(".png"):
            png_data.append(Image.open(io.BytesIO(data)).convert("RGBA"))
    assert [p.size for p in png_data] == [(128, 128), (128, 128)]
    regions = {"standard_head": (0, (8, 8, 16, 16)),
               "extruded_head": (0, (8, 72, 16, 80)),
               "shirt_model_chest": (0, (20, 36, 28, 48)),
               "shirt_model_leggings": (1, (20, 36, 28, 48)),
               "outer_shirt_panel_chest": (0, (108, 4, 116, 16)),
               "outer_shirt_panel_leggings": (1, (108, 4, 116, 16))}
    sheet = Image.new("RGB", (660, 320), "#4b5459")
    draw = ImageDraw.Draw(sheet)
    coverage = {}
    for i, (name, (layer, box)) in enumerate(regions.items()):
        image = png_data[layer].crop(box)
        coverage[name] = {"file_suffix": layer, "uv": box,
                          "visible_pixels": sum(pixel[3] > 0 for pixel in image.get_flattened_data())}
        x, y = (i % 3) * 220 + 10, (i // 3) * 80 + 8
        crop = image.resize((image.width * 4, image.height * 4), Image.Resampling.NEAREST)
        draw.rectangle((x, y + 18, x + crop.width - 1, y + crop.height + 17), fill="#8e9699")
        sheet.paste(crop, (x, y + 18), crop)
        draw.text((x, y), name, fill="white")
    for i, image in enumerate(png_data):
        draw.text((i * 180 + 10, 160), f"Original atlas _{i}", fill="white")
        sheet.paste(image, (i * 180 + 10, 177), image)
    sheet.save(HERE / "gingerbread-uv-contact.png")
    historical = read(ART / "armor-arcane-gold-whole-20261112/combined-semantic-ledger.json")
    return {"commit": PIN, "historical_group": historical["case_to_group"]["alexscaves:gingerbread"],
            "files": files, "visible_crop_pixels": coverage}


if __name__ == "__main__":
    dump("dedup-followup.json", {
        "blue_to_red_ender": same_palette_pattern("divinerpg", "blue_ender", "red_ender"),
        "blue_ender_to_bedrock": same_palette_pattern("divinerpg", "blue_ender", "bedrock"),
        "gingerbread": gingerbread(),
    })
