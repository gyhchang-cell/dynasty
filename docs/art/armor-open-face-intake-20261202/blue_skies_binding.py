"""Check Blue Skies armor registry instructions via the existing Python parser."""
import json
import subprocess
import sys

from followup import same_palette_pattern
from review import ART, HERE, ROOT, SLOTS, digest, dump, read

PARSER = ART / "armor-seng-fur-whole-20261114/read-class-python.py"
ORIGINALS = HERE / "originals" / "blue_skies"

LOCAL_STORE = {"helmet": ("op_4c", ""), "chestplate": ("op_4d", ""),
               "leggings": ("op_4e", ""), "boots": ("op_3a", "04")}
LOCAL_LOAD = {"helmet": ("op_2b", ""), "chestplate": ("op_2c", ""),
              "leggings": ("op_2d", ""), "boots": ("op_19", "04")}


def parse(name):
    return json.loads(subprocess.check_output([sys.executable, str(PARSER), str(ORIGINALS / f"{name}.class")]))


def method(klass, name):
    found, = [m for m in klass["methods"] if m["name"] == name]
    return found["instructions"]


def binding():
    input_data = read(HERE / "blue-skies-readback.json")
    for value in input_data["consulted_archive_entries"].values():
        assert digest(HERE / value["local_path"]) == value["sha256"]
    item = parse("SkyArmorItem")
    assert item["super"] == "net/minecraft/world/item/ArmorItem"
    methods = {m["name"]: m["descriptor"] for m in item["methods"]}
    assert "getArmorTexture" not in methods and "initializeClient" not in methods

    registry = parse("SkiesItems")
    init = method(registry, "init")
    exact_slots = {}
    for slot in SLOTS:
        index, = (i for i, inst in enumerate(init) if
                  f"ArmorItem$Type / {slot.upper()} /" in inst.get("constant", ""))
        store = init[index + 1]
        assert (store["op"], store["operands_hex"]) == LOCAL_STORE[slot]
        exact_slots[slot] = init[index:index + 2]

    material = parse("SkiesArmorMaterial")
    material_init = method(material, "<clinit>")
    ctor = method(material, "<init>")
    assert any("BlueSkies / find /" in inst.get("constant", "") for inst in ctor)
    name_accessor = method(material, "m_6082_")
    assert any(" / name / Ljava/lang/String;" in inst.get("constant", "") for inst in name_accessor)
    suite_bindings = {}
    for name, row in input_data["sets"].items():
        name_load, = (inst for inst in material_init if inst.get("constant") == name and inst["op"].startswith("ldc"))
        for slot, entry in row["items"].items():
            assert entry["registry_pool_has_id"] and entry["item_model"] and entry["item_icon"], entry
        bindings = {}
        for slot in SLOTS:
            item_id = f"{name}_{slot}"
            index, = (i for i, inst in enumerate(init)
                      if inst.get("constant") == item_id and inst["op"].startswith("ldc"))
            ctor_index, = (j for j in range(index + 5, index + 11)
                           if init[j].get("constant", "").startswith(
                               "com/legacy/blue_skies/items/SkyArmorItem / <init>"))
            instructions = init[index:ctor_index + 3]
            assert instructions[1]["constant"].endswith("/items/SkyArmorItem")
            assert f"SkiesArmorMaterial / {name.upper()} /" in instructions[3]["constant"]
            load = instructions[4]
            assert (load["op"], load["operands_hex"]) == LOCAL_LOAD[slot]
            assert instructions[-2]["constant"].startswith("com/legacy/blue_skies/registries/SkiesItems / register /")
            assert instructions[-1]["op"] == "putstatic" and f" / {item_id} /" in instructions[-1]["constant"]
            bindings[slot] = instructions
        suite_bindings[name] = {"material_name_load": name_load, "registry_instruction_slices": bindings}
    return {"parser": str(PARSER.relative_to(ROOT)), "parser_sha256": digest(PARSER),
            "sky_armor_item_super": item["super"], "sky_armor_item_declared_methods": methods,
            "type_locals": exact_slots, "material_constructor": ctor, "material_name_accessor": name_accessor,
            "suites": suite_bindings}


def compare():
    cases = {}
    earlier = read(HERE / "reference-readback.json")["sets"]
    current = read(HERE / "blue-skies-readback.json")["sets"]
    historical = read(ART / "armor-arcane-gold-whole-20261112/combined-semantic-ledger.json")["case_to_group"]
    for name, row in current.items():
        matches = {layer: [key for key, old in earlier.items()
                           if old["alpha_pair_sha256"][i] == row["alpha_pair_sha256"][i]]
                   for i, layer in enumerate(("layer_1", "layer_2"))}
        cases[name] = {"historical_group": historical.get("blue_skies:" + name),
                       "alpha_matches_previous_batch": matches}
    pairs = {}
    names = list(current)
    for i, first in enumerate(names):
        for second in names[i + 1:]:
            pairs[f"{first}/{second}"] = same_palette_pattern("blue_skies", first, second)
    return {"older_scope_matches": cases, "all_intra_source_pairs": pairs}


if __name__ == "__main__":
    dump("blue-skies-binding.json", binding())
    dump("blue-skies-dedup.json", compare())
