"""Execute the shipped infusion slot decoder and crest draw calls without a client."""

from functools import cache
from io import BytesIO
import json
from struct import unpack
from subprocess import check_output
from zipfile import ZipFile

from deadline_loot_inputs import ROOT, SHARED, SHARED_SHA, body_hash, checked, expect, inputs
from release_program import Evaluator, Method, Object
from run_fixture import AUDIT, MC, pin, release_jar


PREFIX = "com/dynasty/infusion/"
SCREEN = PREFIX + "InfusionScreen"
MENU = PREFIX + "InfusionMenu"
TRAITS = PREFIX + "InfusionTraits"
TRAIT = TRAITS + "$Trait"
REQUEST = PREFIX + "InfusionRequest"
GRAPHICS = MC + "client/gui/GuiGraphics"
ITEM = MC + "world/item/ItemStack"
TAG = MC + "nbt/CompoundTag"
MATERIALS = "data/dynasty/infusion/materials.json"
ATLAS = "assets/dynasty/textures/gui/infusion_crests.png"
LAYOUT = "2c8bcacec225f2227a03b8d1da4d8d0fbe43ec4f"
PRIOR = "resume-20261122/cod5-infusion-crest-atlas-audit.json"
PRIOR_SHA = "caca5551723121b44ac6c80cad74e9bb41e1abebda626aa27b4958a944d29df8"
SLOTS = Method(TRAITS, "slots", f"(L{ITEM};)Ljava/util/List;")
RENDER = Method(SCREEN, "m_7286_", f"(L{GRAPHICS};FII)V")
OPS = "fixture/InfusionRenderScalar"


class RenderVM(Evaluator):
    @cache
    def program(self, method):
        ops = super().program(method)
        if method != RENDER:
            return ops
        scalars = {0x68: "mul / (II)I", 0x6C: "div / (II)I", 0x70: "rem / (II)I", 0x86: "float / (I)F"}
        return {pc: (0xB8, raw, OPS + " / " + scalars[op]) if op in scalars else (op, raw, ref)
                for pc, (op, raw, ref) in ops.items()}


