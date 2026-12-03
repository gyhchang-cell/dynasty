"""Join exact post-house placement rows to their old native observation windows."""

import argparse
from bisect import bisect_right
from collections import Counter
import json
from math import dist, floor
import re
from zipfile import ZipFile

from general_ecology_gap_audit_20261129 import AUDIT, MAPPED, ROOT, binding, checked, ranges
from general_ecology_road_clock_and_soul_trap_20261202 import road_records
from general_ecology_runtime04_registry_and_tags_20261202 import OUTPUT as REGISTRY
from general_ecology_runtime04_release_habitat_branches_20261202 import OUTPUT as HABITAT
from general_ecology_runtime04_six_candidate_trace_20261202 import OLD, OUTPUT as CROSSWALK, raw_rows
from general_ecology_runtime04_structure_spawn_table_20261203 import OUTPUT as STRUCTURE_POOL
from general_ecology_saved_origin_join_20261202 import ACCEPTANCE
from general_fixed_ecology_references_20261129 import ARCHIVE_DIGESTS, MC, source_ranges
from general_oil_player_stat_continuity_20261203 import load


OUTPUT = AUDIT / 'general-ecology-post-house-live-history-and-two-birth-gaps-20261203.json'
OLD_TABLE = ACCEPTANCE / 'normal-run2-observations.json'
RUN_RECEIPT = ACCEPTANCE / 'normal-run2-receipt.json'
RUN_LOG = ACCEPTANCE / 'normal-run2.log'
FROZEN = ACCEPTANCE / 'frozen-source-sha256.json'
TARGETS = ('night_watchman', 'swindler')
SUPPORTED = ('minecraft:plains', 'minecraft:sunflower_plains')
ENTITY_FILE = 'src/main/java/com/dynasty/entity/DynastyEntities.java'
HOOKS = 'src/main/java/com/dynasty/expansion/SecondarySpawnHooks.java'
STRUCTURE_FILE = 'src/main/java/com/dynasty/blueprint/LoadedStructureRegions.java'
ROAD = 'dynasty:post_house'
ANCHOR_CHUNK = (45, -42)


def vector(encoded):
    return tuple(map(float, encoded.strip('()').split(', ')))


def older_native_table(frozen):
    report = load(RUN_RECEIPT)
    archive = load(OLD_TABLE)
    checked(report['native_finished'] and report['frozen_source_verified']
            and report['inputs_sha256'][str(FROZEN.relative_to(ROOT))] == frozen['sha256']
            and report['log_sha256'] == binding(RUN_LOG)['sha256'] and report['seed'] == archive['seed'] == 20261023,
            RUN_RECEIPT)
    entries, roads, starts, probes = {}, {}, [], []
    for i, row in enumerate(archive['observations']):
        if row['kind'] == 'registered_species' and row['id'] in TARGETS:
            values = {biome['biome']: biome['native_spawn_entries']
                      for biome in row['biomes'] if biome['biome'] in SUPPORTED}
            checked(row['category'] == 'creature' and set(values) == set(SUPPORTED)
                    and all(value == [{'weight': 1, 'min': 1, 'max': 1}] for value in values.values()), row)
            entries[row['id']] = {'observation_index_zero_based': i, 'entries': values}
        elif row.get('tag') == 'ecology/roads':
            roads[row['kind']] = {'observation_index_zero_based': i, 'record': row}
        elif row.get('structure') == ROAD and row['kind'] == 'naturally_generated_start':
            starts.append({'observation_index_zero_based': i, 'record': row})
        elif row['kind'] == 'normal_world_position' and row['purpose'] == 'ecology/roads':
            checked(row['biome'] in SUPPORTED and set(TARGETS) <= set(row['biome_tag_members'])
                    and row['day_time'] == 0 and row['night'] is False, i)
            probes.append({
                'observation_index_zero_based': i, 'position': row['pos'], 'biome': row['biome'],
                'day_time': row['day_time'], 'night': row['night'],
                'watchman': 'night_watchman' in row['native_placement_callback_pass'],
                'swindler': 'swindler' in row['native_placement_callback_pass'],
            })
    checked(set(entries) == set(TARGETS) and len(starts) == 1 and len(probes) == 45
            and sum(p['swindler'] for p in probes) == 5 and not any(p['watchman'] for p in probes), probes)
    return {'receipt': binding(RUN_RECEIPT), 'table': binding(OLD_TABLE), 'direct_biome_table_rows': entries,
            'road_tag_and_locate': roads, 'generated_structure_start': starts[0], 'day_control_callbacks': probes}


