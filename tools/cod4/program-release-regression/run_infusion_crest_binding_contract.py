"""Check that the forty original crest cells can be kept when effects grow."""

from collections import defaultdict
from io import BytesIO
import json
from zipfile import ZipFile

from deadline_loot_inputs import body_hash, checked, expect, inputs
from run_fixture import AUDIT, pin, release_jar
from run_infusion_crest_render_boundary import (
    ATLAS, LAYOUT, MATERIALS, REQUEST, SCREEN, TRAIT, TRAITS,
    RenderCapture, earlier_blob, material_map, out_of_atlas,
)


PRIOR = "resume-20261203/cod5-infusion-crest-render-boundary.json"
SHA = "56ea859fda3d5a9e4d8b04e65ee2549eaaf5be0d7268e74ec38cc93a1bce12c7"


def stable_cells(history):
    return {effect: [i % 10 * 16, i // 10 * 16, 16, 16]
            for i, effect in enumerate(sorted(set(history.values())))}


def execute_all(classes, old, current):
    historical = stable_cells(old)
    current_effects = sorted(set(current.values()))
    renderer = RenderCapture(classes, current, current_effects)
    observations = defaultdict(list)
    for material, effect in current.items():
        original = {"version": 1, "slot0": material}
        saved = original.copy()
        first, second, third = renderer.render(saved)
        expect(saved == original and second["glyph"] == third["glyph"] == "·",
               "Unexpected side effect or text fallback in a single-infusion stack")
        observations[effect].append({"material": material, "shipped_uv": first["uv"]})
    expect(len(historical) == 40 and len({tuple(uv) for uv in historical.values()}) == 40,
           "Original atlas map is incomplete or aliases historical art")
    differences = set()
    for effect, group in observations.items():
        cells = {tuple(row["shipped_uv"]) for row in group}
        expect(len(cells) == 1, f"The current screen split aliases of {effect}")
        if effect in historical and list(next(iter(cells))) != historical[effect]:
            differences.add(effect)
    expect(len(differences) == 34
           and [name for name in sorted(differences) if out_of_atlas(observations[name][0]["shipped_uv"], (160, 64))]
           == ["zhuque_feather"], "The forty-cell regression does not match the shipped renderer")

    added_materials = {key: effect for key, effect in current.items() if key not in old}
    expect(len(added_materials) == 7 and added_materials["fox_pelt"] == "cold_ward"
           and len([effect for effect in added_materials.values() if effect in historical]) == 6,
           "Additional material or effect inventory changed")
    joins = [{"saved_material": k, "effect": effect, "fixed_cell": historical.get(effect),
              "fixture_display": "existing_atlas" if effect in historical else "no_atlas_cell"}
             for k, effect in added_materials.items()]
    # Test-only acceptance oracle. An extra key needs an explicit visual binding
    # before it can read the atlas. It can never shift any historical key.
    extra = {"cold_ward", "fixture_future_effect_before_all", "zzz_future_effect"}
    controls = {name: historical.get(name) for name in sorted(extra)}
    expect(all(value is None for value in controls.values()) and all(not out_of_atlas(uv, (160, 64))
                                                                    for uv in historical.values()),
           "Additional effects overlapped with the fixed original layout")
    return {"original_layout_commit": LAYOUT, "original_cells": historical, "released_effect_draws": dict(observations),
            "shifted_original_effects": sorted(differences), "new_material_joins": joins,
            "unassigned_effect_controls": controls, "saved_materials_exercised": len(current)}


def main():
    prior = pin(checked(AUDIT / PRIOR, SHA))
    classes, binding = inputs({SCREEN, TRAITS, TRAIT, REQUEST}, {})
    raw, _ = release_jar()
    with ZipFile(BytesIO(raw)) as jar:
        current_data, shipped_atlas = jar.read(MATERIALS), jar.read(ATLAS)
    original_layout = earlier_blob(ATLAS)
    expect(original_layout == shipped_atlas, "No immutable forty-cell art match")
    result = execute_all(classes, material_map(earlier_blob(MATERIALS)), material_map(current_data))
    print(json.dumps({"scope": "T45 fixed historical crest keys and new material aliases",
                      "binding": binding, "prior": prior, "atlas_sha256": body_hash(shipped_atlas), **result,
                      "native_game_status": "NOT_RUN", "production_writes": 0, "formal_reference_credit": 0,
                      "limits": ["The actual decoded slots and draw coordinates are offline evidence. The fixed map "
                                 "and missing-key fallback are a test-only oracle; no production renderer or texture was edited."]},
                     ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
