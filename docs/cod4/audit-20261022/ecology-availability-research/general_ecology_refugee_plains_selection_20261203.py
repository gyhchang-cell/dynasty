"""Reconstruct the loaded carrier's literal plains entries and read the old Refugee gate witnesses."""

import argparse
from collections import Counter
import json
from math import floor
import re
from zipfile import ZipFile

from general_ecology_gap_audit_20261129 import AUDIT, ROOT, binding, checked
from general_ecology_cold_ocean_creature_selection_20261203 import OUTPUT as COLD_CHAIN
from general_ecology_post_house_live_history_20261203 import OLD_TABLE, vector
from general_ecology_private_jar_birth_inputs_20261202 import LAUNCH, OUTPUT as RELEASE
from general_ecology_runtime04_registry_and_tags_20261202 import OUTPUT as REGISTRY, declarations, tag_sources
from general_ecology_runtime04_join_veto_boundaries_20261202 import inspect
from general_ecology_runtime04_release_habitat_branches_20261202 import OUTPUT as HABITAT, switch_decoder
from general_ecology_runtime04_six_candidate_trace_20261202 import OLD, OUTPUT as CROSS, raw_rows
from general_oil_player_stat_continuity_20261203 import load


OUTPUT = AUDIT / 'general-ecology-refugee-plains-selection-and-battlefield-history-20261203.json'
BIOMES = ('minecraft:plains', 'minecraft:sunflower_plains', 'minecraft:forest')
TYPE = 'dynasty:famished_refugee'


def other_category_bindings(archive):
    decoder = switch_decoder()
    blueprint = 'com/dynasty/blueprint/BlueprintEntities'
    blue_clinit, = decoder(archive.read(blueprint + '.class'), {'<clinit>'})['selected_methods']
    blue_rows = blue_clinit['instructions']
    types = {'xueju_mangguyu', 'baimu_mowu', 'youdeng_guimianfu', 'kumu_shujing',
             'shanjing_shanxiao', 'tiesuo_chihou'}
    blue_points = {}
    for i, row in enumerate(blue_rows):
        name = row.get('resolved')
        if not isinstance(name, str) or name not in types:
            continue
        call = blue_rows[i + 4]
        target = call.get('resolved', {})
        if isinstance(target, dict) and target.get('owner') == blueprint and target['name'] == 'mob':
            blue_points[name] = {'type_constant_pc': row['pc'], 'factory_call_pc': call['pc']}
    checked(set(blue_points) == types, blue_points)
    factory = inspect(archive, blueprint, 'lambda$mob$10', (9,), {6: 'MONSTER'})
    dynasty = 'com/dynasty/entity/DynastyEntities'
    specs = {'archer': (5, 25, 'MONSTER'), 'assassin': (4, 25, 'MONSTER'),
             'royal_guard': (6, 23, 'MONSTER'), 'rebel_general': (13, 25, 'MONSTER'),
             'imperial_soldier': (1, 25, 'CREATURE')}
    army = {}
    for name, (number, id_pc, category) in specs.items():
        method = inspect(archive, dynasty, f'lambda$static${number}', (8,), {5: category, id_pc: name})
        army[name] = {'category': category.lower(), 'factory': method}
    cats = {f'dynasty:{name}': 'monster' for name in types}
    cats.update({f'dynasty:{name}': row['category'] for name, row in army.items()})
    return cats, {'blueprint_type_calls': blue_points, 'blueprint_factory': factory,
                  'blueprint_initializer_code_sha256': blue_clinit['Code_attribute_sha256'],
                  'dynasty_entity_factories': army}


