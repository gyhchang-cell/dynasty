"""Resolve held armor references from pinned local sources and read a partial candidate."""
import hashlib
import json
import re
from pathlib import Path

from PIL import Image, ImageDraw

OUT = Path(__file__).resolve().parent
ROOT = OUT.parents[2]
LEDGER = ROOT / "docs/art/armor-untouched-priority-20261120/combined-semantic-ledger.json"
CAVES = ROOT / "build/creature-reference-1000/AlexModGuy__AlexsCaves"
ALT_CAVES = ROOT / "tools/cod4/immune-feedback-research/sources/AlexModGuy__AlexsCaves"
JAVA = "src/main/java/com/github/alexmodguy/alexscaves"
WEAR = "src/main/resources/assets/alexscaves/textures/armor"


def load(path):
    return json.loads(path.read_bytes())


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def checked_member(root, entry, tree, needles=()):
    p = root / entry
    raw = p.read_bytes()
    blob = hashlib.sha1(f"blob {len(raw)}\0".encode() + raw).hexdigest()
    assert blob == tree[entry], p
    data = {"path": str(p.relative_to(ROOT)), "sha256": sha(raw), "blob": blob}
    if needles:
        lines = raw.decode().splitlines()
        data["lines"] = {
            part: [i for i, line in enumerate(lines, 1) if part in line] for part in needles
        }
        assert all(data["lines"].values())
    return data


def save(name, payload):
    (OUT / name).write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n")


def darkness():
    tree_path = CAVES / "research-tree.json"
    tree = load(tree_path)
    commit = load(CAVES / "source.json")["sha"]
    assert commit == load(ALT_CAVES / "source.json")["commit"] == tree["sha"]
    blobs = {row["path"]: row["sha"] for row in tree["tree"]}
    registry = f"{JAVA}/server/item/ACItemRegistry.java"
    registrations = checked_member(ALT_CAVES, registry, blobs, ('register("hood_of_darkness"', 'register("cloak_of_darkness"'))
    line_pattern = r'register\("([^"]+)",[^\n]+new DarknessArmorItem\([^,]+, ArmorItem.Type.(\w+)'
    slots = dict(re.findall(line_pattern, (ALT_CAVES / registry).read_text()))
    assert slots == {"hood_of_darkness": "HELMET", "cloak_of_darkness": "CHESTPLATE"}
    sources = [registrations]
    for path, needles in {
        "server/item/DarknessArmorItem.java": ("implements CustomArmorPostRender", "textures/armor/darkness_armor.png"),
        "client/model/layered/ACModelLayers.java": ("registerLayerDefinition(DARKNESS_ARMOR",),
        "client/model/layered/DarknessArmorModel.java": ('addOrReplaceChild("hood"', 'addOrReplaceChild("gem"', "128, 128"),
        "client/render/item/ACArmorRenderProperties.java": ("getEyesAlphaEnabled(DARKNESS_ARMOR_GLOW)", "entityTranslucent(texture)"),
        "mixin/client/HumanoidArmorLayerMixin.java": ("setPartVisibility((HumanoidModel) armorModel", "renderCustomArmor("),
    }.items():
        sources.append(checked_member(CAVES, f"{JAVA}/{path}", blobs, needles))
    images = [checked_member(CAVES, f"{WEAR}/{name}.png", blobs)
              for name in ("darkness_armor", "darkness_armor_glow")]
    textures = [Image.open(ROOT / row["path"]).convert("RGBA") for row in images]
    assert all(im.size == (128, 128) for im in textures)
    regions = {
        "head_hood_north": (40, 8, 48, 16),
        "hood_lower_north": (80, 124, 92, 128),
        "chest_gem_north": (59, 125, 62, 128),
    }
    page = Image.new("RGB", (414, 294), "#aeb8c0")
    draw = ImageDraw.Draw(page)
    facts = {}
    for i, im in enumerate(textures):
        y = 6 + i * 145
        draw.text((6, y), ("Base", "Glow")[i], fill="#172332")
        page.paste(im, (6, y + 14), im)
        for j, (name, box) in enumerate(regions.items()):
            x = 145 + j * 89
            crop = im.crop(box)
            display = crop.resize((crop.width * 6, crop.height * 6), Image.Resampling.NEAREST)
            draw.text((x, y), ("Hood N", "Hood rim N", "Gem N")[j], fill="#172332")
            draw.rectangle((x, y + 14, x + display.width - 1, y + 13 + display.height), fill="#697586")
            page.paste(display, (x, y + 14), display)
            facts.setdefault(name, {"rect": box, "nonzero_alpha": []})
            facts[name]["nonzero_alpha"].append(sum(crop.getchannel("A").histogram()[1:]))
    page.save(OUT / "darkness-pinned-atlas-crops.png")
    save("darkness-source-readback.json", {
        "commit": commit, "slots": {f"alexscaves:{item}": slot for item, slot in slots.items()},
        "sources": sources, "atlas_provenance": images, "uv_patches": facts,
        "scope": "partial HEAD + CHEST reference only, 0 whole-set credit",
        "game_verified": False,
    })


