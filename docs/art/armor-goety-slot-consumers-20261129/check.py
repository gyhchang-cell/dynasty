"""Verify frozen Goety equipment bindings, then inspect actual atlas crops."""
import hashlib
import json
from pathlib import Path
from zipfile import ZipFile

from PIL import Image, ImageDraw

DEST = Path(__file__).resolve().parent
ROOT = DEST.parents[2]
SOURCE = ROOT / "tools/cod4/armor-acceptance/.work/research-sources/Polarice3__Goety-2"
IMAGES = ROOT / "build/art-reference-20261101/Polarice3__Goety-2"
LEDGER = ROOT / "docs/art/armor-untouched-priority-20261120/combined-semantic-ledger.json"
CONTRACT = ROOT / "docs/art/armor-worn-uv-20261102/uv-contract.json"
JAVA = "src/main/java/com/Polarice3/Goety"
ASSETS = "src/main/resources/assets/goety/textures/models/armor"
SLOTS = ("helmet", "chestplate", "leggings", "boots")
CASES = {
    "black_iron": {
        "class": "BlackIronArmor", "size": (64, 64),
        "crops": (
            ("Outer head N", 0, (9, 9, 19, 19)),
            ("Inner waist N", 1, (44, 13, 52, 15)),
            ("Inner body N", 1, (4, 23, 12, 35)),
            ("Inner shell N", 1, (4, 52, 12, 64)),
        ),
        "inner_boxes": ((0, 19, 8, 12, 4), (0, 48, 8, 12, 4), (40, 9, 8, 2, 4)),
    },
    "cursed_knight": {
        "class": "CursedKnightArmor", "size": (128, 64),
        "crops": (
            ("Outer head N", 0, (8, 8, 16, 16)),
            ("Outer visor N", 0, (9, 25, 19, 31)),
            ("Inner waist N", 1, (76, 32, 86, 35)),
            ("Inner body N", 1, (4, 42, 12, 54)),
            ("Inner breast N", 1, (57, 7, 66, 13)),
            ("Inner strip N", 1, (51, 14, 58, 18)),
        ),
        "inner_boxes": ((0, 38, 8, 12, 4), (50, 0, 9, 6, 7), (71, 27, 10, 3, 5)),
    },
    "dark": {
        "class": "DarkArmor", "size": (128, 64), "waist_child": "bottom",
        "crops": (
            ("Outer head N", 0, (9, 9, 19, 18)),
            ("Inner lower cloth N", 1, (38, 53, 48, 64)),
            ("Inner body N", 1, (6, 30, 16, 42)),
            ("Inner breast N", 1, (18, 44, 27, 50)),
            ("Inner cape N", 1, (65, 1, 74, 11)),
        ),
        "inner_boxes": ((0, 24, 10, 12, 6), (91, 25, 10, 12, 6), (33, 48, 10, 11, 5)),
    },
    "cursed_paladin": {
        "class": "CursedPaladinArmor", "size": (128, 64), "waist_child": "bottom",
        "crops": (
            ("Outer head N", 0, (9, 9, 17, 17)),
            ("Outer second shell N", 0, (101, 9, 109, 17)),
            ("Inner lower cloth N", 1, (38, 53, 48, 64)),
            ("Inner body N", 1, (6, 25, 16, 37)),
            ("Inner breast N", 1, (34, 26, 39, 34)),
            ("Inner cape N", 1, (65, 1, 74, 11)),
        ),
        "inner_boxes": ((0, 19, 10, 12, 6), (32, 24, 5, 8, 2), (33, 48, 10, 11, 5)),
    },
}


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def pin(base, path, tree):
    data = (base / path).read_bytes()
    blob = hashlib.sha1(f"blob {len(data)}\0".encode() + data).hexdigest()
    assert blob == tree[path], path
    return {"path": str((base / path).relative_to(ROOT)), "sha256": sha(data), "git_blob": blob}


def checked_ranges(repo, path, matches, tree):
    proof = pin(repo, path, tree)
    lines = (repo / path).read_text().splitlines()
    proof["line_evidence"] = {
        needle: [i for i, line in enumerate(lines, 1) if needle in line]
        for needle in matches
    }
    assert all(proof["line_evidence"].values()), path
    return proof


def crop_fact(texture, box):
    patch = texture.crop(box)
    alpha = patch.getchannel("A")
    histogram = alpha.histogram()
    return patch, {"rect": box, "nonzero_alpha": patch.width * patch.height - histogram[0],
                   "opaque": histogram[255], "size": patch.size,
                   "alpha_sha256": sha(alpha.tobytes()), "rgba_sha256": sha(patch.tobytes())}


def vertical_faces(u, v, width, height, depth):
    right = u + depth + width
    v += depth
    return {
        "WEST": (u, v, u + depth, v + height),
        "NORTH": (u + depth, v, right, v + height),
        "EAST": (right, v, right + depth, v + height),
        "SOUTH": (right + depth, v, right + depth + width, v + height),
    }


