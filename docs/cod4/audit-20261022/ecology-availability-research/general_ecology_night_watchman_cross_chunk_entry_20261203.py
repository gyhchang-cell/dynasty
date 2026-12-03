"""Check the one-offset route into the post-house Night Watchman witness chunk."""

import argparse
from collections import Counter
import importlib.util
import json
from math import floor
from zipfile import ZipFile

from general_ecology_archived_group_seed_blocks_20261203 import OUTPUT as PREVIOUS_SEEDS
from general_ecology_gap_audit_20261129 import AUDIT, MAPPED, ROOT, binding, checked
from general_ecology_post_house_live_history_20261203 import OUTPUT as HISTORY, vector
from general_ecology_runtime04_heightmap_reach_20261202 import ORIGIN, column_heights
from general_ecology_runtime04_release_habitat_branches_20261202 import OUTPUT as HABITAT
from general_ecology_runtime04_six_candidate_trace_20261202 import Archive, OLD, OUTPUT as TRACE
from general_ecology_saved_origin_join_20261202 import NBT_READER, PRIVATE
from general_fixed_ecology_references_20261129 import ARCHIVE_DIGESTS, MC, source_ranges
from general_oil_player_stat_continuity_20261203 import load, locate_at_offset


OUTPUT = AUDIT / 'general-ecology-night-watchman-cross-chunk-entry-20261203.json'
NAME = 'night_watchman'
MAX_ONE_STEP = 5
MAX_PREDRAW_STEPS = 4
TARGET_CHUNK = (45, -42)
ADJACENT_CHUNK = (45, -41)


def coordinate_seed_columns(target, max_steps):
    x, _, z = target
    reach = MAX_ONE_STEP * max_steps
    for sx in range(x - reach, x + reach + 1):
        for sz in range(z - reach, z + reach + 1):
            yield sx, sz