def frontier():
    home = ROOT / "build/item-use-references/TeamLapen__Werewolves"
    addon = ROOT / "tools/cod4/legacy-migration-acceptance/.work/sources/TeamLapen__Werewolves"
    source = load(home / "source.json")
    tree_path = home / "tree.json"
    tree = load(tree_path)
    assert source["sha"] == tree["sha"] == load(addon / "source.json")["sha"]
    entries = {row["path"]: row["sha"] for row in tree["tree"]}
    armor = "src/main/resources/assets/werewolves/textures/models/armor"
    proof = {}
    for family in ("silver", "pelt", "dark_pelt", "white_pelt"):
        refs = [f"{armor}/{family}_layer_{n}.png" for n in (1, 2)]
        if family != "silver":
            refs.append(f"{armor}/{family}_helmet.png")
        assert not any((path / name).is_file() for path in (home, addon) for name in refs)
        proof[family] = [{"entry": name, "git_blob": entries[name], "local_bytes": False} for name in refs]
    item = "src/main/java/de/teamlapen/werewolves/items/"
    java = "src/main/java/de/teamlapen/werewolves"
    registry = [f'register("{f}_{slot}"' for f in proof for slot in ("helmet", "chestplate", "leggings", "boots")]
    sources = [
        checked_member(addon, f"{java}/core/ModItems.java", entries, registry),
        checked_member(addon, f"{java}/core/ModArmorMaterials.java", entries,
                       ("new ArmorMaterial.Layer(WResourceLocation.mod(name))", 'register("silver"', 'register("pelt"')),
        checked_member(addon, f"{java}/client/extensions/ItemExtensions.java", entries,
                       ("equipmentSlot == EquipmentSlot.HEAD ? WolfHeadModel.getInstance",)),
        checked_member(home, item + "SilverArmorItem.java", entries, ("super(ModArmorMaterials.SILVER",)),
        checked_member(home, item + "WolfPeltArmorItem.java", entries, ("consumer.accept(ItemExtensions.WOLF_PELT)", "slot == EquipmentSlot.HEAD")),
    ]
    old = load(LEDGER)
    assert not any(k.startswith("werewolves:") for k in old["case_to_group"])
    save("held-werewolves-inputs.json", {
        "commit": source["sha"], "tree_sha256": sha(tree_path.read_bytes()), "candidate_atlases": proof,
        "local_source_verified": sources, "four_slot_registration_count": len(registry),
        "decision": "Three pelt tiers share a head hook, treat as one candidate until art and geometry comparison. Silver uses the material path. All require original PNGs and semantic reading.",
        "formal_new_credit": 0,
    })
    assert old["validated_independent_design_total"] is None
    group_count = len(old["groups"])
    assert group_count == len(set(old["case_to_group"].values())) == old["conservative_learning_groups"]
    save("gate-readback.json", {
        "ledger": str(LEDGER.relative_to(ROOT)), "sha256": sha(LEDGER.read_bytes()),
        "required": old["required_distinct_related_designs"],
        "historic_groups_in_20261120_slice": group_count,
        "unfilled_if_all_historic_groups_qualified": old["required_distinct_related_designs"] - group_count,
        "independently_accepted_whole_keys_visible_in_slice":
            [x["whole_key"] for x in old["local_independently_accepted_whole_families"]],
        "pending_whole_records_in_separate_sections": len(old["pending_whole_families"]),
        "pending_config_records_in_separate_sections": len(old["pending_whole_configurations"]),
        "verified_global_applicable_total": None, "exact_global_gap": None,
        "gate_met": False, "formal_new_credit": 0,
    })


if __name__ == "__main__":
    darkness()
    frontier()
