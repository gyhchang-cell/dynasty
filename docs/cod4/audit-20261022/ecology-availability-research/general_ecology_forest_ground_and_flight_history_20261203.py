"""Check the historical forest pools and actual live comparator for the herb picker and Jingwei."""

import argparse
from bisect import bisect_right
from collections import Counter
import json
from math import dist, floor
from zipfile import ZipFile

from general_ecology_gap_audit_20261129 import AUDIT, MAPPED, binding, checked
from general_ecology_local_density_saved_readback_20261203 import OUTPUT as DENSITY
from general_ecology_post_house_live_history_20261203 import OLD_TABLE, vector
from general_ecology_runtime04_registry_and_tags_20261202 import OUTPUT as REGISTRY
from general_ecology_runtime04_release_habitat_branches_20261202 import OUTPUT as HABITAT
from general_ecology_runtime04_six_candidate_trace_20261202 import OLD, OUTPUT as CROSSWALK, raw_rows
from general_ecology_runtime04_structure_spawn_table_20261203 import OUTPUT as STRUCTURES
from general_fixed_ecology_references_20261129 import ARCHIVE_DIGESTS, MC, source_ranges
from general_oil_player_stat_continuity_20261203 import load


OUTPUT = AUDIT / 'general-ecology-forest-ground-and-flight-history-20261203.json'
SPECIES = ('herb_picker', 'jingwei_bird')
FOREST = 'minecraft:forest'
FALCON = 'dynasty:gray_falcon'


def fixed_sources_and_raw_lists():
    loaded = load(REGISTRY)
    resources = loaded['tag_and_modifier_resources']
    native = load(OLD_TABLE)['observations']
    proof = {}
    for name in SPECIES:
        key = f'data/dynasty/tags/worldgen/biome/secondary/{name}.json'
        modifier = f'data/dynasty/forge/biome_modifier/secondary_{name}.json'
        tag, inject = resources[key], resources[modifier]
        checked('#minecraft:is_forest' in tag['value']['values'] and inject['value']['spawners'] ==
                {'type': f'dynasty:{name}', 'weight': 1, 'minCount': 1, 'maxCount': 1}, name)
        matches, = [
            (i, r) for i, r in enumerate(native) if r['kind'] == 'registered_species' and r['id'] == name
        ]
        index, entry = matches
        rows, = [b['native_spawn_entries'] for b in entry['biomes'] if b['biome'] == FOREST]
        checked(entry['category'] == 'creature' and rows == [{'weight': 1, 'min': 1, 'max': 1}], entry)
        proof[name] = {'tag': tag, 'literal_add_spawns': inject, 'older_actual_registry_row_index': index,
                       'older_forest_rows': rows, 'older_registered_category': entry['category']}
    return {
        'sealed_digital_inputs': binding(REGISTRY), 'actual_older_registry_list_file': binding(OLD_TABLE),
        'tags_and_biome_rows_for_targets': proof, 'vanilla_forest_creature_seed_data':
            loaded['base_creature_rows'][FOREST],
    }


