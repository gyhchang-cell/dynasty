"""Distinguish the old swamp's native swimmer witnesses from the missing snail maiden."""

import argparse
from collections import Counter
import json
from math import floor, hypot

from general_ecology_desert_caravan_swindler_boundary_20261203 import numbers, packed_members
from general_ecology_gap_audit_20261129 import AUDIT, ROOT, binding, checked, ranges
from general_ecology_post_house_live_history_20261203 import vector
from general_ecology_runtime04_release_habitat_branches_20261202 import OUTPUT as HABITAT
from general_ecology_runtime04_six_candidate_trace_20261202 import OLD, raw_rows
from general_ecology_saved_origin_join_20261202 import ACCEPTANCE, actual_spawner_stack
from general_oil_player_stat_continuity_20261203 import load


OUTPUT = AUDIT / 'general-ecology-snail-maiden-swamp-live-habitat-control-20261204.json'
ANCHOR = (704.5, -1999.5)
SWIMMERS = {'carp_spirit', 'crab_soldier', 'river_imp'}
TARGET = 'snail_maiden'
IDS = SWIMMERS | {TARGET}


def old_registry():
    registry = ACCEPTANCE / 'normal-run2-observations.json'
    result = {}
    for i, row in enumerate(load(registry)['observations']):
        if row['kind'] != 'registered_species' or row['id'] not in IDS:
            continue
        kind = row['id']
        swamp, = [entry for entry in row['biomes'] if entry['biome'] == 'minecraft:swamp']
        checked(row['category'] == ('creature' if kind == TARGET else 'monster')
                and swamp['native_spawn_entries'] == [{'weight': 1, 'min': 1, 'max': 1}], row)
        result[kind] = {'index': i, 'category': row['category'], 'swamp_entry': swamp}
    checked(set(result) == IDS, result)
    paths = {f'data/dynasty/forge/biome_modifier/secondary_{type_id}.json' for type_id in IDS}
    tag = 'data/dynasty/tags/worldgen/biome/secondary/snail_maiden.json'
    jar = packed_members(paths | {tag})
    checked('minecraft:swamp' in jar['members'][tag]['value']['values'], jar)
    return {'separate_native_registry_snapshot': binding(registry), 'observed_entries': result, 'sealed_jar': jar}