def main():
    fixed = json.loads((SOURCE / "source.json").read_bytes())
    tree = {row["path"]: row["sha"] for row in json.loads((SOURCE / "tree.json").read_bytes())["tree"]}
    known = json.loads(LEDGER.read_bytes())["case_to_group"]
    contract = json.loads(CONTRACT.read_bytes())
    forge = Path(contract["sources"]["HumanoidArmorLayer"]["jar"])
    consumers = {}
    markers = {
        "net/minecraft/client/renderer/entity/layers/HumanoidArmorLayer.java": ("this.setPartVisibility(", "getArmorModelHook(", "case LEGS:"),
        "net/minecraftforge/client/extensions/common/IClientItemExtensions.java": ("getGenericArmorModel(", "ForgeHooksClient.copyModelProperties(original, replacement);"),
        "net/minecraftforge/client/ForgeHooksClient.java": ("copyModelProperties(", "replacement.body.visible = original.body.visible;", "replacement.head.visible = original.head.visible;"),
        "net/minecraft/client/model/geom/ModelPart.java": ("for(ModelPart modelpart : this.children.values())", "if (this.visible)"),
    }
    with ZipFile(forge) as jar:
        for member, needles in markers.items():
            raw = jar.read(member)
            lines = raw.decode().splitlines()
            values = {s: [i for i, line in enumerate(lines, 1) if s in line] for s in needles}
            assert all(values.values()), member
            consumers[member] = {"sha256": sha(raw), "lines": values}

    page = Image.new("RGB", (610, 217 * len(CASES)), "#c7cdd4")
    draw = ImageDraw.Draw(page)
    evidence = {}
    for i, (name, case) in enumerate(CASES.items()):
        title = case["class"]
        caps = name.upper()
        prefix = f"goety:{name}"
        top = i * 217
        draw.text((7, top + 4), name, fill="#1b2630")
        models = [pin(IMAGES, f"{ASSETS}/{name}{suffix}.png", tree)
                  for suffix in ("_armor", "_armor_layer")]
        textures = [Image.open(ROOT / proof["path"]).convert("RGBA") for proof in models]
        assert all(im.size == case["size"] for im in textures), name
        for j, im in enumerate(textures):
            y = top + 21 + j * 96
            draw.text((7, y), ("Outer", "Legs")[j], fill="#1b2630")
            page.paste(im, (7, y + 17), im)
        crops = {}
        for j, (label, layer, box) in enumerate(case["crops"]):
            im, fact = crop_fact(textures[layer], box)
            img = im.resize((im.width * 6, im.height * 6), Image.Resampling.NEAREST)
            x = 154 + (j % 3) * 150
            y = top + 20 + (j // 3) * 93
            draw.text((x, y), label, fill="#1b2630")
            draw.rectangle((x, y + 17, x + img.width - 1, y + 16 + img.height), fill="#79838d")
            page.paste(img, (x, y + 17), img)
            crops[label] = {**fact, "atlas_index": layer}
        evidence[prefix] = {
            "existing_group": known[prefix],
            "registry_ids": [f"{prefix}_{slot}" for slot in SLOTS],
            "registry": checked_ranges(SOURCE, f"{JAVA}/common/items/ModItems.java",
                                       [f'ITEMS.register("{name}_{slot}"' for slot in SLOTS], tree),
            "factory": checked_ranges(SOURCE, f"{JAVA}/common/items/armor/{title}.java",
                                     [f"{name}_armor_layer.png", f"{name}_armor.png",
                                      "getHumanoidArmorModel", f"{caps}_ARMOR_INNER", "model.body.visible"], tree),
            "bake_registration": checked_ranges(SOURCE, f"{JAVA}/init/ClientInitEvents.java",
                                                [f"{title}Model::createInnerLayer", f"{title}Model::createOuterLayer"], tree),
            "model": checked_ranges(SOURCE, f"{JAVA}/client/render/model/{title}Model.java",
                                    ['addOrReplaceChild("head"', f'addOrReplaceChild("{case.get("waist_child", "pants")}"',
                                     "LayerDefinition.create(meshdefinition"], tree),
            "wear_atlases": models, "crops": crops,
            "leggings_atlas_vertical_faces": {
                label: {face: crop_fact(textures[1], box)[1]
                        for face, box in vertical_faces(*cuboid).items()}
                for label, cuboid in zip(("body_root", "additional_chest", "lower_waist_child"), case["inner_boxes"])
            },
        }
    frost = {
        "existing_image_candidate": "docs/art/armor-worn-view-envelope-20261129/goety-frost-source-control.json",
        "item_class": checked_ranges(SOURCE, f"{JAVA}/common/items/curios/FrostRobeItem.java",
                                     ["FrostRobeItem extends SingleStackItem"], tree),
        "registration": checked_ranges(SOURCE, f"{JAVA}/common/items/ModItems.java",
                                       ['ITEMS.register("frost_robe"', 'ITEMS.register("frost_robe_cryo"'], tree),
        "curio_slot": checked_ranges(SOURCE, f"{JAVA}/compat/curios/CuriosIntegration.java",
                                      ['.put(ModItems.FROST_ROBE.get(), "body")', '.put(ModItems.FROST_ROBE_CRYO.get(), "body")'], tree),
        "renderer": checked_ranges(SOURCE, f"{JAVA}/client/render/CuriosRenderer.java",
                                    ['render("frost_robe.png")', 'render("frost_robe_cryo.png")'], tree),
        "decision": "Verified separate Curios torso route with different textures; saved frost_layer_1/2 still lack an identified four-slot consumer at this pin.",
    }
    page.save(DEST / "fixed-source-crops.png")
    report = {"revision": fixed["sha"], "source": fixed["url"], "source_tree_sha256": sha((SOURCE / "tree.json").read_bytes()),
              "forge_sources": str(forge), "forge_consumer": consumers,
              "ledger_sha256": sha(LEDGER.read_bytes()), "reviewed": evidence, "frost": frost,
              "formal_new_credit": 0, "game_verified": False, "production_changed": False}
    (DEST / "source-readback.json").write_text(json.dumps(report, indent=2) + "\n")


if __name__ == "__main__":
    main()
