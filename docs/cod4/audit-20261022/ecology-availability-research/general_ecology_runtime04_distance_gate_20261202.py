"""Corroborate exact private startup and world-spawn distances for the six retained habitats."""

import argparse
import importlib.util
import json
from math import dist, floor, isclose
from zipfile import ZipFile

from general_ecology_gap_audit_20261129 import AUDIT, MAPPED, binding, checked
from general_ecology_observed_phase_boundaries_20261202 import DATE, load
from general_ecology_runtime04_registry_and_tags_20261202 import OUTPUT as REGISTRY
from general_ecology_runtime04_scene_coverage_20261202 import OUTPUT as SCENES
from general_ecology_runtime04_six_candidate_trace_20261202 import OUTPUT as TRACE, RUNTIME
from general_ecology_saved_origin_join_20261202 import NBT_READER, PRIVATE
from general_fixed_ecology_references_20261129 import ARCHIVE_DIGESTS, MC, source_ranges


OUTPUT = AUDIT / 'general-ecology-runtime04-six-distance-gates-20261202.json'
WORLD_READY = RUNTIME / 'client-world-ready.json'


def xyz(encoded):
    return tuple(map(float, encoded.strip('()').split(', ')))


def compare_distances(trace, start, spawn):
    center = [v + 0.5 for v in spawn]
    distance_rows = {}
    for key, species in sorted(trace['per_species'].items()):
        existing = []
        for point in species['three_distinct_old_direct_candidate_positions']:
            x, y, z = pos = point['position']
            feet = (x + 0.5, y, z + 0.5)
            player_distance = dist(start, feet)
            from_spawn = dist(center, feet)
            checked(from_spawn > 24 and player_distance > 24, pos)
            existing.append({
                'position': pos, 'historical_placement_callback': point['old_direct_callback']['raw'],
                'fixture_shared_spawn_center_to_actor_feet_blocks': from_spawn,
                'startup_client_player_to_actor_feet_blocks': player_distance,
                'inside_24_block_shared_spawn_exclusion_at_both_saved_checkpoints': from_spawn < 24,
                'inside_128_block_instance_distance_at_client_ready_sample': player_distance <= 128,
            })
        distance_rows[key] = existing
    close = {name for name, positions in distance_rows.items()
             if any(row['inside_128_block_instance_distance_at_client_ready_sample'] for row in positions)}
    checked(close == {'famished_refugee'}, close)
    return distance_rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--verify', action='store_true')
    args = parser.parse_args()
    nbt_spec = importlib.util.spec_from_file_location('runtime04_distance_nbt', NBT_READER)
    nbt = importlib.util.module_from_spec(nbt_spec)
    nbt_spec.loader.exec_module(nbt)
    snapshots = load(REGISTRY)['active_entity_registry_snapshots']
    startup, end = PRIVATE / 'level.dat_old', PRIVATE / 'level.dat'
    for file, key in ((startup, 'runtime04_initial_saved_copy'), (end, 'runtime04_final_saved_copy')):
        checked(binding(file) == snapshots[key]['file'], file)
    early, final = (nbt.read(file)['Data'] for file in (startup, end))
    spawn = [early[k] for k in ('SpawnX', 'SpawnY', 'SpawnZ')]
    border = {k: early[k] for k in ('BorderCenterX', 'BorderCenterZ', 'BorderSize')}
    checked(spawn == [final[k] for k in ('SpawnX', 'SpawnY', 'SpawnZ')] == [-64, 93, -80]
            and all(final[k] == v for k, v in border.items()) and border['BorderSize'] > 10_000, (border, spawn))
    ready = load(WORLD_READY)
    start = xyz(ready['position'])
    checked(start == tuple(early['Player']['Pos']) and ready['dimension'] == 'minecraft:overworld'
            and ready['game_tick'] == early['Time'] + 1, WORLD_READY)
    trace = load(TRACE)
    join, = trace['per_species']['famished_refugee']['same_exact_chunk_independent_native_live_controls']
    zombie = join['driver_join']
    zombie_pos = xyz(zombie['position'])
    checked(zombie['game_time'] == ready['game_tick'] + 1
            and isclose(dist(start, zombie_pos) ** 2, zombie['nearest_player_distance_squared'], abs_tol=1e-10)
            and sum((floor(v) - s) ** 2 for v, s in zip(zombie_pos, spawn, strict=True))
            == zombie['shared_spawn_distance_squared'], zombie['raw'])
    refs = binding(MAPPED)
    checked(refs['sha256'] == ARCHIVE_DIGESTS[MAPPED], MAPPED)
    with ZipFile(MAPPED) as source:
        measured = source_ranges(source, {
            MC + 'world/level/Level.java': [(606, 613)],
            MC + 'world/level/NaturalSpawner.java': [(154, 175), (198, 221), (244, 249)],
            MC + 'world/entity/MobCategory.java': [(6, 14), (68, 70)],
            MC + 'world/entity/EntityType.java': [(469, 471), (675, 684)],
        })
    result = {
        'stage': 'RUNTIME04_CROSS_VALIDATED_START_POSITION_AND_SHARED_SPAWN_DISTANCE',
        'date_asia_shanghai': DATE,
        'raw_client_world_ready_file': binding(WORLD_READY), 'initial_private_level': binding(startup),
        'final_private_level': binding(end), 'target_crosswalk': binding(TRACE),
        'later_scene_teleports': binding(SCENES), 'client_world_ready_tick': ready['game_tick'],
        'client_and_earlier_saved_player_position': start, 'shared_spawn_xyz': spawn, 'shared_border': border,
        'same_chunk_native_control': {
            'raw_join': zombie['raw'], 'game_tick': zombie['game_time'], 'uuid': zombie['uuid'],
            'observed_squared_player_distance': zombie['nearest_player_distance_squared'],
            'observed_squared_spawn_block_distance': zombie['shared_spawn_distance_squared'],
            'both_distances_independently_reproduced': True,
        },
        'per_species': compare_distances(trace, start, spawn),
        'native_source': {'archive': refs, 'checked_members': measured},
        'findings': [
            'A client position at tick 1579884 equals the prior private server Player position. The next '
            'tick same-chunk zombie raw join reports both square distances, independently reproduced '
            'exactly from these saved inputs and its logged coordinates.',
            'The six archived habitat pads all exceed the 24-block shared spawn exclusion. Only the '
            'famished refugee pads sit between 24 and 128 blocks of the startup player sample.',
            'Native player distance blocks <=24 before drawing. The category-derived 128 is checked '
            'after a draw in two different conditions: an entity-type far-spawn flag and whether the '
            'actual mob may be removed when far away. This is a distance crosswalk, not a denial decision.',
            'The startup sample is not extrapolated to later native scopes. The raw zombie and the '
            'older isolated habitat callbacks do not record a target-species draw, veto or join.',
        ],
        'births': [24, 30], 'same_uuid_pickups': [9, 10], 'reference_credit': 0, 'game_or_java_starts': 0,
    }
    rendered = json.dumps(result, indent=2, ensure_ascii=False) + '\n'
    if args.verify:
        checked(OUTPUT.read_text() == rendered, OUTPUT)
    else:
        with OUTPUT.open('x') as stream:
            stream.write(rendered)
    print('verified six target distance bounds and the early zombie control')


if __name__ == '__main__':
    main()
