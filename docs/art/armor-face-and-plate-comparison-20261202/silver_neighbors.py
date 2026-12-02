"""Read the historic Dark Souls Expansion near neighbors from official ZIP ranges."""
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import sys
from zipfile import ZipFile

from PIL import Image, ImageDraw

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "armor-open-face-intake-20261202"))
import blue_skies_readback as ranges

ranges.SIZE = 9_839_202
ranges.URL = "https://mediafilez.forgecdn.net/files/7747/427/DarkSoulsExpansionv5.2.jar"
ranges.ETAG = b'"cb9ed04de894082f8f8315d04f0d9a13-2"'


def main():
    release = ranges.Publication()
    files = {}
    cases = {}
    images = {}
    with ZipFile(release) as z:
        def grab(name):
            raw = z.read(name)
            files[name] = {"sha256": sha256(raw).hexdigest(), "crc32": f"{z.getinfo(name).CRC:08x}"}
            return raw

        for equipment, cls in (("fluted_knight", "FlutedKnightSetItem"), ("havel", "HavelSetItem")):
            slots = {}
            for slot in ("Helmet", "Chestplate", "Leggings", "Boots"):
                base = f"net/mcreator/darksoulsexpansion/item/{cls}${slot}"
                pool = ranges.class_text(grab(base + ".class"))
                ext = ranges.class_text(grab(base + "$1.class"))
                textures = sorted(s for s in pool if s.startswith("dark_souls_expansion:") and s.endswith(".png"))
                meshes = sorted(s for s in ext if s.startswith("net/mcreator/darksoulsexpansion/client/model/") and "$" not in s)
                assert textures and meshes and "getArmorTexture" in pool
                slots[slot] = {"texture_ids": textures, "meshes": meshes}
                grab(f"assets/dark_souls_expansion/models/item/{equipment}_set_{slot.lower()}.json")
            cases[equipment] = {"slots": slots, "atlases": {}}
            for texture_id in {value for row in slots.values() for value in row["texture_ids"]}:
                member = "assets/" + texture_id.replace(":", "/", 1)
                raw = grab(member)
                image = Image.open(BytesIO(raw)).convert("RGBA")
                target = HERE / ("dse-" + Path(member).name)
                target.write_bytes(raw)
                cases[equipment]["atlases"][member] = {"size": list(image.size), "file": target.name}
                images[target.name] = image

    silver_dir = HERE.parent / "armor-silver-whole-20261114/source/src/main/resources/assets/caverns_and_chasms/textures/models/armor"
    for n in (1, 2):
        image = Image.open(silver_dir / f"silver_layer_{n}.png").convert("RGBA")
        images[f"Caverns silver {n}"] = image
    widths = [max(147, 2 * image.width + 12) for image in images.values()]
    sheet = Image.new("RGB", (sum(widths), 44 + 2 * max(image.height for image in images.values())), "#363e44")
    pen = ImageDraw.Draw(sheet)
    pen.text((8, 7), "Fixed original UV atlases, zoom 2x / layout comparison only", fill="white")
    x = 0
    for (name, im), width in zip(images.items(), widths):
        pen.text((x + 5, 25), name, fill="white")
        zoom = im.resize((2 * im.width, 2 * im.height), Image.Resampling.NEAREST)
        sheet.paste(zoom, (x + 4, 42), zoom)
        x += width
    sheet.save(HERE / "silver-historic-neighbors.png")
    output = {
        "release": "https://www.curseforge.com/minecraft/mc-mods/dark-souls-expansion/files/7747427",
        "archive": ranges.URL,
        "etag": ranges.ETAG.decode(),
        "range_bytes_received": release.bytes_received,
        "checked_files": files,
        "historic_group": "souls_silver_enclosed_plate_family",
        "cases": cases,
        "new_count": 0,
    }
    (HERE / "silver-historic-neighbors.json").write_text(json.dumps(output, indent=2) + "\n")


if __name__ == "__main__":
    main()
