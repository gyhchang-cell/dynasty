"""Find saved legacy stacks in the pinned private world, including off-player holders."""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import sys
import zlib

ROOT = Path(__file__).resolve().parents[3]
PRIVATE = ROOT / "build/cod4-legacy-native-20261102/read02-current-candidate"
WORLD = PRIVATE / "host/saves/legacy-copy"
sys.path.insert(0, str(ROOT / "tools/architecture"))
from nbt_read import read

IDS = {"dynasty:healing_talisman", "dynasty:vajra_talisman", "dynasty:quest_ledger", "ftbquests:book"}


def chunk_roots(path, image):
    if len(image) < 8192 or len(image) % 4096:
        raise ValueError(f"Invalid region length in {path}")
    _, rx, rz, _ = path.name.split(".")
    occupied = {0, 1}
    for i in range(1024):
        loc = int.from_bytes(image[4*i:4*i+4], "big")
        if not loc:
            continue
        start, size = divmod(loc, 256)
        sectors = set(range(start, start + size))
        if not size or occupied.intersection(sectors) or (start + size) * 4096 > len(image):
            raise ValueError(f"Overlapping or missing sector in {path}")
        occupied.update(sectors)
        pos = start * 4096
        length = int.from_bytes(image[pos:pos+4], "big")
        if not 1 < length <= size * 4096 - 4 or image[pos+4] != 2:
            raise ValueError(f"Unrecognized chunk encoding in {path}")
        raw = zlib.decompress(image[pos+5:pos+4+length])
        chunk = read(raw)
        x, z = 32 * int(rx) + i % 32, 32 * int(rz) + i // 32
        coords = chunk["Position"] if path.parent.name == "entities" else [chunk["xPos"], chunk["zPos"]]
        if list(coords) != [x, z]:
            raise ValueError(f"Chunk position differs from region header in {path}")
        yield (x, z), chunk


def inspect(value, counts, hits, origin):
    if isinstance(value, dict):
        kind = value.get("id")
        if isinstance(kind, str) and isinstance(value.get("Count"), int):
            counts["saved_item_stacks"] += 1
            if kind in IDS:
                hits.append({"holder": origin, "id": kind, "count": value["Count"], "slot": value.get("Slot")})
        if "LootTable" in value:
            counts["unopened_loot_references"] += 1
        for child in value.values():
            inspect(child, counts, hits, origin)
    elif isinstance(value, list):
        for child in value:
            if isinstance(child, (dict, list)):
                inspect(child, counts, hits, origin)


def main():
    manifest = (PRIVATE / "readiness-inputs-only.json").read_bytes()
    if sha256(manifest).hexdigest() != "2c8ef109d15f7c349be9a1940f4f89d487805571dddb4d45ee2989b3a75b0fb3":
        raise ValueError("Private world preparation changed")
    bindings = json.loads(manifest)["copied_owned_world_sha256"]
    regions = {k for k in bindings if k.endswith(".mca") and Path(k).parent.name in ("entities", "region")}
    actual = {p.relative_to(WORLD).as_posix() for p in WORLD.rglob("*.mca") if p.parent.name in ("entities", "region")}
    if not regions or regions != actual:
        raise ValueError("World region set differs from its frozen manifest")
    records = {}
    for key in sorted(regions):
        path = WORLD / key
        raw = path.read_bytes()
        if sha256(raw).hexdigest() != bindings[key]:
            raise ValueError(f"Changed archived input: {key}")
        counts, hits = Counter(), []
        entity_region = path.parent.name == "entities"
        for position, chunk in chunk_roots(path, raw):
            counts["chunks"] += 1
            holders = chunk["Entities"] if entity_region else chunk.get("block_entities", [])
            counts["entities" if entity_region else "block_entities"] += len(holders)
            for holder in holders:
                inspect(holder, counts, hits, {"chunk": position, "type": holder.get("id")})
        records[key] = {"sha256": bindings[key], "counts": counts, "matched_stacks": hits}
    print(json.dumps(records, indent=2))


if __name__ == "__main__":
    main()
