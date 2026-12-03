"""Bound native sampling for each archived positive position without drawing or moving anything."""

import argparse
from collections import Counter
import importlib.util
import json
from zipfile import ZipFile

from general_ecology_flight_footing_readback_20261202 import saved_height
from general_ecology_gap_audit_20261129 import AUDIT, MAPPED, binding, checked
from general_ecology_observed_phase_boundaries_20261202 import DATE, load
from general_ecology_runtime04_six_candidate_trace_20261202 import Archive, OUTPUT as CROSSWALK
from general_ecology_saved_origin_join_20261202 import NBT_READER, PRIVATE, WORK
from general_fixed_ecology_references_20261129 import ARCHIVE_DIGESTS, BASE_DATA, MC, source_ranges


OUTPUT = AUDIT / 'general-ecology-runtime04-six-heightmap-reach-20261202.json'
ORIGIN = WORK / 'static-handoff-20261024/world'
DIMENSION = 'data/minecraft/dimension_type/overworld.json'


def column_heights(section, min_y, height):
    packed = section['Heightmaps']['WORLD_SURFACE']
    return {(x, z): saved_height(packed, x, z, min_y, height) for x in range(16) for z in range(16)}


def saved_bounds(points, source, final, min_y, height, crosswalk):
    result = {}
    for name, entry in sorted(points.items()):
        rows = []
        for record in entry['three_distinct_old_direct_candidate_positions']:
            x, y, z = record['position']
            key = x // 16, z // 16
            local = x & 15, z & 15
            start_chunk, packet_start = source.open(key)
            end_chunk, packet_end = final.open(key)
            start = column_heights(start_chunk, min_y, height)
            end = column_heights(end_chunk, min_y, height)
            checked(start == end and min_y + 1 <= y <= end[local], (name, record['position']))
            neighbourhood = {p: top for p, top in end.items()
                             if max(abs(p[0] - local[0]), abs(p[1] - local[1])) <= 5}
            possible = {p: top for p, top in neighbourhood.items() if min_y + 1 <= y <= top}
            saved = crosswalk['terrain_chunks'][f'{key[0]},{key[1]}']
            checked(json.loads(json.dumps([packet_start, packet_end])) ==
                    [saved['before_packet'], saved['after_packet']], key)
            rows.append({
                'candidate_xyz': [x, y, z], 'old_direct_callback': record['old_direct_callback']['raw'],
                'origin_chunk': list(key), 'same_column_Y_after_chunk_guard': [min_y + 1, end[local]],
                'same_column_target_Y_is_in_range': True,
                'one_step_columns_in_chunk_within_horizontal_offset_range': len(neighbourhood),
                'one_step_columns_in_chunk_with_target_Y_in_range': len(possible),
                'one_step_column_upper_Y_counts': [
                    [top, count] for top, count in sorted(Counter(neighbourhood.values()).items())
                ],
                'either_region_sha_matches_exact_prelaunch':
                    saved['either_full_region_matches_exact_prelaunch'],
                'start_chunk': packet_start, 'end_chunk': packet_end,
            })
        checked(len(rows) == 3, name)
        result[name] = rows
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--verify', action='store_true')
    args = parser.parse_args()
    digest = {path: binding(path) for path in (MAPPED, BASE_DATA)}
    checked(all(pin['sha256'] == ARCHIVE_DIGESTS[path] for path, pin in digest.items()), digest)
    with ZipFile(BASE_DATA) as base:
        values = json.loads(base.read(DIMENSION))
    limits = values['min_y'], values['height']
    checked(limits == (-64, 384), DIMENSION)
    with ZipFile(MAPPED) as archive:
        refs = source_ranges(archive, {
            MC + 'world/level/NaturalSpawner.java': [(115, 120), (130, 165), (275, 282)],
            MC + 'world/level/chunk/ChunkAccess.java': [(177, 189)],
            MC + 'world/level/levelgen/Heightmap.java': [(23, 38), (106, 119), (136, 143)],
            MC + 'util/SimpleBitStorage.java': [(51, 64), (101, 107)],
        })
    nbt_spec = importlib.util.spec_from_file_location('runtime04_heightmap_nbt', NBT_READER)
    nbt = importlib.util.module_from_spec(nbt_spec)
    nbt_spec.loader.exec_module(nbt)
    crosswalk = load(CROSSWALK)
    result = saved_bounds(crosswalk['per_species'], Archive(ORIGIN, nbt.Nbt), Archive(PRIVATE, nbt.Nbt),
                          *limits, crosswalk)
    checked(len(result) == 6 and sum(map(len, result.values())) == 18, result)
    receipt = {
        'stage': 'RUNTIME04_SIX_SCOPE_NATIVE_RANDOM_Y_STATIC_REACH',
        'date_asia_shanghai': DATE, 'witness_crosswalk': binding(CROSSWALK),
        'vanilla_dimension_input': {'archive': digest[BASE_DATA], 'member': DIMENSION,
                                    'min_y': limits[0], 'height': limits[1]},
        'native_sources': {'archive': digest[MAPPED], 'members': refs},
        'by_species': result,
        'findings': [
            'For a seed column in the natively ticked chunk, getHeight returns WORLD_SURFACE first '
            'available minus one and NaturalSpawner adds one back. The lowest Y is discarded by '
            'spawnCategoryForChunk. The inner random offsets change X and Z while Y stays fixed.',
            'All 18 archived predicate-positive points can be reached through the altitude range of '
            'their own columns in the stored maps. For all six species the sampled target heights '
            'also remain available in dozens of same-chunk columns within one possible offset.',
            'Herb picker and Jingwei share a canopy column with an upper bound of 110. The two higher '
            'Jingwei points keep separate altitude options without requiring a separate XZ seed. '
            'The three Snail Maiden positions at Y50–52 are below WORLD_SURFACE first available 63.',
            'This is a necessary location bound. It leaves conductor, distance, visibility, biome '
            'membership, collision and actual category/weighted RNG gates unmeasured. The equal map '
            'layers are read from the older copied fixture and the retained final world, with exact '
            'prelaunch scope per region recorded. No sampler call is inferred.',
        ],
        'births': [24, 30], 'same_uuid_pickups': [9, 10], 'new_native_births': 0,
        'reference_credit': 0, 'game_or_java_started': False,
    }
    rendered = json.dumps(receipt, indent=2, ensure_ascii=False) + '\n'
    if args.verify:
        checked(OUTPUT.read_text() == rendered, OUTPUT)
    else:
        with OUTPUT.open('x') as stream:
            stream.write(rendered)
    print('verified native sampling height bounds for 18 archived points')


if __name__ == '__main__':
    main()
