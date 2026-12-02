"""Compare native 1.20.1 armor with five Dynasty UVs and fixed reference pairs."""
from collections import defaultdict
from hashlib import sha1, sha256
from io import BytesIO
import json
from pathlib import Path
from zipfile import ZipFile

from PIL import Image, ImageDraw

HERE = Path(__file__).resolve().parent
ART = HERE.parent
ROOT = HERE.parents[2]
INTAKE = ART / "armor-open-face-intake-20261202"
GAME = Path.home() / ".gradle/caches/forge_gradle/minecraft_repo/versions/1.20.1"
ATLAS = "assets/minecraft/textures/models/armor"
SUITES = ("bronze", "general", "jade", "sky", "xuantian")
VANILLA = ("iron", "gold", "diamond", "netherite", "chainmail", "leather")


def read(path):
    return json.loads(path.read_text())


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def checked(record, base=ROOT):
    path = base / (record.get("path") or record["local_path"])
    assert digest(path) == record["sha256"], path
    return Image.open(path).convert("RGBA")


def pixels(rect):
    x0, y0, x1, y1 = rect
    return [(x, y) for y in range(y0, y1) for x in range(x0, x1)]


def measure(pair, rects):
    head, leggings = pair
    areas = {key: (head if key in ("head", "hat") else leggings).crop(rect)
             for key, rect in rects.items()}
    assert head.size == leggings.size == (64, 32)
    # Same projected UV for the two north faces. This is a static mask, not a position/angle simulation.
    occlusion = Image.new("RGBA", (8, 8))
    for uv in pixels((0, 0, 8, 8)):
        occlusion.putpixel(uv, areas["hat"].getpixel(uv) if areas["hat"].getpixel(uv)[3] else areas["head"].getpixel(uv))
    areas["front_combined"] = occlusion
    coverage = {}
    for name, img in areas.items():
        masks = ["".join("#" if img.getpixel((x, y))[3] else "." for x in range(img.width))
                 for y in range(img.height)]
        coverage[name] = {"alpha_rows": masks, "visible": sum(line.count("#") for line in masks)}
    coverage["upper_side_overflow"] = {
        face: sum(row.count("#") for row in coverage[face]["alpha_rows"][:7])
        for face in ("NORTH", "SOUTH", "WEST", "EAST")
    }
    return coverage, areas


def controls():
    edition = read(GAME / "version.json")["downloads"]["client"]
    bundle = GAME / "client.jar"
    data = bundle.read_bytes()
    assert sha1(data).hexdigest() == edition["sha1"]
    assets = {}
    controls = {}
    with ZipFile(BytesIO(data)) as archive:
        def texture(name):
            path = f"{ATLAS}/{name}.png"
            data = archive.read(path)
            assets[path] = sha256(data).hexdigest()
            return Image.open(BytesIO(data)).convert("RGBA")

        for family in VANILLA:
            layers = []
            for n in (1, 2):
                image = texture(f"{family}_layer_{n}")
                if family == "leather":
                    image = Image.alpha_composite(image, texture(f"{family}_layer_{n}_overlay"))
                layers.append(image)
            controls["minecraft:" + family] = layers
    return controls, {"client": edition, "assets": assets}


def previous():
    reviewed = ART / "armor-existing-group-applicability-20261129/reference-readback.json"
    fixed = read(INTAKE / "pinned-originals.json")
    cases = {
        key: [checked(entry) for entry in row["worn"]]
        for key, row in read(reviewed)["cases"].items()
        if len(row["worn"]) == 2
    }
    for namespace, cohort in fixed.items():
        assets = {Path(entry["repo_path"]).name: entry for entry in cohort["files"]}
        for design in cohort["design_ids"]:
            cases[f"{namespace}:{design}"] = [checked(assets[f"{design}_layer_{n}.png"], INTAKE) for n in (1, 2)]
    blue = read(INTAKE / "blue-skies-readback.json")["consulted_archive_entries"]
    for name in ("aquite", "charoite", "diopside", "horizonite", "pyrope", "shadow"):
        cases[f"blue_skies:{name}"] = [checked(blue[f"assets/blue_skies/textures/models/armor/{name}_layer_{n}.png"], INTAKE)
                                    for n in (1, 2)]
    paired = ART / "armor-pinned-pair-intake-20261129/slot-and-dedup-readback.json"
    for key, row in read(paired)["cases"].items():
        if row["dedicated_head"] is None:
            cases[key] = [checked(meta) for meta in row["atlases"][:2]]
    original = ART / "armor-open-face-waist-20261120/reference-face-evidence.json"
    silver, = [entry for entry in read(original) if entry["label"].startswith("Caverns")]
    cases["caverns_and_chasms:silver"] = [checked(meta) for meta in silver["atlas"]]
    assert all(a.size == b.size == (64, 32) for a, b in cases.values())
    inputs = [reviewed, paired, original, INTAKE / "pinned-originals.json", INTAKE / "blue-skies-readback.json",
              INTAKE / "blue-skies-binding.json"]
    return cases, {str(p.relative_to(ROOT)): digest(p) for p in inputs}


