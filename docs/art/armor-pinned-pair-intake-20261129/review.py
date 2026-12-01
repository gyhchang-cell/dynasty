"""Analyze actual alpha layouts and retained slot bindings for ten studied sets."""
import hashlib
import json
from pathlib import Path

from PIL import Image, ImageDraw

OUT = Path(__file__).resolve().parent
ROOT = OUT.parents[2]
ART = OUT.parent
HISTORIC = ART / "armor-untouched-priority-20261120/combined-semantic-ledger.json"
PREVIOUS = ART / "armor-existing-group-applicability-20261129/reference-readback.json"
SLOTS = ("helmet", "chestplate", "leggings", "boots")
HEAD = (8, 8, 16, 16)
HAT = (40, 8, 48, 16)
WAIST = {
    "west": (16, 20, 20, 32),
    "north": (20, 20, 28, 32),
    "east": (28, 20, 32, 32),
    "south": (32, 20, 40, 32),
    "top_in_model": (20, 16, 28, 20),
}
GROUPS = {
    "cyclic:copper": ("standard_material_template", "shared copper/emerald masks"),
    "cyclic:emerald": ("standard_material_template", "shared copper/emerald masks"),
    "cyclic:crystal": ("standard_material_template", "same layer-2 alpha as copper; extended nasal guard"),
    "werewolves:silver": ("standard_material_template", "different waist cut; default hull remains comparable"),
    "werewolves:pelt": ("wolf_head_hood_technical_candidate", "one shared wolf-head model and tier masks"),
    "werewolves:dark_pelt": ("wolf_head_hood_technical_candidate", "same alpha, model and role as pelt"),
    "werewolves:white_pelt": ("wolf_head_hood_technical_candidate", "same alpha, model and role as pelt"),
    "deep_aether:skyjade": ("standard_material_template", "old ledger name; now full fixed slot binding"),
    "deep_aether:stratus": ("standard_material_template", "old ledger name; now full fixed slot binding"),
    "deep_aether:stormforged": ("aether_valkyrie_white_gold_crown", "old ledger group, not another Valkyrie credit"),
}
TARGETS = {
    "bronze_helmet": ("cyclic:copper",),
    "bronze_leggings": ("cyclic:copper", "werewolves:silver"),
    "general_helmet": ("werewolves:silver", "cyclic:crystal"),
    "general_leggings": ("werewolves:silver",),
    "jade_helmet": ("deep_aether:skyjade", "cyclic:emerald"),
    "jade_leggings": ("deep_aether:skyjade", "cyclic:emerald"),
    "sky_helmet": ("deep_aether:stormforged", "deep_aether:stratus"),
    "sky_leggings": ("deep_aether:stratus", "deep_aether:stormforged"),
    "xuantian_helmet": ("deep_aether:stormforged",),
    "xuantian_leggings": ("deep_aether:stormforged", "werewolves:silver"),
}


def read(p):
    return json.loads(p.read_bytes())


def sha(data):
    return hashlib.sha256(data).hexdigest()


def path_record(path, expected=None):
    raw = (ROOT / path).read_bytes()
    digest = sha(raw)
    assert expected is None or expected == digest, path
    return {"path": str(path), "sha256": digest}


def mask(im, box):
    return ["".join("#" if im.getpixel((x, y))[3] else "." for x in range(box[0], box[2]))
            for y in range(box[1], box[3])]


def ingest():
    index = read(OUT / "pinned-originals.json")
    deep = read(OUT / "deep-aether-pin.json")
    files = {f"{a['namespace']}/{Path(a['entry']).stem}": path_record(a["local"], a["sha256"]) for a in index}
    files.update({f"deep_aether/{Path(a['entry']).stem}": path_record(a["path"], a["sha256"])
                  for a in deep["matching_local_release_atlases"]})
    cyclic = Path("tools/cod4/armor-acceptance/.work/research-sources/Lothrazar__Cyclic/"
                  "src/main/java/com/lothrazar/cyclic/registry")
    registry = cyclic / "ItemRegistry.java"
    materials = cyclic / "MaterialRegistry.java"
    cyclic_tree = read(ROOT / cyclic.parents[6] / "tree.json")
    cyclic_entries = {item["path"]: item["sha"] for item in cyclic_tree["tree"]}
    for path in (registry, materials):
        raw = (ROOT / path).read_bytes()
        blob = hashlib.sha1(f"blob {len(raw)}\0".encode() + raw).hexdigest()
        assert blob == cyclic_entries[str(path.relative_to(cyclic.parents[6]))]
    ww = read(ART / "armor-unregistered-frontier-20261129/held-werewolves-inputs.json")
    wolf_base = Path("tools/cod4/legacy-migration-acceptance/.work/sources/TeamLapen__Werewolves")
    wolf_tree = {item["path"]: item["sha"] for item in read(ROOT / wolf_base / "tree.json")["tree"]}
    wolf_models = []
    for suffix in ("client/model/armor/WolfHeadModel.java", "client/core/ModModelRender.java"):
        entry = "src/main/java/de/teamlapen/werewolves/" + suffix
        raw = (ROOT / wolf_base / entry).read_bytes()
        assert hashlib.sha1(f"blob {len(raw)}\0".encode() + raw).hexdigest() == wolf_tree[entry]
        wolf_models.append(path_record(wolf_base / entry))
    for case in ("copper", "emerald", "crystal"):
        for s in SLOTS:
            assert f'register("{case}_{s}"' in (ROOT / registry).read_text()
        assert f'ModCyclic.MODID, "{case}"' in (ROOT / materials).read_text()
    assert ww["four_slot_registration_count"] == 16
    for row in ww["local_source_verified"]:
        path_record(row["path"], row["sha256"])
    for row in deep["sources"]:
        path_record(row["path"], row["sha256"])
    with (OUT / "deep-aether-source/DAItems.java").open() as f:
        declaration = f.read()
    for case in ("skyjade", "stratus", "stormforged"):
        for s in SLOTS:
            assert f'register("{case}_{s}"' in declaration
    assert "slot == EquipmentSlot.LEGS ? 2 : 1" in (OUT / "deep-aether-source/DaArmorItem.java").read_text()
    return files, {
        "cyclic": [path_record(p) for p in (registry, materials)],
        "werewolves": ww["local_source_verified"] + wolf_models,
        "deep_aether": deep["sources"],
    }


