"""Check a clearly bounded water-foot branch beside the original Snail Maiden probes."""

import argparse
import importlib.util
import json
from zipfile import ZipFile

from general_ecology_forest_ocean_fixed_probe_rejections_20261203 import OUTPUT as GEOMETRY
from general_ecology_forest_ocean_saved_light_20261203 import OUTPUT as LIGHT
from general_ecology_gap_audit_20261129 import AUDIT, MAPPED, ROOT, binding, checked
from general_ecology_oil_location_habitats_20261202 import Archive
from general_ecology_river_water_scope_20261202 import wet_components
from general_ecology_runtime04_heightmap_reach_20261202 import column_heights
from general_ecology_runtime04_release_habitat_branches_20261202 import OUTPUT as HABITAT
from general_ecology_saved_origin_join_20261202 import NBT_READER, WORK
from general_fixed_ecology_references_20261129 import ARCHIVE_DIGESTS, MC, source_ranges
from general_oil_player_stat_continuity_20261203 import load


OUTPUT = AUDIT / 'general-ecology-snail-maiden-water-surface-foot-offset-20261203.json'
NAME = 'snail_maiden'
OCEAN = 'minecraft:cold_ocean'


def target_columns(inputs):
    indexed = {tuple(row['position']): row for row in inputs['distinct_samples']}
    target = [row for row in indexed.values() if row['biome'] == OCEAN
              and row['raw_brightness_recorded'] == 15]
    checked(len(target) == 18, GEOMETRY)
    for row in target:
        x, y, z = row['position']
        checked(y == row['observed_surface_y'] == 63 and (x, y - 1, z) not in indexed, row)
        witness_below = indexed[x, y - 2, z]
        checked(witness_below['by_species'][NAME]['recorded_direct_callback_pass']
                and not row['by_species'][NAME]['recorded_direct_callback_pass'], row)
        yield row, witness_below


def water_at_height(archive, point):
    wet = wet_components(archive, point)
    checked(wet['unknown_saved_cells'] == 0, point)
    components = wet['water_only_six_face_components']
    checked(len(components) == 1 and components[0]['distinct_xz_columns'] == 49, point)
    return {
        'feet': wet['feet_state'],
        'head': wet['upper_state'],
        'water_mask_hex': wet['literal_water_mask_hex'],
        'component': components[0],
    }


def sample_pair(archive, above, prior_below, height_cache):
    x, y, z = above['position']
    cx, cz = x // 16, z // 16
    terrain, packet = archive.open((cx, cz))
    if (cx, cz) not in height_cache:
        height_cache[cx, cz] = column_heights(terrain, -64, 384)
    max_y = height_cache[cx, cz][x % 16, z % 16]
    checked(max_y == 63, packet)
    air = (x, y, z)
    shifted = (x, y - 1, z)
    floor = (x, y - 2, z)
    profiles = {str(p[1]): water_at_height(archive, p) for p in (air, shifted, floor)}
    dry, one, two = (profiles[str(h)] for h in (63, 62, 61))
    checked(dry['feet']['Name'] == dry['head']['Name'] == one['head']['Name'] == 'minecraft:air'
            and one['feet']['Name'] == two['feet']['Name'] == two['head']['Name'] == 'minecraft:water'
            and not dry['component']['center_cell_in_component'] and dry['component']['count'] == 49
            and one['component']['center_cell_in_component'] and one['component']['count'] == 98
            and two['component']['center_cell_in_component'] and two['component']['count'] == 147, (air, profiles))
    resolved = [archive.readback_biome(p, 20261023) for p in (air, shifted, floor)]
    checked(all(biome['saved_block_biome'] == OCEAN for biome in resolved), (air, resolved))
    checked(prior_below['position'] == list(floor), floor)
    return {'position_at_waterline': air, 'profiles_high_to_low': profiles, 'saved_biome_keys': [OCEAN] * 3,
            'world_surface_initial_y_maximum': max_y,
            'known_y63_callback_row': above['direct_sample_index_by_run_zero_based'],
            'known_y61_callback_row': prior_below['direct_sample_index_by_run_zero_based']}


def build():
    inputs = load(GEOMETRY)
    lit = load(LIGHT)
    checked(lit['direct_probe_crosswalk'] == binding(GEOMETRY), LIGHT)
    selected = list(target_columns(inputs))
    spec = importlib.util.spec_from_file_location('snail_column_nbt', NBT_READER)
    reader = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(reader)
    profiles, sources = {}, {}
    for run in ('normal-run1', 'normal-run2'):
        archive = Archive(WORK / run / 'world', reader.Nbt)
        heights = {}
        profiles[run] = [sample_pair(archive, above, below, heights) for above, below in selected]
        sources[run] = [{'chunk': cell, 'packet': archive.open(cell)[1]} for cell in sorted(archive.decoded)]
    checked(profiles['normal-run1'] == profiles['normal-run2'], 'water profile differs')
    mapped = binding(MAPPED)
    checked(mapped['sha256'] == ARCHIVE_DIGESTS[MAPPED], MAPPED)
    with ZipFile(MAPPED) as archive:
        fixed = source_ranges(archive, {
            MC + 'world/level/NaturalSpawner.java': [(208, 225), (275, 282), (298, 306)],
            MC + 'world/level/block/Blocks.java': [(45, 45), (77, 77)],
            MC + 'world/entity/EntityDimensions.java': [(17, 24)],
            MC + 'world/level/CollisionGetter.java': [(46, 60)],
        })
    return {
        'stage': 'snail_maiden_eighteen_archived_surface_columns_three_altitudes',
        'date_asia_shanghai': '2026-12-03',
        'direct_history_and_tag_proof': binding(GEOMETRY), 'sky_brightness_control': binding(LIGHT),
        'exact_deployed_compiled_rule': binding(HABITAT),
        'fixed_minecraft_source': {'archive': mapped, 'members': fixed},
        'named_archived_terrain': sources, 'column_profiles': profiles['normal-run2'],
        'findings': [
            'At the direct negative positions Y63 there is a 49-cell connected component below, '
            'enough for the shared water-body check, but no water at the proposed feet. At the '
            'direct positive Y61 both body cells are water and the 147-cell component covers '
            'the same 49 columns.',
            'At the historically unsampled Y62 one block lower than the visible waterline, '
            'the feet are water, the head air and the component contains 98 cells in 49 columns. '
            'The compiled snail branch requires water at the feet and no body collision; it '
            'does not require its upper cell to be submerged. The saved cold-ocean biome is '
            'identical at all three heights and Y62 lies inside the stored seed altitude range.',
            'The evidence establishes a candidate height for a later authorized observer, with '
            'the old Y63/Y61 samples supplying a negative and positive direct control. There is '
            'no actual Y62 type draw, callback or mob admission. Live collisions, local density '
            'and ticking chunk availability remain dependent on real same-attempt observations.',
        ],
        'native_counts': {'births': '24/30', 'original_uuid_pickups': '9/10'},
        'formal_or_native_credit_added': 0, 'game_or_java_started': False,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--verify', action='store_true')
    args = parser.parse_args()
    content = json.dumps(build(), ensure_ascii=False, indent=2) + '\n'
    if args.verify:
        checked(OUTPUT.read_text() == content, OUTPUT)
    else:
        with OUTPUT.open('x', encoding='utf-8') as stream:
            stream.write(content)
    print(OUTPUT.relative_to(ROOT))


if __name__ == '__main__':
    main()
