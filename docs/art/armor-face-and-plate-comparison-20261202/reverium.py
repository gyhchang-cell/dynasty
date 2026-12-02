"""Verify the published Reverium helmet and four armor slot bindings without a JVM."""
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

ranges.SIZE = 26_998_247
ranges.URL = "https://cdn.modrinth.com/data/RHN9OPTT/versions/A2WkFF6N/terramity-0.9.7.2-forge-1.20.1.jar"
ranges.ETAG = b'"3492960d03241eab81e3f7796dcdf918"'
RELEASE = "https://modrinth.com/mod/terramity/version/A2WkFF6N"
TEXTURE = "assets/terramity/textures/entities/reverium_armor.png"
MODEL_CLASS = "net/mcreator/terramity/client/model/Modelreverium_armor.class"
GEAR = "net/mcreator/terramity/item/ReveriumPaladinItem"
SLOTS = ("Helmet", "Chestplate", "Leggings", "Boots")


def main():
    publication = ranges.Publication()
    originals = {}
    with ZipFile(publication) as archive:
        def grab(member):
            data = archive.read(member)
            originals[member] = {
                "sha256": sha256(data).hexdigest(),
                "crc32": f"{archive.getinfo(member).CRC:08x}",
            }
            return data

        texture = grab(TEXTURE)
        with Image.open(BytesIO(texture)) as raw:
            atlas = raw.convert("RGBA")
        records = {}
        for slot in SLOTS:
            cls = ranges.class_text(grab(f"{GEAR}${slot}.class"))
            ext = ranges.class_text(grab(f"{GEAR}${slot}$1.class"))
            icon_model = json.loads(grab(f"assets/terramity/models/item/reverium_paladin_{slot.lower()}.json"))
            assert "getArmorTexture" in cls and "terramity:textures/entities/reverium_armor.png" in cls
            assert "net/mcreator/terramity/client/model/Modelreverium_armor" in ext
            records[slot.upper()] = {
                "item_id": "terramity:reverium_paladin_" + slot.lower(),
                "icon_model": icon_model,
                "world_texture": TEXTURE,
                "custom_mesh": MODEL_CLASS,
                "mesh_part_symbols": sorted(s for s in ext if "ModelPart" in s or s in ("head", "body", "leftArm", "rightArm", "leftLeg", "rightLeg")),
            }
        model = ranges.class_text(grab(MODEL_CLASS))
        assert "createBodyLayer" in model
        native = [n for n in archive.namelist() if "reverium" in n and ("layer_1.png" in n or "layer_2.png" in n)]
        assert not native

    valkyrie = HERE.parent / "armor-valkyrie-whole-20261114/source/assets/aether/textures/models/armor"
    tile_1, tile_2 = (Image.open(valkyrie / f"valkyrie_layer_{i}.png").convert("RGBA") for i in (1, 2))
    sheet = Image.new("RGB", (640, 325), "#363e44")
    pen = ImageDraw.Draw(sheet)
    pen.text((8, 8), "Published atlases / same scale x2 / not a wearer render", fill="white")
    for image, x, label in ((atlas, 9, "Terramity Reverium custom"), (tile_1, 303, "Aether Valkyrie layer 1"), (tile_2, 450, "Aether Valkyrie layer 2")):
        pen.text((x, 34), label, fill="white")
        enlarged = image.resize((image.width * 2, image.height * 2), Image.Resampling.NEAREST)
        sheet.paste(enlarged, (x, 53), enlarged)
    (HERE / "reverium-published-original.png").write_bytes(texture)
    sheet.save(HERE / "reverium-and-valkyrie.png")
    output = {
        "release": RELEASE,
        "archive": ranges.URL,
        "published_sha512_not_verified_against_whole_archive": "6051733b01a1cdeffc99ecdb52e6ee3a57a9a8e253cae8027ae07e79605cac8b28159ff6eb9370d2cf5be34b159556578db68c00762bde7d75e93028fb011c9b",
        "etag": ranges.ETAG.decode(),
        "range_bytes_received": publication.bytes_received,
        "whole_jar_saved": False,
        "checked_members": originals,
        "texture_size": list(atlas.size),
        "slots": records,
        "vanilla_atlas_pair": native,
        "historic_group": "aether_valkyrie_white_gold_crown",
        "native_uv_transfer": False,
        "new_formal_count": 0,
    }
    (HERE / "reverium-binding.json").write_text(json.dumps(output, ensure_ascii=False, indent=2) + "\n")


if __name__ == "__main__":
    main()