def draw_tile(page, x, y, crop, scale):
    tile = crop.resize((crop.width * scale, crop.height * scale), Image.Resampling.NEAREST)
    page.paste(tile, (x, y), tile)


def main():
    files, bindings = ingest()
    index = read(HISTORIC)["case_to_group"]
    old = read(PREVIOUS)["cases"]
    results = {}
    page = Image.new("RGB", (620, 190 * len(GROUPS) // 2), "#adb6bf")
    ink = ImageDraw.Draw(page)
    for n, (key, (disposition, reason)) in enumerate(GROUPS.items()):
        ns, item = key.split(":")
        tag = f"{ns}/{item}"
        places = [files[f"{tag}_layer_{i}"] for i in (1, 2)]
        a, b = [Image.open(ROOT / p["path"]).convert("RGBA") for p in places]
        extra = files.get(f"{tag}_helmet")
        hood = Image.open(ROOT / extra["path"]).convert("RGBA") if extra else a
        assert a.size == b.size == hood.size == (64, 32), key
        x, y = (n % 2) * 310 + 8, (n // 2) * 190 + 5
        ink.text((x, y), tag, fill="#162438")
        draw_tile(page, x, y + 20, a, 2)
        draw_tile(page, x + 133, y + 20, b, 2)
        draw_tile(page, x, y + 105, hood.crop(HEAD), 5)
        draw_tile(page, x + 60, y + 105, b.crop(WAIST["north"]), 5)
        if extra:
            draw_tile(page, x + 121, y + 103, hood, 2)
        results[key] = {
            "native_ids": [f"{key}_{s}" for s in SLOTS],
            "atlases": places, "dedicated_head": extra, "historic_group": index.get(key),
            "proposed_disposition": disposition, "reason": reason,
            "full_alpha_sha": [sha(im.getchannel("A").tobytes()) for im in (a, b, hood)],
            "head_north": mask(hood, HEAD), "hat_north_default_only": None if extra else mask(a, HAT),
            "leggings_body": {part: mask(b, box) for part, box in WAIST.items()},
        }
    assert results["cyclic:copper"]["full_alpha_sha"] == results["cyclic:emerald"]["full_alpha_sha"]
    assert results["cyclic:copper"]["full_alpha_sha"][1] == results["cyclic:crystal"]["full_alpha_sha"][1]
    assert all(results[f"werewolves:{name}_pelt"]["full_alpha_sha"] == results["werewolves:pelt"]["full_alpha_sha"]
               for name in ("dark", "white"))
    assert results["cyclic:copper"]["head_north"] == old["aether:valkyrie"]["wear_mask"]["head_north"]["mask"]
    assert results["cyclic:copper"]["leggings_body"]["north"] == old["twilightforest:ironwood"]["wear_mask"]["waist_north"]["mask"]
    assert len(TARGETS) == 10 and all(ref in results for refs in TARGETS.values() for ref in refs)
    page.save(OUT / "original-crop-review.png")
    (OUT / "slot-and-dedup-readback.json").write_text(json.dumps({
        "cases": results, "binding_sources_by_project": bindings,
        "targets": {f"dynasty:{key}": refs for key, refs in TARGETS.items()},
        "comparators": [path_record(str(p.relative_to(ROOT))) for p in (HISTORIC, PREVIOUS)],
        "formal_whole_reference_credit_added": 0, "gate_met": False,
    }, indent=2) + "\n")


if __name__ == "__main__":
    main()
