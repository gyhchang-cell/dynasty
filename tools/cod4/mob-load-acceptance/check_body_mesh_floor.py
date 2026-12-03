"""Compare shipped body meshes with the complete COD1 BASIC roster and the archived baked probe."""
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[3]
PROBE = ROOT / "docs/cod4/audit-20261022/mob-load-acceptance/run-03"
FROZEN = ROOT / "tools/cod4/mob-load-acceptance/.work/frozen/src/main/resources"
CARRIERS = ("dynasty-1.4.0-modrinth.mrpack", "dynasty-1.4.0.mrpack", "dynasty-modpack-1.4.0.zip")


def check(condition, message):
    if not condition:
        raise ValueError(message)


def body_counts(data):
    if "parts" in data:
        return len(data["parts"]), 6 * len(data["parts"])
    geometry, = data["minecraft:geometry"]
    cubes = [cube for bone in geometry["bones"] for cube in bone.get("cubes", [])]
    faces = sum(len(cube["uv"]) if isinstance(cube["uv"], dict) else 6 for cube in cubes)
    return len(cubes), faces


def verify():
    check(json.loads((PROBE / "geometry-only-finished.json").read_bytes()).get("complete") is True,
          "Historical native probe did not finish")
    basic = json.loads((PROBE / "native-cod1-geometry.json").read_bytes())
    secondary = json.loads((PROBE / "native-geometry.json").read_bytes())["secondary"]
    definitions = json.loads((ROOT / "docs/blueprint-cod1/content-definitions.json").read_bytes())
    roster = json.loads((ROOT / "docs/cod4/secondary-roster.json").read_bytes())
    check({e["id"].split(":")[1] for e in definitions["entries"] if e["category"] == "BASIC"} == basic.keys(),
          "Native BASIC roster does not match the design catalogue")
    check(len(basic) == len(secondary) == 30 and {e["id"] for e in roster} == secondary.keys(),
          "Unexpected roster")
    bodies = {}
    installed = ROOT / "modpack/mods/dynasty-1.4.0.jar"
    with ZipFile(installed) as mod:
        for mob, entry in (basic | secondary).items():
            domain, path = entry["resource"].split(":")
            member = f"assets/{domain}/{path}"
            data = mod.read(member)
            check(data == (FROZEN / member).read_bytes() == (ROOT / "src/main/resources" / member).read_bytes(),
                  f"Historical, source and installed model differ for {mob}")
            check(body_counts(json.loads(data)) == (entry["cuboids"], entry["quads"]), f"Baked count differs: {mob}")
            bodies[member] = sha256(data).hexdigest()
    check(len(bodies) == 60, "Distinct body resources expected")
    names = set(bodies)
    for pack in (ROOT / "modpack/resourcepacks").glob("*/assets"):
        check(not any((pack.parent / name).is_file() for name in names), f"Loose body override in {pack}")
    for pack in [*installed.parent.glob("*.jar"), *(ROOT / "modpack/resourcepacks").glob("*.zip")]:
        if pack == installed:
            continue
        with ZipFile(pack) as extra:
            check(not names.intersection(extra.namelist()), f"Possible body override in {pack}")
    for filename in CARRIERS:
        with ZipFile(ROOT / "dist" / filename) as carrier:
            for path in carrier.namelist():
                if path.startswith("overrides/mods/") and path.endswith(".jar") and path != "overrides/mods/" + installed.name:
                    with ZipFile(BytesIO(carrier.read(path))) as extra:
                        check(not names.intersection(extra.namelist()), f"Mod body override in {filename} / {path}")
                if path.startswith("overrides/resourcepacks/") and path.endswith(".zip"):
                    with ZipFile(BytesIO(carrier.read(path))) as extra:
                        check(not names.intersection(extra.namelist()), f"Override in {filename} / {path}")
                if path.startswith("overrides/resourcepacks/") and "/assets/" in path:
                    check("assets/" + path.split("/assets/", 1)[1] not in names, f"Loose body override: {path}")
            with ZipFile(BytesIO(carrier.read("overrides/mods/dynasty-1.4.0.jar"))) as mod:
                for path, digest in bodies.items():
                    check(sha256(mod.read(path)).hexdigest() == digest, f"{filename} differs at {path}")
    floor = min(e["quads"] for e in basic.values())
    return {
        "scope": "Default packaged body mesh faces, with run-03 baked counts. Excludes held items, layers, visibility and performance.",
        "basic_roster_count": len(basic), "secondary_roster_count": len(secondary),
        "basic_floor_quads": floor, "basic_at_floor": sorted(mob for mob, e in basic.items() if e["quads"] == floor),
        "below_or_equal_to_every_basic": {mob: e["quads"] for mob, e in secondary.items() if e["quads"] <= floor},
        "remaining_for_specific_comparison": sorted(mob for mob, e in secondary.items() if e["quads"] > floor),
        "model_sha256": bodies, "carriers": CARRIERS,
    }


if __name__ == "__main__":
    print(json.dumps(verify(), ensure_ascii=False, indent=2))
