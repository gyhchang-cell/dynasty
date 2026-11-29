"""Verify the evidence for selected historic groups and build a ten-target review packet."""
import hashlib
import json
from pathlib import Path

from PIL import Image

OUT = Path(__file__).resolve().parent
ART = OUT.parent
ROOT = ART.parents[1]
LEDGER = ART / "armor-untouched-priority-20261120/combined-semantic-ledger.json"
SLOTS = ("helmet", "chestplate", "leggings", "boots")
BASE = {
    "twilightforest:ironwood": ("armor-ironwood-whole-20261114", "bindings-review.json",
                               "raw-uv-study.png"),
    "twilightforest:steeleaf": ("armor-steeleaf-whole-20261114", "four-slot-factory-evidence.json",
                               "raw-uv-study.png"),
    "jerotesvillage:rambler_leather": ("armor-rambler-leather-whole-20261114",
                                       "four-slot-binary-bindings.json", "raw-uv-source-study.png"),
    "aether:valkyrie": ("armor-valkyrie-whole-20261114",
                       "native-four-slot-factory-chains.json", "raw-uv-study.png"),
}
USES = {
    "bronze_helmet": ("twilightforest:ironwood", "pneumaticcraft:compressed_iron"),
    "bronze_leggings": ("twilightforest:ironwood", "pneumaticcraft:compressed_iron"),
    "general_helmet": ("pneumaticcraft:compressed_iron", "jerotesvillage:rambler_leather"),
    "general_leggings": ("pneumaticcraft:compressed_iron", "botania:terrasteel",
                         "immersiveengineering:steel"),
    "jade_helmet": ("twilightforest:steeleaf", "twilightforest:ironwood"),
    "jade_leggings": ("twilightforest:steeleaf", "botania:terrasteel"),
    "sky_helmet": ("aether:valkyrie", "jerotesvillage:rambler_leather"),
    "sky_leggings": ("aether:valkyrie", "botania:terrasteel"),
    "xuantian_helmet": ("aether:valkyrie", "jerotesvillage:rambler_leather"),
    "xuantian_leggings": ("aether:valkyrie", "botania:terrasteel"),
}
RECT = {
    "head_north": (1, (8, 8, 16, 16)),
    "hat_north": (1, (40, 8, 48, 16)),
    "waist_west": (2, (16, 20, 20, 32)),
    "waist_north": (2, (20, 20, 28, 32)),
    "waist_east": (2, (28, 20, 32, 32)),
    "waist_south": (2, (32, 20, 40, 32)),
    "model_y_min_cap": (2, (20, 16, 28, 20)),
    "model_y_max_cap": (2, (28, 16, 36, 20)),
}


def read(path):
    return json.loads(path.read_bytes())


def record(path, expected=None):
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    if expected is not None:
        assert digest == expected, path
    return {"path": str(path.relative_to(ROOT)), "sha256": digest}


def confirm(value):
    return record(ROOT / value["path"], value["sha256"])


def save(name, payload):
    (OUT / name).write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n")


def measurements(atlases):
    images = [Image.open(ROOT / p["path"]).convert("RGBA") for p in atlases]
    assert all(im.size == (64, 32) for im in images), atlases
    measures = {}
    for name, (layer, box) in RECT.items():
        view = images[layer - 1].crop(box)
        mask = ["".join("#" if view.getpixel((x, y))[3] else "." for x in range(view.width))
                for y in range(view.height)]
        measures[name] = {"uv": box, "mask": mask}
    return measures


def bin_cases():
    rows = {}
    for key, (directory, evidence, visual) in BASE.items():
        base = ART / directory
        provenance = base / "provenance.json"
        data = read(provenance)
        _, family = key.split(":")
        matched = [e for e in data["entries"] if e["entry"].endswith(".png")]
        icons = [e for e in matched if "/textures/item/" in e["entry"]]
        atlases = [e for e in matched if e not in icons]
        assert len(atlases) == 2 and sorted(Path(e["entry"]).stem.split("_")[-1] for e in atlases) == ["1", "2"]
        assert {Path(e["entry"]).stem for e in icons} == {f"{family}_{s}" for s in SLOTS}
        atlases = [record(base / e["local"], e["sha256"]) for e in sorted(atlases, key=lambda e: e["entry"])]
        icons = [record(base / e["local"], e["sha256"]) for e in icons]
        sources = [record(base / e["local"], e["sha256"]) for e in data["entries"] if e["entry"].endswith(".class")]
        assert sources
        rows[key] = {"slot_ids": [f"{key}_{s}" for s in SLOTS], "archives_sha256": data["archive_sha256"],
                     "worn": atlases, "icons": icons, "classes": sources,
                     "provenance": record(provenance), "binding": record(base / evidence),
                     "review_image": record(base / visual), "wear_mask": measurements(atlases)}
    return rows


