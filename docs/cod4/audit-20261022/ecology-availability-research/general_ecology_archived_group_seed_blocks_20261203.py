"""Read the native group seed conductor gate at archived one-offset columns."""

import argparse
from collections import Counter, defaultdict
import importlib.util
import json
from zipfile import ZipFile

from general_ecology_gap_audit_20261129 import AUDIT, MAPPED, binding, checked
from general_ecology_runtime04_heightmap_reach_20261202 import ORIGIN, OUTPUT as HEIGHTS, column_heights
from general_ecology_runtime04_six_candidate_trace_20261202 import Archive
from general_ecology_saved_origin_join_20261202 import NBT_READER, PRIVATE
from general_fixed_ecology_references_20261129 import ARCHIVE_DIGESTS, MC, source_ranges
from general_oil_player_stat_continuity_20261203 import load


OUTPUT = AUDIT / 'general-ecology-archived-group-seed-conductor-readback-20261203.json'
SOLID = {'stone', 'iron_ore', 'grass_block', 'dirt', 'birch_log', 'oak_log', 'gravel'}
NON_CONDUCTOR = {'air', 'grass', 'water', 'seagrass', 'tall_seagrass', 'kelp_plant', 'birch_leaves', 'oak_leaves'}


def source():
    pin = binding(MAPPED)
    checked(pin['sha256'] == ARCHIVE_DIGESTS[MAPPED], MAPPED)
    with ZipFile(MAPPED) as archive:
        reads = source_ranges(archive, {
            MC + 'world/level/NaturalSpawner.java': [(115, 120), (130, 165), (275, 282)],
            MC + 'world/level/block/Blocks.java': [(45, 54), (77, 95), (129, 131), (170, 174), (788, 788),
                                                 (1171, 1175), (1201, 1203)],
            MC + 'world/level/block/state/BlockBehaviour.java': [(321, 337), (616, 618), (675, 685),
                                                                (936, 947), (1001, 1009), (1076, 1080)],
            MC + 'world/level/block/LiquidBlock.java': [(67, 69)],
            MC + 'world/phys/shapes/CollisionContext.java': [(8, 12)],
            MC + 'world/phys/shapes/EntityCollisionContext.java': [(13, 20), (48, 50)],
        })
    return {'fixed_source_archive': pin, 'source_members': reads, 'conductor_block_names': sorted(SOLID),
            'non_conductor_block_names': sorted(NON_CONDUCTOR)}


def around_known_points():
    spec = importlib.util.spec_from_file_location('seed_block_archive_nbt', NBT_READER)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    copied, final = [Archive(path, module.Nbt) for path in (ORIGIN, PRIVATE)]
    mapped_positions = defaultdict(set)
    old = load(HEIGHTS)['by_species']
    prior = {}
    for name, points in old.items():
        for row in points:
            key = tuple(row['candidate_xyz'])
            mapped_positions[key].add(name)
            prior[key] = row
    verified = {}
    for (x, y, z), names in sorted(mapped_positions.items()):
        pos = (x, y, z)
        key = (x // 16, z // 16)
        old_chunk, old_packet = copied.open(key)
        latest_chunk, latest_packet = final.open(key)
        a = column_heights(old_chunk, -64, 384)
        b = column_heights(latest_chunk, -64, 384)
        checked(a == b and old_chunk['Status'] == latest_chunk['Status'] == 'minecraft:full', key)
        old_sources = [prior[pos]['start_chunk'], prior[pos]['end_chunk']]
        checked(json.loads(json.dumps([old_packet, latest_packet])) == old_sources, pos)
        blocks = Counter()
        mask = []
        for (local_x, local_z), top in sorted(b.items()):
            if top < y or max(abs(local_x - x % 16), abs(local_z - z % 16)) > 5:
                continue
            seed = (key[0] * 16 + local_x, y, key[1] * 16 + local_z)
            before = copied.readback_block(seed)
            after = final.readback_block(seed)
            checked(before == after and after is not None, (seed, before, after))
            block = after['Name'].removeprefix('minecraft:')
            checked(block in SOLID | NON_CONDUCTOR, (seed, after))
            blocks[block] += 1
            mask.append({'xz_offset_from_direct_positive': [seed[0] - x, seed[2] - z],
                         'stored_cell': after, 'highest_initial_y_in_column': top})
        checked(len(mask) == prior[pos]['one_step_columns_in_chunk_with_target_Y_in_range'], (pos, blocks))
        verified[str(pos)] = {
            'target': pos, 'species_with_older_direct_callback_pass_at_point': sorted(names),
            'stored_height_qualifying_columns': len(mask), 'one_step_seed_columns': mask,
            'by_block': dict(sorted(blocks.items())),
            'excluded_only_by_conductor_before_group_iteration': sum(blocks[name] for name in SOLID),
            'not_excluded_by_conductor_only': sum(blocks[name] for name in NON_CONDUCTOR),
        }
    checked(len(verified) == 14, len(verified))
    road = verified['(728, 109, -660)']
    checked(road['stored_height_qualifying_columns'] == 99
            and road['excluded_only_by_conductor_before_group_iteration'] == 92, road['by_block'])
    return {'preceding_height_and_archive_comparison': binding(HEIGHTS),
            'archive_region_bindings': [binding(path) for arc in (copied, final) for path in sorted(arc.paths)],
            'same_xz_neighborhood_tested_with_both_snapshots': verified}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--verify', action='store_true')
    args = parser.parse_args()
    receipt = {
        'stage': 'STATIC_GROUP_SEED_BLOCKS_SUPPORT_ONLY', 'date_asia_shanghai': '2026-12-03',
        'fixed_group_and_block_source': source(), 'saved_seed_positions': around_known_points(),
        'findings': [
            'Live NaturalSpawner tests the block at the chosen seed before allocating any of its '
            'three inner groups. A redstone conductor suppresses all of those drift opportunities '
            'even if their other positions would meet the selected species callback. Horizontal '
            'candidate offsets keep the chosen Y.',
            'At the lower road witness, 90 stone and 2 ore cells among 99 height-qualified same-chunk '
            'columns in a one-offset neighborhood block group initialization at Y109. The seven air '
            'cells survive this test only. At the forest shared ground/flight witness, 54 of 90 '
            'are conductors. In the three cold-ocean levels water and underwater plants leave most '
            'columns open for this check. Leaves are explicitly non-conductors and can still block '
            'the actual entity geometry or species requirement.',
            'Counts describe matching stored terrain and fixed native block policy. They are neither '
            'random odds nor live attempts. They omit longer drift, other starting chunks, distance, '
            'candidate category, row selection, collision, callback and fresh admission. Record them '
            'as supporting geometry for the existing native selection and height analyses.',
        ],
        'native_births': '24/30', 'same_uuid_pickups': '9/10', 'new_formal_or_native_credit': 0,
        'game_or_java_starts': 0,
    }
    encoded = json.dumps(receipt, ensure_ascii=False, indent=2) + '\n'
    if args.verify:
        checked(OUTPUT.read_text() == encoded, OUTPUT)
    else:
        with OUTPUT.open('x', encoding='utf-8') as handle:
            handle.write(encoded)
    print('verified 14 distinct saved seed-cell neighborhoods against the group-start conductor gate')


if __name__ == '__main__':
    main()