def saved_path_and_native_bounds(probes, table, crosswalk):
    targets = crosswalk['per_species']
    point_sets = [[p['position'] for p in targets[name]['three_distinct_old_direct_candidate_positions']]
                  for name in TARGETS]
    checked(point_sets[0] == point_sets[1] and len(point_sets[0]) == 3, point_sets)
    found = []
    for row, anchor in raw_rows(OLD, {'natural_structure_start'}):
        if row['id'] == ROAD and row['zone'] == 'post_house' and row['chunk'] == '[47, -40]':
            box = list(map(int, re.findall(r'=(-?\d+)', row['bbox'])))
            checked(len(box) == 6, row)
            found.append({'coordinates': box, 'actual_game_tick': row['game_tick'], 'raw': anchor})
    boxes = {tuple(row['coordinates']) for row in found}
    actual, = boxes
    checked(actual == (733, 91, -659, 787, 127, -605)
            and tuple(map(int, re.findall(r'=(-?\d+)', table['generated_structure_start']['record']['bbox'])))
            == actual, (boxes, table))
    query = [v - 16 for v in actual[:3]] + [v + 16 for v in actual[3:]]
    scoped = {}
    for name in TARGETS:
        for evidence in targets[name]['three_distinct_old_direct_candidate_positions']:
            coords = evidence['position']
            start, = evidence['saved_structure_tags']['ecology/roads']['matching_saved_starts']
            checked(start['id'] == ROAD and start['inclusive_query_box'] == query and start['point_inside'], start)
            checked(all(low <= value <= high for low, value, high in zip(query[:3], coords, query[3:], strict=True)),
                    coords)
            scoped[str(coords)] = {'pos': coords, 'same_actual_start_query_box': query,
                                   'saved_start_and_terrain_packet': start['origin_raw_chunk']}
    cases = []
    start_by_tick = {x['actual_game_tick']: x for x in found}
    for (kind, tick, pos), nw in sorted(probes.items()):
        if kind != 'night_watchman' or ('swindler', tick, pos) not in probes:
            continue
        sw = probes['swindler', tick, pos]
        checked(nw['night'] and sw['night'] and nw['biome'] == sw['biome'] and tick in start_by_tick, nw)
        cases.append({'historical_tick': tick, 'pos': pos, 'biome': nw['biome'], 'night': nw['night'],
                      'same_tick_native_structure_start': start_by_tick[tick],
                      'watchman_direct_positive': nw['raw_line'], 'swindler_direct_positive': sw['raw_line']})
    checked(len(cases) == 12 and len(scoped) == 3, cases)
    return {'source': binding(CROSSWALK), 'actual_adjacent_structure_start_count': len(found),
            'native_start_box': actual, 'direct_callback_road_margin': 16, 'tested_points': list(scoped.values()),
            'night_paired_old_callbacks': cases}