class RenderCapture:
    def __init__(self, classes, materials, effects):
        self.vm = RenderVM(classes, self)
        self.materials = {key: Object(TRAIT, {"effect": effect}) for key, effect in materials.items()}
        self.effects = effects
        self.draws = []

    @staticmethod
    def evaluate(method):
        return method in (SLOTS, RENDER) or (method.owner, method.name) in {(TRAIT, "effect"), (TRAITS, "get")}

    @staticmethod
    def new(owner):
        expect(owner == "java/util/ArrayList", "Unexpected fixture allocation")
        return []

    def static(self, owner, name, descriptor):
        return {(SCREEN, "EFFECTS"): self.effects, (SCREEN, "CRESTS"): ATLAS,
                (TRAITS, "BY_MATERIAL"): self.materials}[owner, name]

    @staticmethod
    def instance_of(value, owner):
        return isinstance(value, str) if owner == "java/lang/String" else isinstance(value, Object) and value.type_name == owner

    def invoke(self, method, receiver, args):
        key = method.owner, method.name
        if key == ("java/util/List", "of"):
            return args
        if key == ("java/util/ArrayList", "<init>"):
            receiver.extend(args[0])
            return None
        if key == ("java/util/ArrayList", "set"):
            i, value = args
            old, receiver[i] = receiver[i], value
            return old
        if key == ("java/util/List", "get"):
            return receiver[args[0]]
        if key == ("java/util/List", "indexOf"):
            return receiver.index(args[0]) if args[0] in receiver else -1
        if key == ("java/util/Map", "get"):
            return receiver.get(args[0])
        if key == (ITEM, "m_41782_"):
            return bool(receiver.fields["nbt"])
        if key == (ITEM, "m_41783_"):
            return receiver.fields["nbt"]
        if key == (TAG, "m_128469_"):
            return receiver.get(args[0], {})
        if key == (TAG, "m_128461_"):
            return receiver.get(args[0], "")
        if key == (MENU, "gear"):
            return receiver.fields["gear"]
        if key == (MENU, "targetSlot"):
            return 0
        if key == (GRAPHICS, "m_280509_"):
            return None
        if key == (GRAPHICS, "m_280163_"):
            resource, x, _, u, v, w, h, atlas_w, atlas_h = args
            expect(resource == ATLAS and (w, h, atlas_w, atlas_h) == (16, 16, 160, 64), "Unknown crest rendering geometry")
            self.draws.append({"slot": (x - 25) // 24, "uv": [int(u), int(v), w, h]})
            return None
        if key == (GRAPHICS, "m_280056_"):
            _, glyph, x, _, _, _ = args
            self.draws.append({"slot": (x - 31) // 24, "glyph": glyph})
            return 0
        if method.owner == OPS:
            if method.name == "float":
                return float(args[0])
            x, y = args
            return {"mul": x * y, "div": x // y, "rem": x % y}[method.name]
        raise ValueError(f"Unhandled crest fixture call {method}")

    def render(self, tags):
        self.draws.clear()
        gear = Object(ITEM, {"nbt": {"DynastyInfusion": tags}})
        menu = Object(MENU, {"gear": gear})
        screen = Object(SCREEN, {"f_97732_": menu, "f_97735_": 0, "f_97736_": 0, "f_96547_": None})
        # Enter at gear slot decoding, after unrelated background, slot
        # rectangles and preview item rendering.
        self.vm.execute(RENDER, {0: screen, 1: Object(GRAPHICS)}, 231)
        expect(len(self.draws) == 3, "Unexpected number of slot draws")
        return list(self.draws)


def earlier_blob(member):
    return check_output(["git", "--no-pager", "show", LAYOUT + ":src/main/resources/" + member], cwd=ROOT)


def material_map(raw):
    return {r["itemId"].split(":")[1]: r["enhancementId"].split(":")[1] for r in json.loads(raw)}


def out_of_atlas(uv, size):
    x, y, w, h = uv
    return min(x, y) < 0 or x + w > size[0] or y + h > size[1]


def main():
    previous = checked(AUDIT / PRIOR, PRIOR_SHA)
    known = json.loads(previous.read_text())
    classes, binding = inputs({SCREEN, TRAITS, TRAIT, REQUEST}, {})
    raw, _ = release_jar()
    with ZipFile(BytesIO(raw)) as release, ZipFile(checked(SHARED, SHARED_SHA)) as install:
        assets = {member: release.read(member) for member in (MATERIALS, ATLAS)}
        expect(all(install.read(member) == data for member, data in assets.items()), "Release and installation crest inputs differ")
    historical = earlier_blob(ATLAS)
    expect(historical == assets[ATLAS], "The original atlas pixels no longer match the shipped bytes")
    atlas = unpack(">II", historical[16:24])
    expect(atlas == (160, 64), "Wrong PNG dimensions")
    old, current = material_map(earlier_blob(MATERIALS)), material_map(assets[MATERIALS])
    old_effects, effects = sorted(set(old.values())), sorted(set(current.values()))
    expect(len(old_effects) == 40 and len(effects) == 41 and set(effects) - set(old_effects) == {"cold_ward"},
           "Unexpected original versus current effect catalog")
    initializer, = (m for m in classes[SCREEN].scope["methods"] if m["name"] == "<clinit>")
    calls = [r.get("constant") for r in initializer["instructions"] if r["op"] == "invokeinterface"]
    expect(any(isinstance(c, str) and " / distinct / " in c for c in calls)
           and any(isinstance(c, str) and " / sorted / " in c for c in calls), "Screen effects are no longer sorted unique")
    entry, = (row for row in classes[SCREEN].method_body(RENDER) if row["offset"] == 232)
    expect(entry["constant"].startswith(SCREEN + " / f_97732_"), "Shipped render slice no longer starts at the menu")

    def id_for(effect):
        return next(material for material, registered_effect in current.items() if registered_effect == effect)

    recorder = RenderCapture(classes, current, effects)
    cases = {}
    for name, effect in (("last_unchanged_old_crest", old_effects[5]), ("first_shifted_old_crest", old_effects[6]),
                         ("cold_ward", "cold_ward"), ("zhuque_feather", "zhuque_feather")):
        stack = {"version": 1, "slot0": id_for(effect), "slot1": "fixture_missing_material"}
        before = dict(stack)
        matched, missing, empty = recorder.render(stack)
        expect(stack == before and missing == {"slot": 1, "glyph": "·"} and empty == {"slot": 2, "glyph": "·"},
               "Saved IDs were rewritten or an unregistered slot tried to read the atlas")
        actual = matched["uv"]
        prior_index = old_effects.index(effect) if effect in old_effects else None
        expected = None if prior_index is None else [prior_index % 10 * 16, prior_index // 10 * 16, 16, 16]
        cases[name] = {"saved_material": stack["slot0"], "effect": effect, "actual_uv": actual, "old_atlas_uv": expected,
                       "outside_texture": out_of_atlas(actual, atlas), "missing_draw": missing, "empty_draw": empty}
    expect(cases["last_unchanged_old_crest"]["actual_uv"] == cases["last_unchanged_old_crest"]["old_atlas_uv"]
           and cases["first_shifted_old_crest"]["actual_uv"] != cases["first_shifted_old_crest"]["old_atlas_uv"]
           and cases["zhuque_feather"]["actual_uv"] == [0, 64, 16, 16]
           and cases["cold_ward"]["actual_uv"] == cases["first_shifted_old_crest"]["old_atlas_uv"],
           "Archived atlas drift no longer reproduces through the released rendering call")
    print(json.dumps({"scope": "T45 old and newly registered effect draws through the shipped screen",
                      "prior": pin(previous), "binding": binding, "historical_layout_commit": LAYOUT,
                      "assets": {member: body_hash(data) for member, data in assets.items()},
                      "atlas_dimensions": atlas, "known_findings": {"out_of_bounds": known["out_of_bounds"]},
                      "render_controls": cases, "native_game_status": "NOT_RUN", "production_writes": 0,
                      "formal_reference_credit": 0, "research_gate_verified_for_fix": False,
                      "limits": ["Evaluates the actual slot reader, material lookup and UI draw slice. Registry table "
                                 "loading and graphics are supplied by the fixture, PNG raster and client never run. "
                                 "ItemStack NBT materials are strings; an eventual fix can be confined to crest lookup."]},
                     indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
