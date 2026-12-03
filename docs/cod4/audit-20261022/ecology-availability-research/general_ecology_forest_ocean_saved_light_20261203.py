"""Reproduce archived placement-probe brightness from saved terrain light layers."""

import argparse
from collections import Counter, defaultdict
from hashlib import sha256
import importlib.util
import json
from zipfile import ZipFile

from general_ecology_forest_ocean_fixed_probe_rejections_20261203 import OUTPUT as GEOMETRY
from general_ecology_gap_audit_20261129 import AUDIT, MAPPED, ROOT, binding, checked
from general_ecology_oil_location_habitats_20261202 import Archive
from general_ecology_saved_origin_join_20261202 import NBT_READER, WORK
from general_fixed_ecology_references_20261129 import ARCHIVE_DIGESTS, FORGE, MC, source_ranges
from general_oil_player_stat_continuity_20261203 import load


OUTPUT = AUDIT / 'general-ecology-forest-ocean-three-species-saved-light-20261203.json'


def nibble(section, tag, x, y, z):
    data = section[tag]
    checked(len(data) == 2048, (section['Y'], tag, len(data)))
    index = (y % 16) << 8 | (z % 16) << 4 | (x % 16)
    return data[index // 2] >> (4 * (index % 2)) & 15


def saved_light(root, point):
    x, y, z = point
    sec_y = y // 16
    by_y = {row['Y']: row for row in root['sections']}
    checked(len(by_y) == len(root['sections']) and root['isLightOn'] == 1, point)
    own = by_y.get(sec_y, {})
    block = nibble(own, 'BlockLight', x, y, z) if 'BlockLight' in own else 0
    sky_source = min((k for k in by_y if k >= sec_y and 'SkyLight' in by_y[k]), default=None)
    if sky_source is None:
        sky = 15
        mode = 'no_saved_sky_layer_at_or_above'
        sky_array = None
    else:
        sky = nibble(by_y[sky_source], 'SkyLight', x, y if sky_source == sec_y else 0, z)
        mode = 'direct_saved_nibble' if sky_source == sec_y else 'bottom_nibble_in_next_saved_sky_layer'
        sky_array = sha256(bytes(by_y[sky_source]['SkyLight'])).hexdigest()
    return {
        'sky_read_path': mode, 'sky_array_section_y': sky_source, 'sky_array_sha256': sky_array,
        'sky': sky, 'block': block, 'recorded_block_array_present': 'BlockLight' in own,
        'raw_brightness_model_at_zero_sky_darken': max(sky, block),
    }


def samples(geometry):
    spec = importlib.util.spec_from_file_location('probe_nbt_light', NBT_READER)
    nbt = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(nbt)
    readback, evidence = {}, {}
    for run in ('normal-run1', 'normal-run2'):
        archive = Archive(WORK / run / 'world', nbt.Nbt)
        previous = {tuple(row['chunk']): row['packet'] for row in geometry['targeted_terrain_packets'][run]}
        reconstructed = {}
        for row in geometry['distinct_samples']:
            point = tuple(row['position'])
            x, _, z = point
            coord = x // 16, z // 16
            root, packet = archive.open(coord)
            pin = {**packet, 'chunk': list(packet['chunk'])}
            checked(pin == previous[coord], pin)
            sample = saved_light(root, point)
            checked(sample['raw_brightness_model_at_zero_sky_darken'] == row['raw_brightness_recorded'], (run, point))
            reconstructed[point] = sample
        readback[run] = reconstructed
        evidence[run] = {'distinct_named_terrain_chunks': len(archive.decoded), 'source_data': geometry['two_retained_input_worlds'][run]}
    checked(readback['normal-run1'] == readback['normal-run2'], 'light reconstruction differs by archive')
    return readback['normal-run2'], evidence


def build():
    geometry = load(GEOMETRY)
    light, evidence = samples(geometry)
    counts = defaultdict(Counter)
    dark_passes = defaultdict(list)
    ocean_bright_rejects = []
    samples_by_position = []
    for row in geometry['distinct_samples']:
        point = tuple(row['position'])
        sample = light[point]
        counts[row['biome']][sample['sky_read_path']] += 1
        for species, direct in row['by_species'].items():
            if row['raw_brightness_recorded'] == 0 and direct['recorded_direct_callback_pass']:
                dark_passes[species].append(point)
            if species == 'snail_maiden' and row['raw_brightness_recorded'] == 15:
                checked(not direct['recorded_direct_callback_pass'] and
                        direct['sufficient_callback_rejection_tests_in_native_source_order'] == ['no_water_at_feet'],
                        point)
                ocean_bright_rejects.append(point)
        samples_by_position.append({'position': point, 'recorded_raw_brightness': row['raw_brightness_recorded'],
                                    'matching_light_readback_in_both_worlds': sample})
    checked({k: len(v) for k, v in dark_passes.items()} ==
            {'herb_picker': 2, 'jingwei_bird': 5, 'snail_maiden': 2}
            and len(ocean_bright_rejects) == 18, dark_passes)
    checked(sum(c['direct_saved_nibble'] for c in counts.values()) == 72 and len(light) == 180, counts)
    source = binding(MAPPED)
    checked(source['sha256'] == ARCHIVE_DIGESTS[MAPPED], MAPPED)
    with ZipFile(MAPPED) as archive:
        fixed = source_ranges(archive, {
            MC + 'world/level/chunk/storage/ChunkSerializer.java': [(125, 140), (284, 319)],
            MC + 'world/level/chunk/DataLayer.java': [(33, 53), (66, 76)],
            MC + 'world/level/lighting/SkyLightSectionStorage.java': [(17, 42)],
            MC + 'world/level/lighting/BlockLightSectionStorage.java': [(15, 19)],
            MC + 'world/level/lighting/LevelLightEngine.java': [(145, 149)],
            MC + 'world/level/LevelReader.java': [(164, 170)],
            MC + 'world/level/block/state/BlockBehaviour.java': [(972, 981), (1001, 1004)],
            FORGE + 'common/extensions/IForgeBlock.java': [(113, 116)],
            FORGE + 'common/extensions/IForgeBlockState.java': [(77, 80)],
        })
    return {
        'stage': 'local_light_nibbles_and_observed_raw_light_world_callback_comparison',
        'date_asia_shanghai': '2026-12-03',
        'direct_probe_crosswalk': binding(GEOMETRY), 'snapshot_sources': evidence,
        'fixed_mapped_sources': {'archive': source, 'spans': fixed},
        'replicated_light_input_counts_by_biome': counts, 'distinct_light_readbacks': samples_by_position,
        'confirmed_zero_raw_brightness_callback_pass_positions': dark_passes,
        'ocean_15_brightness_failed_direct_probes_with_dry_feet': ocean_bright_rejects,
        'interpretation': [
            'Reconstruct day-zero local light as max(block, sky) and compare with the recorded raw brightness. '
            'All 180 agree across the two snapshots. 72 have the actual section sky nibble, while 108 use the '
            'next saved sky layer bottom or visible sky fallback modeled from the fixed source.',
            'The reconstruction assumes zero sky darkening. The historical test did not record density or '
            'runtime lighting fields per actual native candidate. This persisted light is a control for those '
            'direct observations, separate from any later native draw.',
            'Positive direct callbacks at recorded brightness zero occur for all three species. All 18 bright '
            'cold-ocean negatives at brightness 15 have dry feet. In the fixed ground route the support '
            'block emission is a property of the supporting block, a different quantity from local sky/block '
            'brightness. The dry flight and water placement types bypass that native support pre-check.',
        ],
        'native_counts': {'birth': '24/30', 'same_original_uuid_pickup': '9/10'},
        'formal_or_native_credit_added': 0, 'game_or_java_started': False,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--verify', action='store_true')
    args = parser.parse_args()
    rendered = json.dumps(build(), ensure_ascii=False, indent=2) + '\n'
    if args.verify:
        checked(OUTPUT.read_text() == rendered, OUTPUT)
    else:
        with OUTPUT.open('x', encoding='utf-8') as stream:
            stream.write(rendered)
    print(OUTPUT.relative_to(ROOT))


if __name__ == '__main__':
    main()
