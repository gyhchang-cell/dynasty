"""Contrast forest flight-only witnesses with nearby saved ground support."""

import argparse
from collections import Counter
import importlib.util
from itertools import product
import json
from zipfile import ZipFile

from general_ecology_forest_ocean_fixed_probe_rejections_20261203 import OUTPUT as GEOMETRY
from general_ecology_gap_audit_20261129 import AUDIT, MAPPED, ROOT, binding, checked
from general_ecology_oil_location_habitats_20261202 import Archive
from general_ecology_saved_origin_join_20261202 import NBT_READER, WORK
from general_fixed_ecology_references_20261129 import ARCHIVE_DIGESTS, FORGE, MC, source_ranges
from general_oil_player_stat_continuity_20261203 import load


OUTPUT = AUDIT / 'general-ecology-forest-same-height-footing-after-flight-only-probes-20261203.json'
GROUND = {'air': False, 'glow_lichen': False, 'water': False, 'stone': True, 'deepslate': True,
          'grass_block': True, 'dirt': True, 'gravel': True, 'copper_ore': True, 'iron_ore': True}


def support_near_point(archive, xyz, dy):
    x, y, z = xyz
    clear = Counter()
    candidates, custom = [], []
    for dx, dz in product(range(-5, 6), repeat=2):
        point = x + dx, y + dy, z + dz
        blocks = archive.readback_blocks(point)
        checked(all(blocks.values()), point)
        support = blocks['support']['Name']
        if any(blocks[k]['Name'] != 'minecraft:air' for k in ('feet', 'head')):
            continue
        clear[support] += 1
        if support == 'dynasty:deepslate_jade_ore':
            custom.append(point)
            continue
        checked(support.startswith('minecraft:') and support.removeprefix('minecraft:') in GROUND, (point, support))
        if GROUND[support.removeprefix('minecraft:')] and archive.readback_biome(
                point, 20261023)['saved_block_biome'] == 'minecraft:forest':
            candidates.append({'position': point, 'vanilla_support': support, 'xz_delta': (dx, dz),
                               'minimum_offset_if_y_matches': max(abs(dx), abs(dz))})
    return {'relative_y': dy, 'two_clearbody_cells_by_support': dict(sorted(clear.items())),
            'verified_vanilla_support_and_forest_positions': candidates,
            'excluded_from_vanilla_screen_custom_ore_positions': custom}


def build():
    geometry = load(GEOMETRY)
    wanted = [row for row in geometry['distinct_samples'] if row['biome'] == 'minecraft:forest'
              and row['by_species']['jingwei_bird']['recorded_direct_callback_pass']
              and not row['by_species']['herb_picker']['recorded_direct_callback_pass']]
    checked(len(wanted) == 6, GEOMETRY)
    spec = importlib.util.spec_from_file_location('forest_ground_offset_nbt', NBT_READER)
    reader = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(reader)
    results, packets = {}, {}
    for run in ('normal-run1', 'normal-run2'):
        archive = Archive(WORK / run / 'world', reader.Nbt)
        results[run] = [{'anchor': row['position'], 'source_raw_indices': row['direct_sample_index_by_run_zero_based'],
                         'per_height': [support_near_point(archive, row['position'], dy) for dy in (0, -1, 1, -2, 2)]}
                        for row in wanted]
        packets[run] = [{'chunk': coord, 'packet': archive.open(coord)[1]} for coord in sorted(archive.decoded)]
    checked(results['normal-run1'] == results['normal-run2'], 'forest block-state and biome matches differ')
    same_y = {tuple(record['anchor']): len(record['per_height'][0]['verified_vanilla_support_and_forest_positions'])
              for record in results['normal-run2']}
    checked(same_y == {(-68, 32, -84): 7, (508, 32, -512): 0, (508, 32, -508): 0,
                      (512, 63, -508): 5, (516, 0, -516): 7, (516, 0, -512): 5}, same_y)
    no_support = [record for record in results['normal-run2'] if same_y[tuple(record['anchor'])] == 0]
    checked(all(not record['per_height'][0]['excluded_from_vanilla_screen_custom_ore_positions']
                and record['per_height'][-2]['relative_y'] == -2 for record in no_support), no_support)
    support_below_2 = [len(record['per_height'][-2]['verified_vanilla_support_and_forest_positions'])
                       for record in no_support]
    mapped = binding(MAPPED)
    checked(mapped['sha256'] == ARCHIVE_DIGESTS[MAPPED], MAPPED)
    with ZipFile(MAPPED) as archive:
        native = source_ranges(archive, {
            MC + 'world/level/NaturalSpawner.java': [(130, 151), (154, 180), (275, 282), (307, 326)],
            MC + 'world/level/block/Blocks.java': [(46, 55), (77, 77), (84, 89), (399, 399), (1040, 1040), (1107, 1107)],
            MC + 'world/level/block/state/BlockBehaviour.java': [(324, 331), (1001, 1006)],
            FORGE + 'common/extensions/IForgeBlockState.java': [(156, 159)],
            FORGE + 'common/extensions/IForgeBlock.java': [(245, 248)],
        })
    return {
        'stage': 'six_flight_only_direct_probes_neighbor_ground_candidates_static_slope',
        'date_asia_shanghai': '2026-12-03',
        'matched_archived_direct_probe_and_release_rule_crosswalk': binding(GEOMETRY),
        'source_archive_and_ranges': {'archive': mapped, 'members': native},
        'targeted_forest_snapshot_packets': packets,
        'horizontal_and_vertical_candidates': results['normal-run2'],
        'same_height_supported_counts_near_each_direct_probe': [
            {'anchor': point, 'count': n} for point, n in sorted(same_y.items())
        ],
        'two_lower_y_counts_for_same_height_empty_anchors': support_below_2,
        'interpretation': [
            'The one-step search considers a Chebyshev maximum of five with recorded Y unchanged '
            'and separate air foot/head cells. Four Jingwei-only probe neighborhoods contain '
            'five to seven vanilla supported forest positions at that same Y. At both X508 '
            'Y32 samples, all clear-foot/head cells within one horizontal offset have air or '
            'glow lichen underneath. Neither supplies the required sturdy upward face.',
            'Each X508 neighborhood has dozens of supported forest cells 2 blocks lower in the '
            'saved terrain. A NativeSpawner inner group keeps Y; it cannot move down to these '
            'neighbors during its horizontal offsets. A different seed altitude can reach that '
            'layer when selected. The positions at Y30 are newly modeled, not logged direct checks.',
            'This uses coordinates and stored standard block state as sufficient terrain inputs. '
            'It does not measure draw odds, chunk tickets, current entity collision or admission. '
            'The exact early world archive still lacks a native draw/first rejection for the targets.',
        ],
        'native_counts': {'births': '24/30', 'original_uuid_pickups': '9/10'},
        'native_or_formal_credit_added': 0, 'game_or_java_started': False,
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
