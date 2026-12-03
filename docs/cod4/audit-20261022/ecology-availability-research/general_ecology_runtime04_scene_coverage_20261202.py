"""Recover where the actual bounded private fixture observed the six candidate sites."""

import argparse
from collections import Counter
import json
from math import dist
from zipfile import ZipFile

from general_ecology_gap_audit_20261129 import AUDIT, MAPPED, PRIVATE, ROOT, binding, checked
from general_ecology_native_callsite_map_20261202 import load_decoder
from general_ecology_observed_phase_boundaries_20261202 import DATE, load
from general_ecology_private_jar_birth_inputs_20261202 import LAUNCH
from general_ecology_runtime04_observer_and_pool_20261202 import (
    HELPER, HELPER_NS, OUTPUT as HELPER_BYTES, released_methods,
)
from general_ecology_runtime04_six_candidate_trace_20261202 import OUTPUT as SIX_TRACE, RUNTIME, raw_rows
from general_fixed_ecology_references_20261129 import ARCHIVE_DIGESTS, MC, source_ranges


OUTPUT = AUDIT / 'general-ecology-runtime04-actual-scene-coverage-20261202.json'


def check_distances(source, teleports):
    result = {}
    for name, sp in source['per_species'].items():
        closest = None
        for position in (row['position'] for row in sp['three_distinct_old_direct_candidate_positions']):
            x, y, z = position
            for to, raw in teleports:
                server_pos = tuple(map(float, to['position'].strip('()').split(', ')))
                distance = dist(server_pos, (x + 0.5, y, z + 0.5))
                if closest is None or distance < closest['three_dimensional_blocks']:
                    closest = {'three_dimensional_blocks': distance, 'candidate_block': position,
                               'recorded_fixture_position': server_pos, 'recorded_fixture_tick': to['game_time'],
                               'reason': to['reason'], 'server_teleport_raw': raw}
        result[name] = closest
    checked(24 < result['famished_refugee']['three_dimensional_blocks'] < 128
            and all(r['three_dimensional_blocks'] > 2700 for k, r in result.items() if k != 'famished_refugee'),
            result)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--verify', action='store_true')
    args = parser.parse_args()
    scope = load(SIX_TRACE)
    driver = RUNTIME / 'native-driver.jsonl'
    passive = RUNTIME / 'passive/observer.jsonl'
    checked(all(binding(path) in scope['native_coverage']['raw_inputs'] for path in (driver, passive)), SIX_TRACE)
    logged = {'private_observer_teleport', 'scene_window_started', 'scene_window_ended',
              'creature_sampling_stays_pending', 'bounded_driver_stop'}
    raw = list(raw_rows(driver, logged))
    teleports = [(row, loc) for row, loc in raw if row['kind'] == 'private_observer_teleport']
    checked(Counter(row['reason'] for row, _ in teleports) ==
            {'real_native_client_attack_counted_vanilla_animal': 43, 'scene_battlefield': 1}, driver)
    scene = {row['kind']: {'event': row, 'source_line': loc}
             for row, loc in raw if row['kind'] != 'private_observer_teleport'}
    begin = scene['scene_window_started']['event']
    end = scene['scene_window_ended']['event']
    pending = scene['creature_sampling_stays_pending']['event']
    checked(begin['scene'] == end['scene'] == 'battlefield' and begin['stage'] == 1
            and begin['game_time'] == pending['game_time'] and end['game_time'] - begin['game_time'] == 800,
            scene)
    sampled = [{'game_tick': row['game_tick'], 'server_overworld_night': row['night'],
                'clock_readback_raw': loc} for row, loc in raw_rows(passive, {'creature_cap_snapshot'})
               if row['dimension'] == 'minecraft:overworld']
    checked(len(sampled) == 12 and all(row['server_overworld_night'] for row in sampled)
            and begin['actual_night'] is True, passive)
    helper = PRIVATE / HELPER
    expected = load(LAUNCH)['final_private_files_sha256'][HELPER]
    checked(binding(helper)['sha256'] == expected, helper)
    decoder = load_decoder()
    with ZipFile(helper) as archive:
        implemented = released_methods(archive, decoder, HELPER_NS + 'NativeSceneDriver', {
            'scene': (37, 50, 51, 100, 103, 155, 176, 197),
            'creaturePendingAndOil': (8, 26, 37, 44, 51, 55, 56, 62, 65),
        })
    archive_pin = binding(MAPPED)
    checked(archive_pin['sha256'] == ARCHIVE_DIGESTS[MAPPED], MAPPED)
    with ZipFile(MAPPED) as archive:
        fixed = source_ranges(archive, {
            MC + 'world/level/Level.java': [(369, 375)],
            MC + 'world/level/NaturalSpawner.java': [(198, 205), (212, 225), (244, 249)],
            MC + 'world/entity/MobCategory.java': [(7, 14), (65, 74)],
        })
    result = {
        'stage': 'RUNTIME04_ACTUAL_SCENE_TIMELINE_AND_CLOCK_COVERAGE',
        'date_asia_shanghai': DATE,
        'six_target_crosswalk': binding(SIX_TRACE), 'compile20_helper_receipt': binding(HELPER_BYTES),
        'native_driver': binding(driver), 'native_passive_observer': binding(passive),
        'scene_transitions': scene, 'minimum_observed_teleport_distance_per_species': check_distances(scope, teleports),
        'overworld_night_samples': sampled,
        'released_helper_relevant_implementation': implemented,
        'forge_source': {'archive': archive_pin, 'members': fixed},
        'bounds': [
            'The logged control flow marked creature sampling pending and selected the battlefield window only. '
            'The nearest logged server position was within 128 blocks of an old Refugee callback point. '
            'All other original candidate sites were at least 2700 blocks away from these 44 teleport endpoints. '
            'Those timestamps do not measure continuous player position or all possible chunk tickets.',
            'The actual Overworld night was true at 12 sampled moments and when the battlefield scene opened. '
            'Level.isNight true implies Level.isDay false for that world at those times, which would permit '
            'the clock part of the Night Watchman predicate. There was no observed post-house attempt.',
            'The negative results therefore do not show that a packed habitat predicate refused any of '
            'the six. They establish which private scene and which native category scopes the trace actually reached.',
        ],
        'births': [24, 30], 'same_uuid_pickups': [9, 10],
        'new_births': 0, 'formal_credit_added': 0, 'game_or_java_starts': 0,
    }
    text = json.dumps(result, indent=2, ensure_ascii=False) + '\n'
    if args.verify:
        checked(OUTPUT.read_text() == text, OUTPUT)
        print('Verified', OUTPUT.relative_to(ROOT))
    else:
        with OUTPUT.open('x', encoding='utf-8') as stream:
            stream.write(text)
        print('Wrote', OUTPUT.relative_to(ROOT))


if __name__ == '__main__':
    main()
