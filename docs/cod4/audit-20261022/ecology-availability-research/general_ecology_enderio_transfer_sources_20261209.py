"""Bind Ender IO experience and spawner payload accounting to the fixed Git tree."""

import argparse
import json

from general_ecology_fixed_material_acquisition_20261204 import compare, fixed_source, legacy_receipt
from general_ecology_gap_audit_20261129 import AUDIT, ROOT, binding, checked


MAIN = 'enderio/src/main/java/com/enderio/enderio/'
DATA = 'enderio/src/datagen/java/com/enderio/enderio/datagen/common/'
TEST = 'enderio/src/test/java/com/enderio/enderio/tests/'


def ender_io(members):
    return fixed_source('Team-EnderIO/EnderIO', 'b59e212c99307411e4d3bb8d97da3da0761381af',
                        members, separate_tree=True)


def partial_fill_examples():
    """Calculate only the positive integer cases in the inspected vacuum expression."""
    unit = 20
    rows = []
    for room in (0, 9, 10, 19, 20, 29, 30, 39, 40):
        orb_value = 2
        requested = orb_value * unit
        actual_vacuum_insertion = min(room, requested)
        rounded_reduction = (actual_vacuum_insertion + unit // 2) // unit
        stored_vial_request = actual_vacuum_insertion // unit * unit
        rows.append({
            'assumed_tank_space_mB': room, 'orb_value_before': orb_value,
            'vacuum_tank_increase_mB': actual_vacuum_insertion,
            'vacuum_orb_value_after_partial_route': None if actual_vacuum_insertion == requested
            else orb_value - rounded_reduction,
            'vacuum_source_plus_destination_delta_mB': actual_vacuum_insertion - rounded_reduction * unit,
            'vial_rounded_request_mB': stored_vial_request,
            'vial_orb_value_if_request_accepted': orb_value - stored_vial_request // unit,
        })
    checked([row['vacuum_source_plus_destination_delta_mB'] for row in rows] ==
            [0, 9, -10, -1, 0, 9, -10, -1, 0], rows)
    return rows


def xp_conversion():
    members = {
        'foundation/util/ExperienceUtil.java': [(5, 8)],
        'foundation/util/AttractionUtil.java': [(12, 46)],
        'foundation/io/fluid/TankAccess.java': [(83, 89)],
        'foundation/io/fluid/MachineFluidHandler.java': [(111, 158)],
        'content/machines/vacuum/VacuumMachineBlockEntity.java': [(36, 50), (61, 121)],
        'content/machines/vacuum/xp/XPVacuumBlockEntity.java': [(28, 35), (48, 74), (90, 121)],
        'content/tools/vials/VoidVialItem.java': [(75, 89), (148, 177)],
    }
    return {
        'stage': 'fixed_enderio_orb_to_fluid_actual_partial_fill_versus_aligned_pickup_hook_candidate',
        'source': ender_io({MAIN + name: spans for name, spans in members.items()}),
        'comparison': compare(('EA-0058', 'EA-0069', 'EA-0098', 'EA-0099', 'EA-0100')),
        'existing_native_experience_orb_migration': legacy_receipt('e7a5e92b210871e470e7'),
        'existing_relic_orb_migration': legacy_receipt('ff3ffd2ecd91e31397b5'),
        'comparison_candidate': binding(AUDIT / 'general-ecology-goety-absorber-resolved-owner-and-credit-candidate-20261204.json'),
        'findings': [
            'The vacuum base keeps a periodically refreshed list, applies motion until the collision '
            'threshold, then calls its entity handler. Motion is not a transfer. Both tick paths '
            'use the base attraction routine; this source does not by itself establish server authority '
            'from a client-side animation or snapshot.',
            'The XP machine requests 20 mB per value unit. The tank returns actual fluid accepted, '
            'which can be smaller than requested because of the stored amount. A full fill calls '
            'discard. A partial fill subtracts the nearest integer to accepted mB divided by 20 '
            'from the existing orb value. It does not write a per-orb currency conservation record. '
            'The code shown neither inspects nor explicitly reconciles any separate grouped-orb count.',
            'A held vial takes precedence in the offhand and otherwise uses the main hand. Its event '
            'handler rounds simulated fit down to a whole XP quantum, skips a zero request, executes '
            'the fill and edits the orb value by the requested amount. It ignores the execution '
            'fill result and does not explicitly cancel the event or discard the orb. Returning its '
            'stored fluid to a player is a separate drain call that uses the actual drained amount.',
            'Unlike eligibility-only motion, item owner locks, trusted loot rolls, or a full-inventory '
            'gate, the distinguishing policy is quantized conversion of one active transfer and '
            'what value remains on that same entity. Both paths are comparisons in one receipt. '
            'The existing vanilla and Relics orb receipts concern denomination persistence or '
            'assigned equipment progress and do not count this encoding as prior coverage.',
        ],
        'source_arithmetic_examples_only': partial_fill_examples(),
        'application_limit': 'Numeric examples evaluate the cited expressions with an assumed positive '
                             'orb and fill space. No upstream game or fluid implementation was run. '
                             'They do not demonstrate behavior for a coalesced orb, concurrent handler '
                             'changes, item stack pickup, or old Dynasty oil.',
        'new_formal_credit': 0, 'new_native_credit': 0, 'game_or_java_started': False,
    }


def spawner_payload():
    members = {
        MAIN + 'init/EIOLootModifiers.java': [(29, 32)],
        MAIN + 'init/EIODataComponents.java': [(48, 51)],
        MAIN + 'config/base/common/BlocksConfig.java': [(10, 15)],
        DATA + 'loot/EIOLootModifiersProvider.java': [(27, 34)],
        DATA + 'recipes/MachineRecipeProvider.java': [(221, 232)],
        MAIN + 'content/broken_spawner/BrokenSpawnerLootModifier.java': [(34, 57)],
        MAIN + 'content/broken_spawner/BrokenSpawnerItem.java': [(14, 23)],
        MAIN + 'api/soul/Soul.java': [(83, 110), (148, 160)],
        MAIN + 'api/soul/SoulBoundUtils.java': [(74, 94)],
        MAIN + 'foundation/soul/ShapedEntityStorageRecipe.java': [(26, 54)],
        MAIN + 'content/machines/powered_spawner/PoweredSpawnerBlockEntity.java': [(114, 128), (147, 161),
                                                                                  (284, 307), (372, 375)],
        MAIN + 'content/machines/powered_spawner/PoweredSpawnerTask.java': [(70, 82)],
        MAIN + 'content/machines/powered_spawner/MobSpawnTask.java': [(39, 68), (70, 148)],
        TEST + 'content/broken_spawner/BrokenSpawnerLootModifierTests.java': [(52, 97)],
    }
    return {
        'stage': 'fixed_enderio_spawner_next_type_loot_to_bound_machine_spawn_candidate',
        'source': ender_io(members),
        'comparison': compare(('EA-0018', 'EA-0036', 'EA-0052', 'EA-0074', 'EA-0096', 'EA-0100')),
        'comparison_candidate': binding(AUDIT / 'general-ecology-tinkers-projectile-attributed-autosmelt-candidate-20261209.json'),
        'findings': [
            'The datagen modifier is conditioned on a spawner block state. The modifier additionally '
            'requires a spawner block entity and an eligible tool and rolls its configured chance. '
            'It reads the next pending spawn record, selects only the entity type, and appends a '
            'broken-spawner stack carrying a Soul component. There is no previous mob UUID, age, size, '
            'or copied entity variant in that drop path.',
            'The fixed shaped recipe includes that broken spawner. Its wrapper requires a bound '
            'ingredient and the pattern match, discovers the first bound component in slot order, '
            'and attempts to bind it to the output. Assembly returns the result without checking the '
            'bind boolean. The allowed Soul test and the output component are separate from price paid '
            'and actual player receipt.',
            'The block can load that component, reject an unavailable or blacklisted entity type, and choose '
            'a NEW or COPY task with a data-driven cost. Energy is consumed before its range, crowd, '
            'efficiency, collision, and finalization gates. COPY assigns a fresh UUID to the loaded '
            'entity it positions. A declared spawner attempt only finishes on successful world add, '
            'which is observed independently of having a type-bearing resource.',
            'The distinct chain is a future scheduled type sampled from the source block into a '
            'crafting payload and finally a paid placement with its own spawn reason. It differs '
            'from copying a living phenotype, archaeological output, modifying kill loot, or '
            'choosing an entry from the native biome pool.',
        ],
        'application_limit': 'The cached unit test asserts a type on a generated stack, with no pickup. '
                             'The test was read only. Evidence covers the fixed modern source. It neither '
                             'transplants the API nor supplies a native NATURAL Dynasty birth.',
        'new_formal_credit': 0, 'new_native_credit': 0, 'game_or_java_started': False,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--verify', action='store_true')
    args = parser.parse_args()
    for slug, content in (('enderio-xp-transfer-quantization', xp_conversion()),
                          ('enderio-pending-spawn-type-craft-chain', spawner_payload())):
        file = AUDIT / f'general-ecology-{slug}-candidate-20261209.json'
        result = json.dumps(content, ensure_ascii=False, indent=2) + '\n'
        if args.verify:
            checked(file.read_text() == result, file)
        else:
            with file.open('x', encoding='utf-8') as stream:
                stream.write(result)
        print(file.relative_to(ROOT))


if __name__ == '__main__':
    main()
