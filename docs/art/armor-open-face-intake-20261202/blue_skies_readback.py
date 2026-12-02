"""Read only selected ZIP entries from the Blue Skies 1.20.1 publication."""
import hashlib
import io
from pathlib import Path
import re
import struct
import subprocess
import sys
from zipfile import ZipFile

from PIL import Image, ImageDraw

from review import BODY, HEAD, HERE, dump

SIZE = 83_564_111
URL = "https://cdn.modrinth.com/data/DOSy3C4M/versions/YGq4rvX4/blue_skies-1.20.1-1.3.31.jar"
ETAG = b'"b808868fc3075d2f2ed62f3df27693ae"'
MAX_TOTAL = 4_000_000


class Publication:
    def __init__(self):
        self.offset = 0
        self.bytes_received = 0

    def seek(self, offset, whence=io.SEEK_SET):
        if whence == io.SEEK_END:
            offset += SIZE
        elif whence == io.SEEK_CUR:
            offset += self.offset
        if offset < 0:
            raise ValueError("ZIP seek before beginning")
        self.offset = offset

    def tell(self):
        return self.offset

    def seekable(self):
        return True

    def read(self, size=-1):
        remaining = SIZE - self.offset
        size = min(size, remaining) if size >= 0 else remaining
        if size <= 0:
            return b""
        start, stop = self.offset, self.offset + size - 1
        if self.bytes_received + size > MAX_TOTAL:
            raise ValueError("Selective read exceeded transfer bound")
        response = subprocess.check_output([
            "curl", "-fsS", "--max-time", "20", "--max-filesize", str(size),
            "-i", "-H", "Accept-Encoding: identity", "-H", f"If-Range: {ETAG.decode()}",
            "--range", f"{start}-{stop}", URL,
        ])
        headers, data = response.split(b"\r\n\r\n", 1)
        assert headers.splitlines()[0].split()[1] == b"206"
        headers = headers.lower()
        assert f"content-range: bytes {start}-{stop}/{SIZE}".encode() in headers
        assert b"etag: " + ETAG in headers and len(data) == size
        self.offset += size
        self.bytes_received += size
        return data


def class_text(data):
    """Read the class constant pool as data. No JVM or class loading."""
    assert data[:4] == b"\xca\xfe\xba\xbe"
    count, = struct.unpack_from(">H", data, 8)
    off, index = 10, 1
    strings = set()
    widths = {3: 4, 4: 4, 5: 8, 6: 8, 7: 2, 8: 2, 9: 4, 10: 4,
              11: 4, 12: 4, 15: 3, 16: 2, 17: 4, 18: 4, 19: 2, 20: 2}
    while index < count:
        tag = data[off]
        off += 1
        if tag == 1:
            length, = struct.unpack_from(">H", data, off)
            off += 2
            strings.add(data[off:off + length].decode("utf-8", errors="replace"))
            off += length
        else:
            off += widths[tag]
        index += 2 if tag in (5, 6) else 1
    return strings


