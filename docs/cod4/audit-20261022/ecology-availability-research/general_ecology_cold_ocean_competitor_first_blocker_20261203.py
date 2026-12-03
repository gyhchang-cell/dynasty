"""Follow a competing Imperial Soldier row to the first default wet-habitat blocker."""

import argparse
from collections import Counter
from hashlib import sha256
import json
from zipfile import ZipFile

from general_ecology_forest_ocean_fixed_probe_rejections_20261203 import OUTPUT as GEOMETRY
from general_ecology_gap_audit_20261129 import AUDIT, MAPPED, ROOT, binding, checked, ranges
from general_ecology_private_jar_birth_inputs_20261202 import JAR_RELATIVE, LAUNCH, PRIVATE
from general_ecology_runtime04_release_habitat_branches_20261202 import switch_decoder
from general_ecology_saved_origin_join_20261202 import MAPPING
from general_ecology_snail_surface_foot_offset_20261203 import OUTPUT as SURFACE
from general_fixed_ecology_references_20261129 import ARCHIVE_DIGESTS, FORGE, MC, source_ranges
from general_oil_player_stat_continuity_20261203 import load


OUTPUT = AUDIT / 'general-ecology-cold-ocean-imperial-soldier-first-static-blocker-20261203.json'
POOL = AUDIT / 'general-ecology-cold-ocean-creature-selection-and-old-joins-20261203.json'
CLASS = 'com/dynasty/entity/ImperialSoldier.class'
PLACEMENT_EVENT = b'net/minecraftforge/event/entity/SpawnPlacementRegisterEvent'


def exact_compiled_checks():
    jar = PRIVATE / JAR_RELATIVE
    exact = binding(jar)
    checked(exact['sha256'] == load(LAUNCH)['final_private_files_sha256'][JAR_RELATIVE], jar)
    with ZipFile(jar) as archive:
        raw = archive.read(CLASS)
        decoder = switch_decoder(int.from_bytes(raw[6:8], 'big'))
        data = decoder(raw, {'m_5545_', 'lambda$checkSpawnRules$0', 'natural'})
        methods = {row['name']: row for row in data['selected_methods']}
        checked(data['parent'] == 'net/minecraft/world/entity/PathfinderMob'
                and b'm_6914_' not in raw and b'm_5610_' not in raw, CLASS)
        steps = {row['pc']: row for row in methods['m_5545_']['instructions']}
        checked(steps[3]['resolved']['owner'] == data['parent'] and
                steps[21]['resolved']['name'] == 'CHUNK_GENERATION'
                and steps[50]['resolved']['name'] == 'm_217057_' and steps[53]['target'] == 58
                and steps[56]['opcode'] == 'iconst_0' and steps[57]['opcode'] == 'ireturn'
                and steps[65]['resolved'] == '4048000000000000'
                and steps[87]['opcode'] == 'iconst_4', CLASS)
        registration_event_references = []
        for name in archive.namelist():
            if not name.startswith('com/dynasty/') or not name.endswith('.class'):
                continue
            body = archive.read(name)
            if PLACEMENT_EVENT in body:
                checked(b'IMPERIAL_SOLDIER' not in body and b'imperial_soldier' not in body, name)
                registration_event_references.append({'class': name, 'sha256': sha256(body).hexdigest()})
        checked(len(registration_event_references) == 5, registration_event_references)
    mapping = MAPPING.read_bytes()
    lines = mapping.splitlines()
    checked(b'checkMobSpawnRules' in lines[121772] and b'checkSpawnRules' in lines[121800], MAPPING)
    return {
        'jar': exact, 'launch_pin': binding(LAUNCH), 'class_member': CLASS, 'class_sha256': sha256(raw).hexdigest(),
        'class_method_ranges': {
            key: {k: m[k] for k in ('descriptor', 'Code_attribute_sha256', 'instructions')}
            for key, m in methods.items()
        },
        'exact_dynasty_class_references_to_placement_register_event': registration_event_references,
        'srg_name_mapping': {'file': binding(MAPPING), 'spans': ranges(mapping, [(121773, 121773), (121801, 121801)])},
    }