def build():
    manifest = OLD.with_name('phase8-inputs-before.json')
    observer = ROOT / 'tools/cod4/ecology-acceptance/src/EcologyLiveAcceptance.java'
    obs = binding(observer)
    source = observer.read_bytes()
    checked(load(manifest)[obs['path']] == obs['sha256']
            and b'if(seen.size()>=3)continue;if(SpawnPlacements.checkSpawnRules' in source, observer)
    session = None
    slices, controls, zone_moves, joins = [], [], [], []
    for row, raw in raw_rows(OLD, {'start', 'native_biome_locate', 'positive_native_position',
                                  'zone_scan_finished', 'confirmed_natural_spawn',
                                  'qa_control_applied', 'observation_teleport_fixture'}):
        kind = row['kind']
        if kind == 'start':
            session = {'start': row['game_tick'], 'raw': raw, 'cold_ocean_positive_samples': [],
                       'swamp_initial_locates': [], 'swamp_completed_scans': []}
            slices.append(session)
        elif kind == 'native_biome_locate' and row['biome'] == 'swamp':
            checked(numbers(row['found']) == (704, 64, -2000), row)
            session['swamp_initial_locates'].append({'row': row, 'raw': raw})
        elif kind == 'positive_native_position' and row['species'] == TARGET:
            checked(row['biome'] == 'minecraft:cold_ocean', row)
            session['cold_ocean_positive_samples'].append({'row': row, 'raw': raw})
        elif kind == 'zone_scan_finished' and row['zone'] == 'swamp':
            session['swamp_completed_scans'].append({'row': row, 'raw': raw})
        elif kind == 'qa_control_applied':
            control = json.loads(row['control'])
            if control.get('observe_zone') == 'swamp':
                controls.append((row['game_tick'], control, raw))
        elif kind == 'observation_teleport_fixture':
            if row['reason'].startswith(('explicit_zone_', 'natural_spawn_observation_zone_')):
                zone_moves.append((row, raw))
        elif kind == 'confirmed_natural_spawn':
            checked(row['species'] != f'dynasty:{TARGET}', row)
            if row['biome'] == 'minecraft:swamp':
                joins.append((row, raw))
    checked(len(slices) == len(controls) == 8, len(controls))
    for s in slices:
        checked(len(s['cold_ocean_positive_samples']) == 3 and len(s['swamp_initial_locates']) == 1
                and s['cold_ocean_positive_samples'][-1]['row']['game_tick'] + 60
                == s['swamp_initial_locates'][0]['row']['game_tick'], s)
    windows, unpaired = [], []
    for start, control, raw_control in controls:
        same = [(row, raw) for row, raw in zone_moves if row['game_tick'] == start
                and row['reason'] == 'explicit_zone_swamp']
        if not same:
            unpaired.append({'tick': start, 'command': control, 'raw': raw_control})
            continue
        (move, raw_move), = same
        x, y, z = vector(move['pos'])
        checked((x, z) == ANCHOR and raw_control['line'] == raw_move['line'] + 1, move)
        next_move, next_raw = next((row, raw) for row, raw in zone_moves if row['game_tick'] > start)
        end = min(start + control['hold_ticks'], next_move['game_tick'])
        events = [(row, raw) for row, raw in joins if start <= row['game_tick'] < end]
        counts = Counter(row['species'] for row, _ in events)
        swimmer_rows = []
        for row, raw in events:
            if row['species'].split(':', 1)[1] not in SWIMMERS or not row['species'].startswith('dynasty:'):
                continue
            px, py, pz = vector(row['pos'])
            checked(row['loaded_from_disk'] is False
                    and actual_spawner_stack(row.get('native_spawn_stack', [])), row)
            swimmer_rows.append({'row': row, 'raw': raw, 'chunk': [floor(px) // 16, floor(pz) // 16],
                                 'horizontal_distance_to_named_anchor': hypot(px - x, pz - z)})
        checked(swimmer_rows and all(r['chunk'] != [44, -125] for r in swimmer_rows), swimmer_rows)
        windows.append({'start_inclusive': start, 'end_exclusive': end, 'xyz': [x, y, z],
                        'zone_observer': raw_move, 'control': raw_control,
                        'following_zone': {'row': next_move, 'raw': next_raw},
                        'observed_swamp_join_counts': counts, 'three_aquatic_monster_type_witnesses': swimmer_rows})
    checked(len(windows) == 7 and [x['tick'] for x in unpaired] == [10501]
            and sum(len(x['three_aquatic_monster_type_witnesses']) for x in windows) == 55, windows)
    return {
        'stage': 'swamp_alternative_to_cold_ocean_birth_gaps',
        'raw_old_events': binding(OLD), 'fixed_observer': {'pin': obs, 'manifest': binding(manifest),
                       'callsite': ranges(source, [(51, 55), (63, 76), (80, 86)])},
        'active_registry_evidence': old_registry(), 'prior_release_placement_analysis': binding(HABITAT),
        'initial_probe_slices': slices, 'named_swamp_observation_windows': windows,
        'old_control_without_matching_fixture_teleport': unpaired,
        'conclusions': [
            'The secondary swamp registry gave the target a weight-one CREATURE entry. The '
            'three aquatic comparison types had weight-one MONSTER entries and 55 real '
            'same-process fresh joins through NativeSpawner during seven named windows.',
            'No comparison swimmer is in the exact chunk of the named observation teleport. '
            'The closest witnesses establish aquatic placement activity in other swamp chunks. '
            'The logs do not record the target connectivity or its specific draw there.',
            'Each archived initial swamp locate followed three cold-ocean direct positives by '
            '60 ticks. The pinned final observer skips a species after three direct points, so '
            'the missing swamp-direct row is not an observed swamp rejection.',
            'The 10501 control command has no corresponding rooted swamp telemetry teleport. '
            'It is excluded from the seven observation windows. Target birth remains unresolved.',
        ],
        'formal_or_native_credit_added': 0, 'game_or_java_started': False,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--verify', action='store_true')
    args = parser.parse_args()
    content = json.dumps(build(), indent=2, ensure_ascii=False) + '\n'
    if args.verify:
        checked(OUTPUT.read_text() == content, OUTPUT)
    else:
        with OUTPUT.open('x', encoding='utf-8') as stream:
            stream.write(content)
    print(OUTPUT.relative_to(ROOT))


if __name__ == '__main__':
    main()