def make_sheet(name, ordered, images):
    sheet = Image.new("RGB", (450, len(ordered) * 85 + 25), "#42494d")
    draw = ImageDraw.Draw(sheet)
    draw.text((8, 6), "UV crops, nearest-neighbor / static source imagery", fill="#f2f1ed")
    for i, key in enumerate(ordered):
        y = 25 + 85 * i
        draw.text((8, y), key, fill="#f2f1ed")
        x = 8
        for face in ("head", "hat", "front_combined", "NORTH", "SOUTH", "WEST", "EAST", "DOWN", "UP"):
            img = images[key][face]
            enlarged = img.resize((img.width * 4, img.height * 4), Image.Resampling.NEAREST)
            draw.rectangle((x, y + 15, x + enlarged.width - 1, y + 14 + enlarged.height), fill="#90999e")
            sheet.paste(enlarged, (x, y + 15), enlarged)
            draw.text((x, y + 65), {"front_combined": "union", "DOWN": "top cap", "UP": "lower cap"}.get(face, face), fill="#f2f1ed")
            x += max(enlarged.width + 10, 43)
    sheet.save(HERE / name)


def audit():
    uv = ART / "armor-worn-uv-20261102/uv-contract.json"
    target_receipt = INTAKE / "protected-dynasty.json"
    contract = read(uv)
    assert contract["layer_for_slot"] == {"HEAD": 1, "CHEST": 1, "FEET": 1, "LEGS": 2}
    assert "body" in contract["slot_parts"]["LEGS"] and "body" in contract["slot_parts"]["CHEST"]
    def normal_rect(face):
        x0, y0, x1, y1 = face["rect"]
        return [min(x0,x1), min(y0,y1), max(x0,x1), max(y0,y1)]
    rects = {part: normal_rect(next(face for face in contract["parts"][part]["faces"]
                                    if face["direction"] == "NORTH")) for part in ("head", "hat")}
    rects.update({face["direction"]: normal_rect(face) for face in contract["parts"]["body"]["faces"]})
    target = read(target_receipt)["targets"]
    pairs = {}
    for family in SUITES:
        h, l = [target[f"dynasty:{family}_{slot}"] for slot in ("helmet", "leggings")]
        assert (h["possible_edit_rectangles"] | l["possible_edit_rectangles"]) == rects
        pairs["dynasty:" + family] = [checked(h["asset"]), checked(l["asset"])]
    vanilla, provenance = controls()
    cases, input_hashes = previous()
    coverage, images = {}, {}
    for key, pair in (pairs | vanilla | cases).items():
        coverage[key], images[key] = measure(pair, rects)
    aggregate = {}
    for selection, faces in (("head", ("head","hat")), ("waist",("NORTH","SOUTH","WEST","EAST","DOWN","UP"))):
        partitions = defaultdict(list)
        for key, row in coverage.items():
            mask = tuple(tuple(row[face]["alpha_rows"]) for face in faces)
            partitions[mask].append(key)
        aggregate[selection] = list(partitions.values())
    make_sheet("five-dynasty-and-vanilla.png", list(pairs) + list(vanilla), images)
    make_sheet("candidate-control-faces.png", ["blue_skies:shadow", "blue_skies:diopside", "blue_skies:charoite",
                "divinerpg:bedrock", "divinerpg:tormented", "undergarden:utherium",
                "twilightforest:steeleaf", "jerotesvillage:rambler_leather"], images)
    report = {"coordinates": rects, "vanilla_provenance": provenance,
              "input_sha256": input_hashes | {str(p.relative_to(ROOT)): digest(p) for p in (uv, target_receipt)},
              "scoped_native_masks": aggregate, "coverage": coverage, "classes_loaded": 0,
              "scope": "raw atlas alpha; occupancy groups are technical comparisons"}
    (HERE / "uv-mask-audit.json").write_text(json.dumps(report, indent=2) + "\n")


if __name__ == "__main__":
    audit()