def exact_declared_tables():
    data, outer, nested = declarations(load(LAUNCH))
    previous = load(REGISTRY)
    checked(outer == previous['exact_outer_private_jars'] and len(nested) == 54, REGISTRY)
    potential = {biome: [] for biome in BIOMES}
    all_spawns = []
    for path, source_rows in sorted(data.items()):
        if '/forge/biome_modifier/' not in path:
            continue
        for found in source_rows:
            obj = found['value']
            if obj['type'] != 'forge:add_spawns':
                continue
            selector = obj['biomes']
            source = {}
            direct = [selector] if not isinstance(selector, list) else selector
            expanded = set()
            for value in direct:
                expanded.update(tag_sources(data, value, source) if value.startswith('#') else [value])
            entries = obj['spawners']
            spawn_rows = entries if isinstance(entries, list) else [entries]
            for biome in expanded & set(BIOMES):
                all_spawns.extend(r['type'] for r in spawn_rows)
                potential[biome].extend({'declaration': path, 'tag_readbacks': sorted(source), **r}
                                        for r in spawn_rows)
    sealed = load(RELEASE)['exact_private_jar']
    jar = ROOT / sealed['path']
    checked(binding(jar) == sealed, jar)
    names = {r.partition(':')[2] for r in all_spawns if r.startswith('dynasty:')}
    cls = 'com/dynasty/expansion/SecondaryMobs'
    with ZipFile(jar) as z:
        static = switch_decoder()(z.read(cls + '.class'), {'<clinit>'})['selected_methods'][0]
        exact_categories, category_sources = other_category_bindings(z)
    ins = static['instructions']
    cats = {}
    for i, row in enumerate(ins):
        name = row.get('resolved')
        if not isinstance(name, str) or name not in names:
            continue
        next_method = ins[i + 11].get('resolved')
        if not isinstance(next_method, dict) or next_method.get('owner') != cls + '$Spec':
            continue
        flag = ins[i + 8]['opcode']
        checked(flag in {'iconst_0', 'iconst_1'}, name)
        cats[f'dynasty:{name}'] = 'creature' if flag == 'iconst_1' else 'monster'
    cats.update(exact_categories)
    checked(set(cats) == set(all_spawns), names - {k.partition(':')[2] for k in cats})
    result = {}
    for biome, table in potential.items():
        biome_data, = data[f'data/minecraft/worldgen/biome/{biome.partition(":")[2]}.json']
        vanilla = biome_data['value']['spawners']['creature']
        included = [r for r in table if cats[r['type']] == 'creature']
        result[biome] = {
            'vanilla_creature_rows': vanilla, 'vanilla_member_sha256': biome_data['sha256'],
            'literal_dynasty_creature_rows': included, 'literal_total_weight': sum(
                row['weight'] for row in [*vanilla, *included]),
            'excluded_literal_monster_rows': [r for r in table if cats[r['type']] == 'monster'],
        }
    checked({r['type'] for r in result['minecraft:plains']['literal_dynasty_creature_rows']} ==
            {TYPE, 'dynasty:night_watchman', 'dynasty:swindler', 'dynasty:imperial_soldier'}
            and result['minecraft:plains']['literal_total_weight'] == 52,
            result['minecraft:plains'])
    return {
        'biome_data_and_literal_rows': result, 'sealed_archive': sealed,
        'compile_category_sources': {'secondary_spec_initializer_code_sha256': static['Code_attribute_sha256'],
                                     'other_type_and_modifier_bindings_reused': binding(COLD_CHAIN),
                                     **category_sources},
    }