def historic_records(points):
    chunks = {(x // 16, z // 16) for states in points.values() for x, _, z in states}
    starts, matches, direct, exact = [], [], Counter(), Counter()
    for row, anchor in raw_rows(OLD, {'confirmed_natural_spawn', 'observation_teleport_fixture',
                                      'positive_native_position'}):
        if row['kind'] == 'observation_teleport_fixture':
            starts.append({'record': row, 'raw': anchor})
        elif row['kind'] == 'positive_native_position':
            name = row['species']
            if name in SPECIES and row['zone'] == 'forest':
                direct[name, row['night']] += 1
        else:
            x, y, z = vector(row['pos'])
            if (floor(x) // 16, floor(z) // 16) not in chunks:
                continue
            name = row['species']
            exact[name] += 1
            matches.append({'species': name, 'coordinates': [x, y, z], 'biome': row['biome'],
                            'native_spawner_frame': any('NaturalSpawner.spawnCategoryForPosition' in f
                                                        for f in row.get('native_spawn_stack', ())),
                            'loaded_from_disk': row['loaded_from_disk'], 'game_tick': row['game_tick'],
                            'uuid': row['uuid'], 'raw': anchor, 'chunk': [floor(x) // 16, floor(z) // 16]})
    timelines = [row['raw']['line'] for row in starts]
    forest, controls = Counter(), []
    for row in matches:
        at = bisect_right(timelines, row['raw']['line']) - 1
        if at < 0 or not starts[at]['record']['reason'].endswith('_forest'):
            continue
        forest[row['species']] += 1
        if row['species'] == FALCON:
            checked(row['biome'] == FOREST and row['native_spawner_frame'] and not row['loaded_from_disk'], row)
            controls.append({
                **row, 'last_server_teleport': starts[at],
                'distance_to_nearest_jingwei_old_callback_blocks': min(
                    dist(row['coordinates'], (x + .5, y, z + .5))
                    for x, y, z in points['jingwei_bird']),
            })
    checked(sum(exact.values()) == 155 and sum(forest.values()) == 15 and len(controls) == 2
            and len([s for s in starts if s['record']['reason'].endswith('_forest')]) == 42
            and direct == {(name, night): 12 for name in SPECIES for night in (False, True)}
            and all(f'dynasty:{n}' not in exact for n in SPECIES), (exact, forest, direct))
    return {
        'old_actual_log': binding(OLD), 'two_exact_candidate_chunks': sorted(chunks),
        'join_rows_all_ticks_in_the_two_candidate_chunks': exact,
        'joins_when_last_logged_teleport_was_to_forest': forest,
        'direct_callbacks_by_species_and_clock': [
            {'type': name, 'night': night, 'positive_rows': count}
            for (name, night), count in sorted(direct.items())
        ],
        'exact_class_and_spawn_stack_falcon_controls': controls,
        'sample_limit': 'The matching teleport is the last logged position action. It is not a continuous position trace.',
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--verify', action='store_true')
    args = parser.parse_args()
    cross = load(CROSSWALK)['per_species']
    data = {name: cross[name]['three_distinct_old_direct_candidate_positions'] for name in SPECIES}
    points = {name: [p['position'] for p in items] for name, items in data.items()}
    shared, = {tuple(p) for p in points[SPECIES[0]]} & {tuple(p) for p in points[SPECIES[1]]}
    states = {name: [{'position': row['position'], 'old_direct_callback': row['old_direct_callback']['raw'],
                       'stored_blocks': row['fixed_old_and_later_block_states']}
                      for row in items] for name, items in data.items()}
    checked(shared == (-88, 103, -104) and [cross[n]['placement_type'] for n in SPECIES] ==
            ['ON_GROUND', 'NO_RESTRICTIONS'], shared)
    source = binding(MAPPED)
    checked(source['sha256'] == ARCHIVE_DIGESTS[MAPPED], MAPPED)
    with ZipFile(MAPPED) as archive:
        native = source_ranges(archive, {
            MC + 'world/level/NaturalSpawner.java': [(208, 223), (284, 326)],
            MC + 'world/level/block/state/BlockBehaviour.java': [(540, 545), (1001, 1004)],
            MC + 'world/entity/Mob.java': [(838, 842)],
        })
    proof = {
        'stage': 'FIXED_FOREST_PLACEMENT_AND_OLDER_EXACT_CHUNK_NATIVE_CONTROLS',
        'date_asia_shanghai': '2026-12-03', 'candidate_crosswalk': binding(CROSSWALK),
        'sealed_habitat_binary': binding(HABITAT), 'same_site_structure_pool_and_density':
            [binding(STRUCTURES), binding(DENSITY)],
        'source_tags_to_observed_biome_pool': fixed_sources_and_raw_lists(),
        'six_old_positions': states, 'same_call_site_ground_and_flight_point': shared,
        'historical_exact_chunk_observation': historic_records(points),
        'native_source': {'archive': source, 'ranges': native},
        'findings': [
            'The older forest biome lists include both target types at weight one, min/max one. '
            'The sealed modifiers still declare those entries in CREATURE. Neither target requests a '
            'specific structure in its compiled eligibility branch.',
            'The old direct calls include 12 daytime and 12 nighttime successes for each target. '
            'Their shared position is above stone. Two extra Jingwei successes have air directly below. '
            'The packed ground path for herb picker uses native ON_GROUND and the standable-face '
            'helper. Jingwei uses NO_RESTRICTIONS and retains the dry collision and local-density gates.',
            'Two fresh gray falcons have exact native spawner frames in the same candidate chunks after '
            'named forest teleports. They are a flying native control in a MONSTER category. No target '
            'birth, persistent category admission or species selection is observed for the pair.',
        ],
        'births': '24/30', 'same_uuid_pickup': '9/10', 'new_formal_or_native_credit': 0,
        'game_or_java_started': False,
    }
    rendered = json.dumps(proof, ensure_ascii=False, indent=2) + '\n'
    if args.verify:
        checked(OUTPUT.read_text() == rendered, OUTPUT)
    else:
        with OUTPUT.open('x') as stream:
            stream.write(rendered)
    print('verified two forest stage chains, 24 direct positives each and two nearby native falcon controls')


if __name__ == '__main__':
    main()