def compare_cold_points():
    old = load(GEOMETRY)
    surface = load(SURFACE)
    by_pos = {tuple(row['position_at_waterline']): row for row in surface['column_profiles']}
    result = []
    for sample in old['distinct_samples']:
        snail = sample['by_species'].get('snail_maiden')
        if snail is None or not snail['recorded_direct_callback_pass']:
            continue
        support = sample['block_states']['support']['Name']
        checked(support in {'minecraft:water', 'minecraft:deepslate'}, sample)
        checked(sample['block_states']['feet']['Name'] == 'minecraft:water', sample)
        pos = sample['position']
        expected = 'instance_support_block' if support == 'minecraft:water' else 'instance_density_or_liquid'
        result.append({'sample_pos': pos, 'counterpart_direct_snail_probe_indices': sample['direct_sample_index_by_run_zero_based'],
                       'literal_support': support, 'soldier_static_default_rejection': expected})
        if pos[1] == 61:
            x, _, z = pos
            new = by_pos[x, 63, z]
            lower = new['profiles_high_to_low']['61']
            checked(lower['feet']['Name'] == 'minecraft:water', new)
    counts = Counter(row['soldier_static_default_rejection'] for row in result)
    checked(counts == {'instance_support_block': 18, 'instance_density_or_liquid': 2}, counts)
    return result, counts, len(by_pos)


def build():
    rows = load(POOL)['reconstructed_data_rows_before_runtime_event']['creature']
    checked([(row['type'], row['weight']) for row in rows] ==
            [('dynasty:snail_maiden', 1), ('dynasty:imperial_soldier', 3)], POOL)
    result, counts, analogs = compare_cold_points()
    fixed = binding(MAPPED)
    checked(fixed['sha256'] == ARCHIVE_DIGESTS[MAPPED], MAPPED)
    with ZipFile(MAPPED) as archive:
        source = source_ranges(archive, {
            MC + 'world/level/NaturalSpawner.java': [(208, 225), (244, 249)],
            MC + 'world/entity/SpawnPlacements.java': [(53, 67), (184, 190)],
            MC + 'world/entity/PathfinderMob.java': [(10, 27)],
            MC + 'world/entity/Mob.java': [(831, 842)],
            MC + 'world/level/block/Blocks.java': [(77, 77), (1107, 1107)],
            MC + 'world/level/block/state/BlockBehaviour.java': [(329, 331), (1001, 1003), (1076, 1079)],
            FORGE + 'event/ForgeEventFactory.java': [(203, 207), (209, 227)],
        })
    return {
        'stage': 'imperial_soldier_default_order_at_literal_cold_ocean_wet_feet_and_support',
        'date_asia_shanghai': '2026-12-03',
        'cold_ocean_table_proof': binding(POOL), 'direct_snail_probe_geometry': binding(GEOMETRY),
        'snail_surface_profile': binding(SURFACE),
        'declared_rows_before_runtime_pool_events': rows,
        'fixed_jar': exact_compiled_checks(), 'fixed_mapped_source': {'archive': fixed, 'spans': source},
        'direct_snail_positive_points_compared': result, 'dominant_competing_row_model_outcomes': counts,
        'additional_static_y62_water_under_feet_points': analogs,
        'interpretation': [
            'The sealed Imperial Soldier calls inherited PathfinderMob scoring, then the static Mob '
            'support check for NATURAL, then the live count of nearby naturally spawned soldiers. '
            'With the default Forge PositionCheck result, the inherited liquid obstruction is evaluated '
            'only if those instance rules pass.',
            '18 original direct Snail Maiden positives have water under the position. The competing '
            'soldier would stop at the support check under that default route. The two other original '
            'wet positives have solid deepslate support, so the first unresolved test is actual density '
            'and the body-liquid gate would then fail if density passed. The 18 intervening Y62 '
            'candidate positions also have water underneath.',
            'This is conditional on getting a true earlier type-stage result and the default '
            'instance PositionCheck result. The Dynasty-owned classes referencing placement '
            'registration do not directly reference the soldier ID in the sealed jar. A live '
            'external listener or arbitrary type registration is outside that string/class boundary.',
            'A weighted soldier row may take up selection budget without yielding a wet-habitat '
            'birth. No preserved event proves that either row was actually picked at these points. '
            'The exact default failure path corrects an overly broad assumption that liquid '
            'obstruction must be the first failure for every wet candidate.',
        ],
        'native_counts': {'births': '24/30', 'original_uuid_pickups': '9/10'},
        'formal_or_native_credit_added': 0, 'game_or_java_started': False,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--verify', action='store_true')
    args = parser.parse_args()
    rendered = json.dumps(build(), indent=2, ensure_ascii=False) + '\n'
    if args.verify:
        checked(OUTPUT.read_text() == rendered, OUTPUT)
    else:
        with OUTPUT.open('x', encoding='utf-8') as stream:
            stream.write(rendered)
    print(OUTPUT.relative_to(ROOT))


if __name__ == '__main__':
    main()
