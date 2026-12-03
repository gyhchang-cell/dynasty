"""Find archived direct callback positives that native shared-spawn distance excludes."""

import argparse
from collections import Counter
import importlib.util
import json
from zipfile import ZipFile

from general_ecology_forest_ocean_fixed_probe_rejections_20261203 import OUTPUT as GEOMETRY
from general_ecology_gap_audit_20261129 import AUDIT, MAPPED, ROOT, binding, checked
from general_ecology_runtime04_distance_gate_20261202 import OUTPUT as STARTUP
from general_ecology_saved_origin_join_20261202 import NBT_READER, PRIVATE, WORK
from general_fixed_ecology_references_20261129 import ARCHIVE_DIGESTS, MC, source_ranges
from general_oil_player_stat_continuity_20261203 import load


OUTPUT = AUDIT / 'general-ecology-three-species-shared-spawn-exclusion-at-direct-probes-20261203.json'
SPAWN_EXCLUSION_SQ = 24 * 24


def read_spawns():
    spec = importlib.util.spec_from_file_location('fixed_spawn_nbt', NBT_READER)
    reader = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(reader)
    results = {}
    for name, world in (('bounded_direct_1', WORK / 'normal-run1/world'),
                        ('bounded_direct_2', WORK / 'normal-run2/world'),
                        ('old_live_checkpoint', WORK / 'live-run1/world'),
                        ('later_private_checkpoint', PRIVATE)):
        path = world / 'level.dat'
        data = reader.read(path)['Data']
        spawn = tuple(data['Spawn' + axis] for axis in 'XYZ')
        border = {k: data[k] for k in ('BorderCenterX', 'BorderCenterZ', 'BorderSize')}
        checked(spawn == (-64, 93, -80)
                and all(abs(spawn[index] - border['BorderCenter' + axis]) < border['BorderSize'] / 2
                        for index, axis in ((0, 'X'), (2, 'Z'))), (world, spawn, border))
        results[name] = {'file': binding(path), 'saved_spawn_xyz': spawn,
                         'border_containing_spawn': border, 'saved_game_time': data['Time']}
    return results


def analyze():
    origin = read_spawns()
    spawn, = {row['saved_spawn_xyz'] for row in origin.values()}
    center = [p + .5 for p in spawn]
    trace = load(STARTUP)
    checked(trace['shared_spawn_xyz'] == list(spawn), STARTUP)
    startup_player = trace['client_and_earlier_saved_player_position']
    inside_positive = Counter()
    outside_positive = Counter()
    inside_sites, outside = [], []
    for row in load(GEOMETRY)['distinct_samples']:
        x, y, z = row['position']
        feet = [x + .5, y, z + .5]
        distance = sum((a - b) ** 2 for a, b in zip(center, feet, strict=True))
        player_dist = sum((a - b) ** 2 for a, b in zip(startup_player, feet, strict=True))
        passed = [name for name, result in row['by_species'].items() if result['recorded_direct_callback_pass']]
        if not passed:
            continue
        site = {
            'sample_xyz': row['position'], 'fixed_run_row_indices': row['direct_sample_index_by_run_zero_based'],
            'direct_callback_positive_species': passed,
            'shared_spawn_center_to_candidate_feet_squared': distance,
            'startup_ready_player_to_candidate_feet_squared': player_dist,
        }
        if distance < SPAWN_EXCLUSION_SQ:
            inside_sites.append(site)
            inside_positive.update(passed)
        else:
            outside.append(site)
            outside_positive.update(passed)
    checked(inside_positive == {'herb_picker': 7, 'jingwei_bird': 7} and len(inside_sites) == 7
            and outside_positive == {'herb_picker': 9, 'jingwei_bird': 15, 'snail_maiden': 20}, inside_positive)
    checked(all(site['startup_ready_player_to_candidate_feet_squared'] > 128 ** 2
                for site in inside_sites + outside), STARTUP)
    return {'shared_spawn_center': center, 'fixed_save_inputs': origin, 'later_player_sample': {
        'game_tick': trace['client_world_ready_tick'], 'xyz': startup_player, 'input': binding(STARTUP)},
        'counts_inside_by_species': inside_positive, 'counts_outside_by_species': outside_positive,
        'historically_positive_points_inside_exclusion': inside_sites,
        'historically_positive_points_outside_exclusion': outside}


def build():
    fixed = binding(MAPPED)
    checked(fixed['sha256'] == ARCHIVE_DIGESTS[MAPPED], MAPPED)
    with ZipFile(MAPPED) as archive:
        spans = source_ranges(archive, {
            MC + 'world/level/Level.java': [(606, 613)],
            MC + 'core/Vec3i.java': [(191, 206)],
            MC + 'world/level/NaturalSpawner.java': [(149, 168), (198, 206), (244, 249)],
            MC + 'world/entity/EntityType.java': [(675, 684)],
        })
    return {
        'stage': 'archived_positive_direct_probes_excluded_at_native_pre_draw_distance',
        'date_asia_shanghai': '2026-12-03',
        'bounded_direct_probe_results': binding(GEOMETRY),
        'native_source': {'archive': fixed, 'members': spans},
        'analysis': analyze(),
        'findings': [
            'The same seven direct successes for Herb Picker and Jingwei test well inside 24 blocks '
            'of the shared-spawn center from all four saved worlds. Under the fixed native order '
            'those exact block positions cannot reach the weighted draw while the shared spawn '
            'stays fixed; the 24-distance guard is evaluated before type selection.',
            'This rules out all 14 direct successes at those seven positions as viable native '
            'selection witnesses. The other 9 Herb Picker, 15 Jingwei and 20 Snail Maiden positive '
            'direct probes lie outside the shared-spawn exclusion. None of them was within 128 '
            'blocks at the retained later startup player sample.',
            'The startup out-of-range observation is one player snapshot. The shared-spawn rule, '
            'the current player distance guard, and category/instance far-spawn behavior are '
            'separate tests. There is no raw attempted candidate in the seven cells at which to '
            'use a first rejecting branch. Later changed player positions and other seeds are open.',
        ],
        'native_counts': {'births': '24/30', 'original_uuid_pickups': '9/10'},
        'formal_or_native_credit_added': 0, 'game_or_java_started': False,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--verify', action='store_true')
    args = parser.parse_args()
    output = json.dumps(build(), indent=2, ensure_ascii=False) + '\n'
    if args.verify:
        checked(OUTPUT.read_text() == output, OUTPUT)
    else:
        with OUTPUT.open('x', encoding='utf-8') as stream:
            stream.write(output)
    print(OUTPUT.relative_to(ROOT))


if __name__ == '__main__':
    main()