def seed_route(target, before, after):
    x, y, z = target
    checked((x // 16, z // 16) == TARGET_CHUNK, target)
    one_step = [(sx, sz) for sx, sz in coordinate_seed_columns(target, 1)
                if (sx // 16, sz // 16) != TARGET_CHUNK]
    per_block = Counter()
    packets = None
    if one_step:
        checked({(sx // 16, sz // 16) for sx, sz in one_step} == {ADJACENT_CHUNK}, target)
        archived = [archive.open(ADJACENT_CHUNK) for archive in (before, after)]
        (source_chunk, source_packet), (final_chunk, final_packet) = archived
        checked(source_chunk['Status'] == final_chunk['Status'] == 'minecraft:full', target)
        heights = column_heights(source_chunk, -64, 384)
        checked(heights == column_heights(final_chunk, -64, 384), target)
        packets = [source_packet, final_packet]
        for sx, sz in one_step:
            if heights[sx % 16, sz % 16] < y:
                continue
            pos = (sx, y, sz)
            state = before.readback_block(pos)
            checked(state == after.readback_block(pos), pos)
            per_block[state['Name']] += 1
    checked(per_block.keys() <= {'minecraft:stone', 'minecraft:air', 'minecraft:grass'}, per_block)
    pre_draw_chunk_bound = sorted({(sx // 16, sz // 16)
                                   for sx, sz in coordinate_seed_columns(target, MAX_PREDRAW_STEPS)})
    return {
        'target_xyz': target,
        'target_chunk': TARGET_CHUNK,
        'seed_chunks_in_unfiltered_four_step_geometry_bound': pre_draw_chunk_bound,
        'one_step_cross_border_geometric_columns': len(one_step),
        'one_step_cross_border_height_qualifying_columns': sum(per_block.values()),
        'one_step_entry_raw_block_counts': dict(sorted(per_block.items())),
        'one_step_entry_open_at_conductor_check_only': per_block['minecraft:air'] + per_block['minecraft:grass'],
        'one_step_entry_blocked_at_seed_conductor_check': per_block['minecraft:stone'],
        'two_snapshots_of_neighbor_packet': packets,
    }


def saved_fixture_status(before, after, reader):
    levels = {}
    for key, archive in (('old', before), ('later_private', after)):
        p = archive.world / 'level.dat'
        tag = reader.read(p)['Data']
        chunk_force = archive.world / 'data/chunks.dat'
        levels[key] = {
            'source': binding(p),
            'data_time': tag['Time'],
            'shared_spawn': [tag[f'Spawn{axis}'] for axis in 'XYZ'],
            'do_mob_spawning': tag['GameRules']['doMobSpawning'],
            'overworld_forced_chunks_saved_data': binding(chunk_force) if chunk_force.is_file() else None,
        }
    checked(all(level['shared_spawn'] == [-64, 93, -80] and level['do_mob_spawning'] == 'true'
                and level['overworld_forced_chunks_saved_data'] is None for level in levels.values()), levels)
    return levels


def direct_old_geometry(history, routes, saves):
    windows = history['older_named_post_house_windows_and_raw_birth_controls']
    points = [route['target_xyz'] for route in routes]
    positions = set()
    for window in windows['historical_window_bounds']:
        retained = window['initial_teleport']
        event = locate_at_offset(OLD, retained['raw'])
        checked(event['reason'] == retained['reason'] == 'explicit_zone_post_house'
                and retained['pos'] == event['pos'] and retained['tick'] == event['game_tick'], retained)
        positions.add(vector(retained['pos']))
    player, = positions
    px, _, pz = player
    shared = saves['old']['shared_spawn']
    by_pos = []
    for x, y, z in points:
        feet = (x + .5, y, z + .5)
        distance = sum((a - b) ** 2 for a, b in zip(player, feet, strict=True))
        world_spawn_distance = sum((a + .5 - b) ** 2 for a, b in zip(shared, feet, strict=True))
        by_pos.append({'target_xyz': (x, y, z), 'player_destination_to_feet_squared': distance,
                       'saved_spawn_center_to_feet_squared': world_spawn_distance})
        checked(576 < distance < 16384 and world_spawn_distance > 576, (distance, world_spawn_distance))
    chunk_centers = []
    for cx, cz in (TARGET_CHUNK, ADJACENT_CHUNK):
        horiz_sq = (cx * 16 + 8 - px) ** 2 + (cz * 16 + 8 - pz) ** 2
        checked(horiz_sq < 16384, (cx, cz))
        chunk_centers.append({'chunk': (cx, cz), 'nominal_horizontal_center_distance_squared': horiz_sq})
    checked(len(windows['historical_window_bounds']) == 26 and windows['clock_only_eligible_instants'] == 27
            and len(windows['exact_chunk_joins_during_bounded_windows']) == 7
            and windows['observed_target_uuid_joins'] == 0, HISTORY)
    return {
        'matched_teleport_count': len(windows['historical_window_bounds']),
        'named_fixture_destination': player,
        'distance_geometry_if_qa_player_stood_at_logged_destination': by_pos,
        'chunk_centers_if_qa_player_stood_at_logged_destination': chunk_centers,
        'same_chunk_birth_controls_from_previous_review': windows['exact_chunk_joins_during_bounded_windows'],
        'target_spawn_decisions_while_ticking_visibility_known': 0,
    }


def report():
    history = load(HISTORY)
    compiled = load(HABITAT)
    trace = load(TRACE)['per_species'][NAME]
    checked(history['current_private_compiled_habitat_branch_binding'] == binding(HABITAT)
            and trace['placement_type'] == 'ON_GROUND' and trace['category'] == 'CREATURE'
            and trace['native_species_selected_record'] is None
            and trace['native_species_specific_rejection_record'] is None
            and trace['matching_native_target_join_with_later_presence'] == 0, NAME)
    targets = [tuple(p['position']) for p in trace['three_distinct_old_direct_candidate_positions']]
    older_table = history['older_native_pool_and_day_callbacks']['direct_biome_table_rows'][NAME]
    checked(all(rows == [{'weight': 1, 'min': 1, 'max': 1}] for rows in older_table['entries'].values()), older_table)
    spec = importlib.util.spec_from_file_location('watchman_entry_nbt', NBT_READER)
    reader = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(reader)
    before, after = [Archive(world, reader.Nbt) for world in (ORIGIN, PRIVATE)]
    routes = [seed_route(target, before, after) for target in targets]
    by_position = {r['target_xyz']: r for r in routes}
    checked(by_position[728, 109, -660]['one_step_entry_blocked_at_seed_conductor_check'] == 22
            and by_position[728, 118, -660]['one_step_entry_open_at_conductor_check_only'] == 22
            and by_position[728, 118, -664]['one_step_cross_border_geometric_columns'] == 0, by_position)
    saves = saved_fixture_status(before, after, reader)
    native = binding(MAPPED)
    checked(native['sha256'] == ARCHIVE_DIGESTS[MAPPED], MAPPED)
    with ZipFile(MAPPED) as archive:
        source = source_ranges(archive, {
            MC + 'world/level/NaturalSpawner.java': [(115, 120), (130, 180), (198, 225), (275, 282)],
            MC + 'server/level/ServerChunkCache.java': [(333, 359)],
            MC + 'server/level/ServerLevel.java': [(1465, 1475)],
            MC + 'server/level/ChunkMap.java': [(201, 207), (967, 980), (999, 1006)],
            MC + 'world/level/entity/PersistentEntitySectionManager.java': [(144, 159), (327, 333)],
            MC + 'world/level/entity/Visibility.java': [(3, 8), (18, 32)],
            MC + 'world/level/block/Blocks.java': [(45, 46), (170, 170)],
            MC + 'world/level/block/state/BlockBehaviour.java': [(616, 618), (1001, 1009)],
        })
    return {
        'stage': 'named_watchman_saved_seed_to_live_destination_boundary',
        'date_asia_shanghai': '2026-12-03',
        'older_runtime_observed_pool_and_direct_callbacks': binding(HISTORY),
        'private_registered_and_compiled_path_readback': {
            'source': binding(HABITAT), 'watchman': compiled['actual_compiled_species_routes'][NAME],
        },
        'old_same_chunk_seed_support': binding(PREVIOUS_SEEDS),
        'existing_six_species_attempt_crosswalk': binding(TRACE),
        'fixed_native_source': {'archive': native, 'spans': source},
        'fixed_world_inputs': saves,
        'reference_biome_table_rows': older_table,
        'named_old_fixture_geometry': direct_old_geometry(history, routes, saves),
        'position_routes': routes,
        'interpretation': [
            'Before the first weighted draw, each X and Z step is in [-5, 5]. The loop starts with '
            'at most four attempts for a group. An absent draw ends the group. A Watchman draw '
            'updates the group bound to one. The four-step pre-draw envelope is a geometry bound.',
            'At X728 Z-660, all 22 one-step neighbor seed cells at Y109 are stone and block the '
            'group at the conductor gate. The same neighbor columns at Y118 are 16 air and six '
            'grass, which pass that one gate. X728 Z-664 cannot be reached by one cross-border step.',
            'The outer natural iteration checks the starting chunk. A route whose candidate lands '
            'in a different chunk must separately satisfy destination entity ticking before the draw. '
            'Stored minecraft:full means finished generation. Persistent entity visibility is set '
            'from the live FullChunkStatus and is not present in that disk field.',
            'The historical named fixture positions satisfy the static horizontal center and 3D '
            'distance geometry. They do not record tick-time nearest player coordinates, either live '
            'chunk state, the weighted draw or a watchman rejection. The later private trace does '
            'not cover this post-house window. The old seven same-chunk joins are different species.',
        ],
        'counts_retained': {'natural_births': '24/30', 'same_original_uuid_pickups': '9/10'},
        'new_formal_or_native_credit': 0,
        'game_or_java_started': False,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--verify', action='store_true')
    args = parser.parse_args()
    result = json.dumps(report(), ensure_ascii=False, indent=2) + '\n'
    if args.verify:
        checked(OUTPUT.read_text() == result, OUTPUT)
    else:
        with OUTPUT.open('x', encoding='utf-8') as stream:
            stream.write(result)
    print(OUTPUT.relative_to(ROOT))


if __name__ == '__main__':
    main()