def historical_evidence():
    x = load(CROSS)['per_species']['famished_refugee']
    known_points = x['three_distinct_old_direct_candidate_positions']
    expected = {tuple(p['position']) for p in known_points}
    positions, starts, observed_chunk = Counter(), {}, Counter()
    direct = {}
    for row, anchor in raw_rows(OLD, {'natural_structure_start', 'positive_native_position',
                                     'confirmed_natural_spawn'}):
        if (row['kind'] == 'natural_structure_start' and row['zone'] == 'battlefield'
                and row['id'] == 'dynasty:ruined_battlefield' and row['chunk'] == '[-167, -84]'):
            box = tuple(map(int, re.findall(r'=(-?\d+)', row['bbox'])))
            checked(box == (-2692, 50, -1364, -2636, 85, -1308), row)
            starts[row['game_tick']] = {'raw_start': anchor, 'real_unexpanded_box': box}
        elif row['kind'] == 'positive_native_position' and row['species'] == 'famished_refugee':
            coords = tuple(map(int, row['pos'].split(', ')))
            checked(coords in expected and row['biome'] == 'minecraft:plains', row)
            positions[row['night']] += 1
            direct.setdefault(coords, {'position': coords, 'raw_callback': anchor,
                                       'same_tick_start': starts[row['game_tick']]})
        elif row['kind'] == 'confirmed_natural_spawn':
            x_coord, _, z_coord = vector(row['pos'])
            if (floor(x_coord) // 16, floor(z_coord) // 16) == (-169, -85):
                observed_chunk[row['species']] += 1
    checked(positions == {False: 12, True: 12} and direct.keys() == expected and TYPE not in observed_chunk, positions)
    same_regions = []
    for row in known_points:
        check = row['saved_structure_tags']
        for tag in ('blueprint/ghost_sites', 'secondary/ruins'):
            start, = [r for r in check[tag]['matching_saved_starts'] if r['point_inside']]
            checked(start['id'] == 'dynasty:ruined_battlefield' and start['origin_chunk'] == [-167, -84], start)
        same_regions.append({'position': row['position'], 'one_ruined_battlefield_origin_for_both_tags': [-167, -84]})
    native = load(OLD_TABLE)['observations']
    i, reg = next((i, row) for i, row in enumerate(native)
                  if row['kind'] == 'registered_species' and row['id'] == 'famished_refugee')
    plains = [r['native_spawn_entries'] for r in reg['biomes'] if r['biome'] == 'minecraft:plains']
    checked(plains == [[{'weight': 1, 'min': 1, 'max': 1}]] and reg['category'] == 'creature', reg)
    return {'old_direct_table': binding(OLD_TABLE), 'plains_list_row_index': i, 'old_effective_plains_rows': plains[0],
            'old_actual_archive': binding(OLD), 'direct_position_comparison': list(direct.values()),
            'old_direct_positive_day_night_counts': {'day': positions[False], 'night': positions[True]},
            'shared_optional_structure_paths': same_regions, 'exact_chunk_join_types_not_counts_of_attempts':
                observed_chunk,
            'previous_private_cap_observation_exact_scopes': [
                {'tick': record['tick'], 'scope': record['scope']} for record in x['exact_chunk_category_results']
            ]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--verify', action='store_true')
    args = parser.parse_args()
    product = {
        'stage': 'REFUGEE_PLAINS_WEIGHTED_DECLARATIONS_AND_ACTUAL_BATTLEFIELD_BOUNDS',
        'date_asia_shanghai': '2026-12-03', 'prior_private_compiled_habitat': binding(HABITAT),
        'prior_six_species_archive_crosswalk': binding(CROSS),
        'complete_literal_data_creature_inputs': exact_declared_tables(),
        'historical_positive_proofs_and_observation': historical_evidence(),
        'findings': [
            'Refugee has a directly read earlier CREATURE entry in the plains biome. The pinned '
            'plains declares four Dynasty CREATURE rows with vanilla total 46 plus Dynasty total 6. '
            'Weight one is conditional on that unmodified list if a draw runs. The nighttime and '
            'structure predicates are evaluated after the draw and do not prefilter these literal rows.',
            'The older raw generated battlefield box and actual callbacks share a tick at three points. '
            'All three points sit four blocks beyond the reported west edge, within the production '
            '16-block expansion. Both refuge structure tags reach the same ruin start here. The 24 '
            'direct successes cover day and night and do not imply independent starts.',
            'The actual private match is still the three closed CREATURE category observations. '
            'Neither an unknown old roll nor the previously verified other-type birth in the same chunk '
            'establishes a draw or failed habitat check for the refugee. No new native credit is awarded.',
        ],
        'births': '24/30', 'same_uuid_pickup': '9/10', 'new_formal_or_native_credit': 0,
        'game_or_java_started': False,
    }
    rendered = json.dumps(product, ensure_ascii=False, indent=2) + '\n'
    if args.verify:
        checked(OUTPUT.read_text() == rendered, OUTPUT)
    else:
        with OUTPUT.open('x') as stream:
            stream.write(rendered)
    print('verified the exact plains declarative pool and raw historical battlefield bounds')


if __name__ == '__main__':
    main()