def source_cases():
    metals = ART / "armor-steel-face-waist-20261120/bindings-and-faces.json"
    botania = ART / "armor-botania-waist-comparison-20261123/fixed-source-and-faces.json"
    rows = {}
    for key in ("pneumaticcraft:compressed_iron", "immersiveengineering:steel"):
        ns = key.split(":")[0]
        info = read(metals)[ns]
        assert {i["id"].split("_")[-1] for i in info["items"]} == set(SLOTS)
        atlases = [confirm(a) for a in info["atlases"]]
        rows[key] = {"source_commit": info["source_commit"], "slot_ids": [i["id"] for i in info["items"]],
                     "worn": atlases, "classes": [confirm(c) for c in info["java"]],
                     "icons": [confirm(i["icon"]) for i in info["items"]],
                     "binding": record(metals), "wear_mask": measurements(atlases)}
    data = read(botania)
    terra = data["cases"]["terrasteel"]
    assert set(i.split("_")[-1] for i in terra["slot_ids"]) == set(SLOTS)
    icons = [record(ROOT / p, h) for p, h in data["files"].items()
             if "/textures/item/terrasteel_" in p]
    assert len(icons) == 4
    rows["botania:terrasteel"] = {
        "source_commit": data["commit"], "slot_ids": terra["slot_ids"], "icons": icons,
        "worn": [record(ROOT / terra["atlas"], data["files"][terra["atlas"]])],
        "classes": [record(ROOT / p, h) for p, h in data["files"].items() if p.endswith(".java")],
        "binding": record(botania), "wear_mask": terra["crops"],
    }
    return rows


def target_packet():
    scopes = ART / "armor-open-face-waist-20261120/five-set-uv-scope.json"
    slots = ART / "armor-five-slot-provenance-20261126/slot-provenance.json"
    origin = ART / "armor-original-uv-20261120/origin-comparison.json"
    scope_index = read(scopes)["family_scopes"]
    old = {r["path"]: r for r in read(origin)["rows"]}
    slot_index = {r["id"]: r for r in read(slots)["rows"]}
    targets = {}
    for key, refs in USES.items():
        family, part = key.rsplit("_", 1)
        target_id = f"dynasty:{key}"
        slot = slot_index[target_id]
        scope = next(row for row in scope_index[family]["uv_work"] if target_id in row["target_ids"])
        icon_history = slot["icon_history"]
        icon_original = confirm(icon_history.get("v7_original") or icon_history["v6_original"])
        icon_release = confirm(icon_history.get("v7_output") or icon_history["v6_export"])
        icon = confirm(slot["icon"])
        assert icon_release["sha256"] == icon["sha256"]
        wear = confirm(slot["worn"])
        identity = old[wear["path"]]
        assert scope["atlas"] == wear["path"] and scope["sha256"] == wear["sha256"]
        assert wear["sha256"] == identity["earliest_asset_sha256"]
        assert len(scope["target_ids"]) == 1
        targets[target_id] = {
            "slot": part, "applicable_references": refs,
            "inventory": {"current": icon, "model": confirm(slot["model"]),
                          "selected_original": icon_original, "published": icon_release},
            "worn": {"current": wear, "founding_commit": identity["earliest_asset_commit"],
                     "scope": scope["editable_uv_bounds"],
                     "locked_pixels_outside_scope": scope["outside_editable_pixel_count"]},
        }
    return {
        "targets": targets,
        "reused_images": [record(ART / x) for x in (
            "armor-five-slot-provenance-20261126/slot-icon-history.png",
            "armor-original-uv-20261120/uv-source-comparison.png",
            "armor-worn-view-envelope-20261129/local-atlas-controls.png",
            "armor-worn-view-envelope-20261129/xuantian-hat-front-projection.png")],
        "receipts": [record(x) for x in (scopes, slots, origin)],
        "status": "original comparison and catalog prepared; production gate pending",
    }


def main():
    ledger = read(LEDGER)
    historical = ledger["case_to_group"]
    reference = {**bin_cases(), **source_cases()}
    groups = {}
    for key, row in reference.items():
        group = historical[key]
        groups.setdefault(group, []).append(key)
        row["historical_semantic_group"] = group
        row["applicable_targets"] = [f"dynasty:{target}" for target in USES if key in USES[target]]
    assert len(reference) == 7 and len(groups) == 6
    assert groups["vanilla_outline_elemental_palette"] == ["pneumaticcraft:compressed_iron", "immersiveengineering:steel"]
    assert all(len(row["slot_ids"]) == 4 for row in reference.values())
    assert all(k in reference for ids in USES.values() for k in ids)
    save("reference-readback.json", {
        "source_ledger": record(LEDGER), "historic_groups_in_index": ledger["conservative_learning_groups"],
        "reference_batches": [list(BASE), [k for k in reference if k not in BASE]],
        "cases": reference, "deduplicated_groups": groups,
        "verified_local_applicability_group_subtotal": len(groups),
        "formal_gate_credit_added": 0, "verified_global_total": None, "gate_met": False,
        "missing_keep": record(ART / "armor-unregistered-frontier-20261129/held-werewolves-inputs.json"),
    })
    save("ten-target-packet.json", target_packet())


if __name__ == "__main__":
    main()