def old_windows(intents, visits, points):
    teleports, hits = [], []
    by_species, exact_any_time = Counter(), Counter()
    targets_everywhere = Counter()
    for row, anchor in raw_rows(OLD, {'confirmed_natural_spawn', 'observation_teleport_fixture'}):
        if row['kind'] == 'observation_teleport_fixture':
            teleports.append({'tick': row['game_tick'], 'reason': row['reason'], 'pos': row['pos'], 'raw': anchor})
            continue
        entity = row['species']
        if entity in {f'dynasty:{n}' for n in TARGETS}:
            targets_everywhere[entity] += 1
        position = vector(row['pos'])
        exact = (floor(position[0]) // 16, floor(position[2]) // 16) == ANCHOR_CHUNK
        if exact:
            exact_any_time[entity] += 1
        if exact or any(dist(position, (x + .5, y, z + .5)) <= 48 for x, y, z in points):
            hits.append({'raw': anchor, 'game_tick': row['game_tick'], 'uuid': row['uuid'], 'entity_type': entity,
                         'loaded_from_disk': row['loaded_from_disk'], 'exact_anchor_chunk': exact,
                         'position': position, 'distance_to_nearest_reference_point_blocks': min(
                             dist(position, (x + .5, y, z + .5)) for x, y, z in points),
                         'has_natural_spawner_method_frame': any(
                             'NaturalSpawner.spawnCategoryForPosition' in f for f in row.get('native_spawn_stack', ()))})
    relevant, same, verified_windows = 0, [], []
    lines = [r['raw']['line'] for r in teleports]
    scopes = {}
    for index, teleport in enumerate(teleports):
        if teleport['reason'] != 'explicit_zone_post_house':
            continue
        tick = teleport['tick']
        intent = intents[tick]
        following = teleports[index + 1]
        end = min(tick + intent['hold_ticks'], following['tick'])
        checked(teleport['raw'] == visits[tick]['raw_line'] and end >= tick, teleport)
        windows = {'initial_teleport': teleport, 'hold_intent': intent['raw_line'], 'next_teleport': following,
                   'end_tick_exclusive': end, 'rows_near_points': 0,
                   'fixed_mod_400_clock_instants': (end - 1) // 400 - (tick - 1) // 400}
        verified_windows.append(windows)
        scopes[index] = windows
    for row in hits:
        index = bisect_right(lines, row['raw']['line']) - 1
        if index not in scopes:
            continue
        scope = scopes[index]
        start = scope['initial_teleport']['tick']
        if not start <= row['game_tick'] < scope['end_tick_exclusive']:
            continue
        relevant += 1
        scope['rows_near_points'] += 1
        by_species[row['entity_type']] += 1
        if row['exact_anchor_chunk']:
            same.append(row)
    checked(len(verified_windows) == 26 and relevant == 133 and len(same) == 7
            and all(not row['loaded_from_disk'] for row in same)
            and sum(exact_any_time.values()) == 52 and not targets_everywhere
            and sum(r['fixed_mod_400_clock_instants'] for r in verified_windows) == 27, (relevant, same))
    return {
        'raw_archive': binding(OLD), 'historical_window_bounds': verified_windows,
        'activity_distance_blocks': 48, 'anchor_chunk': ANCHOR_CHUNK,
        'exact_chunk_birth_records_by_species_full_log': exact_any_time,
        'rows_near_anchor_during_bounded_windows': dict(by_species),
        'exact_chunk_joins_during_bounded_windows': same,
        'clock_only_eligible_instants': 27, 'observed_target_uuid_joins': 0,
    }


def frozen_sources():
    pin = binding(FROZEN)
    entries = load(FROZEN)
    sources = {}
    for key, spans in {HOOKS: [(17, 47), (55, 63)], STRUCTURE_FILE: [(13, 38)], ENTITY_FILE: [(47, 60)]}.items():
        path = ROOT / key
        raw = binding(path)
        checked(raw['sha256'] == entries[key], path)
        sources[key] = {'file': raw, 'ranges': ranges(path.read_bytes(), spans)}
    return {'manifest': pin, 'files': sources}


def source_binding():
    provider = binding(MAPPED)
    checked(provider['sha256'] == ARCHIVE_DIGESTS[MAPPED], MAPPED)
    with ZipFile(MAPPED) as archive:
        data = source_ranges(archive, {
            MC + 'server/level/ServerChunkCache.java': [(331, 360)],
            MC + 'world/level/NaturalSpawner.java': [(103, 119), (154, 169)],
            MC + 'world/level/Level.java': [(595, 601)],
        })
    return {'archive': provider, 'ranges': data}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--verify', action='store_true')
    args = parser.parse_args()
    frozen = frozen_sources()
    table = older_native_table(frozen['manifest'])
    crosswalk = load(CROSSWALK)
    probes, intents, visits, _ = road_records()
    static = saved_path_and_native_bounds(probes, table, crosswalk)
    result = {
        'stage': 'POST_HOUSE_OLD_ACTUAL_PREDICATES_AND_CATEGORY_GAPS',
        'date_asia_shanghai': '2026-12-03',
        'current_private_registry_and_tag_resource_binding': binding(REGISTRY),
        'current_private_compiled_habitat_branch_binding': binding(HABITAT),
        'current_private_data_no_structure_table_override': binding(STRUCTURE_POOL),
        'older_frozen_dynasty_sources': frozen,
        'older_native_pool_and_day_callbacks': table, 'older_real_start_and_night_direct_callbacks': static,
        'older_named_post_house_windows_and_raw_birth_controls':
            old_windows(intents, visits, [row['pos'] for row in static['tested_points']]),
        'pinned_source_for_phase_after_candidate_table': source_binding(),
        'findings': [
            'The sealed data admits both target species to CREATURE across the road-tagged biomes. '
            'The older direct table records one weight-one singleton entry per target in the actual '
            'plains and sunflower-plains biome lists. This is direct list evidence for normal-run2. '
            'The old running selection pool at each attempted coordinate remains unrecorded.',
            'Normal-run2 probed 45 tagged road positions in daytime. Five direct positions passed '
            'for swindler and none passed for watchman. Separate earlier timed live records contain '
            '12 same-night paired successes. Their raw generated post-house bounds are from the '
            'same ticks and match the saved geometry plus the production 16-block margin.',
            'The 26 post-house start points lie in independently recorded old teleport events. '
            'The marker-to-marker intervals plus requested hold cap contain 133 logged nearby joins '
            'in monster categories, including seven exact-chunk joins. The 27 clock moments are only '
            'game-time multiples of 400. Continuous player positions, persistent category admission, '
            'weighted draws and same-tick habitat decisions were not observed in those intervals.',
            'The day-clock gate is a diagnosed direct callback rejection path for watchman. Neither '
            'species can be described as absent from the historical base biome list, nor as known to '
            'have lost a witnessed weighted draw. The native birth outcome remains pending for both.',
        ],
        'births': '24/30', 'same_uuid_pickup': '9/10', 'formal_or_native_credit_added': 0,
        'game_or_java_started': False,
    }
    rendered = json.dumps(result, indent=2, ensure_ascii=False) + '\n'
    if args.verify:
        checked(OUTPUT.read_text() == rendered, OUTPUT)
    else:
        with OUTPUT.open('x') as stream:
            stream.write(rendered)
    print('verified direct road biome rows, 12 paired callbacks and 26 observed post-house entry windows')


if __name__ == '__main__':
    main()