def review(archive):
    names = set(archive.namelist())
    materials = ("aquite", "charoite", "diopside", "horizonite", "pyrope", "shadow")
    asset = "assets/blue_skies"
    java = "com/legacy/blue_skies"
    folder = HERE / "originals" / "blue_skies"
    folder.mkdir(parents=True, exist_ok=True)
    sheet = Image.new("RGB", (520, len(materials) * 99 + 30), "#42494d")
    draw = ImageDraw.Draw(sheet)
    draw.text((8, 8), "Blue Skies 1.3.31 default atlas crops / no game rendering", fill="white")
    consulted = {}
    class_ids = {}
    for location in ("registries/SkiesItems", "items/SkyArmorItem", "items/util/SkiesArmorMaterial"):
        path = f"{java}/{location}.class"
        data = archive.read(path)
        target = folder / Path(path).name
        if target.exists():
            assert target.read_bytes() == data
        else:
            target.write_bytes(data)
        class_ids[location] = class_text(data)
        consulted[path] = {"local_path": str(target.relative_to(HERE)),
                            "sha256": hashlib.sha256(data).hexdigest(),
                            "crc32": f"{archive.getinfo(path).CRC:08x}"}
    sets = {}
    for i, name in enumerate(materials):
        atlases = []
        for layer in (1, 2):
            filename = f"{name}_layer_{layer}.png"
            path = f"{asset}/textures/models/armor/{filename}"
            data = archive.read(path)
            target = folder / filename
            if target.exists():
                assert target.read_bytes() == data
            else:
                target.write_bytes(data)
            consulted[path] = {"local_path": str(target.relative_to(HERE)), "crc32": f"{archive.getinfo(path).CRC:08x}",
                                "sha256": hashlib.sha256(data).hexdigest()}
            atlas = Image.open(io.BytesIO(data)).convert("RGBA")
            assert atlas.size == (64, 32)
            atlases.append(atlas)
        items = {}
        for slot in ("helmet", "chestplate", "leggings", "boots"):
            item = f"{name}_{slot}"
            model = f"{asset}/models/item/{item}.json"
            icon = f"{asset}/textures/item/armor/{item}.png"
            registry = class_ids["registries/SkiesItems"]
            items[slot] = {"id": "blue_skies:" + item, "registry_pool_has_id": item in registry,
                           "registry_pool_has_uppercase_field": item.upper() in registry, "item_model": model in names,
                           "item_icon": icon in names}
        y = 29 + i * 99
        draw.text((8, y), name, fill="white")
        x = 8
        regions = {}
        for label, bounds in (HEAD | BODY).items():
            crop = atlases[0 if label in HEAD else 1].crop(bounds)
            regions[label] = [sum(crop.getpixel((u, v))[3] > 0 for u in range(crop.width))
                              for v in range(crop.height)]
            small = crop.resize((crop.width * 5, crop.height * 5), Image.Resampling.NEAREST)
            draw.rectangle((x, y + 16, x + small.width - 1, y + 15 + small.height), fill="#8e9699")
            sheet.paste(small, (x, y + 16), small)
            draw.text((x, y + 79), label.replace("_front", ""), fill="white")
            x += max(small.width + 10, 42)
        sets[name] = {"items": items, "regions": regions,
                      "alpha_pair_sha256": [hashlib.sha256(a.getchannel("A").tobytes()).hexdigest() for a in atlases],
                      "legacy_alternate_pair_present": all(
                          f"{asset}/legacy_pack/{asset}/textures/models/armor/{name}_layer_{layer}.png" in names
                          for layer in (1, 2))}
    sheet.save(HERE / "blue-skies-uv-contact.png")
    dump("blue-skies-readback.json", {
        "version": "1.3.31", "minecraft": "1.20.1", "modrinth_version": "YGq4rvX4",
        "publication_url": URL, "publication_etag": ETAG.decode(), "publication_byte_length": SIZE,
        "full_sha512_from_release_api_unverified":
            "9b3adb424cff067b5299cd4bfbb377d1cac6d7695d139e561eaf20901b67cc2e5f5fce242d68d8286f2d123b649b25a7f6d406a93d9bc65447772ddc6fe4016d",
        "consulted_archive_entries": consulted, "range_bytes_received": archive.fp.bytes_received,
        "class_pool_selected_text": {
            k: sorted(v for v in values if any(s in v.lower() for s in
                      ("armoritem", "armormaterial", "getarmortexture", "initializeclient", "getarmorproperties")))
            for k, values in class_ids.items()
        },
        "sets": sets,
    })


if __name__ == "__main__":
    stream = Publication()
    with ZipFile(stream) as archive:
        if "--list" in sys.argv:
            for name in archive.namelist():
                if re.search(r"textures/(?:models/)?armor/|(?:Armor.*|BSItems|BlueSkiesItems)\.class$", name):
                    print(name)
        else:
            review(archive)
