"""Compare fixed aquatic placement returns with the same saved terrain offline."""

import argparse
from collections import Counter
import importlib.util
from itertools import product
import json
from zipfile import ZipFile

from general_ecology_gap_audit_20261129 import AUDIT, MAPPED, ROOT, binding, checked
from general_ecology_observed_phase_boundaries_20261202 import DATE, HOOKS, load, source
from general_ecology_oil_location_habitats_20261202 import Archive
from general_ecology_river_water_scope_20261202 import wet_components
from general_ecology_saved_origin_join_20261202 import ACCEPTANCE, NBT_READER, WORK
from general_fixed_ecology_references_20261129 import ARCHIVE_DIGESTS, MC, source_ranges


OUTPUT = AUDIT / 'general-ecology-snail-water-body-readback-20261202.json'
NEGATIVE = (-508, 0, 512)
CONTROL = (-512, 0, 512)
OUTSIDE_TAG = (512, 61, -508)


def read_save(case, nbt):
    observations = ACCEPTANCE / f'{case}-observations.json'
    log = ACCEPTANCE / f'{case}.log'
    checked(b'ECOLOGY_NATIVE_FINISHED NATIVE_BOUNDED_CHECK_COMPLETED' in log.read_bytes(), log)
    recorded = load(observations)
    world = WORK / case / 'world'
    checked(world.resolve() == world, world)
    level = world / 'level.dat'
    seed = nbt.read(level)['Data']['WorldGenSettings']['seed']
    checked(seed == recorded['seed'] == 20261023, level)
    archive = Archive(world, nbt.Nbt)
    summaries = {}
    cases = Counter()
    for i, point in enumerate(recorded['observations']):
        if point['kind'] != 'normal_world_position' or 'WaterFluid$Source@' not in point['fluid']:
            continue
        pos = tuple(map(int, point['pos'].split(', ')))
        water = wet_components(archive, pos)
        biome = archive.readback_biome(pos, seed)
        x, _, z = pos
        margin = sorted({((x + dx) // 16, (z + dz) // 16) for dx, dz in product((-4, 4), repeat=2)})
        chunks = [archive.open(k) for k in margin]
        checked(all(loaded and loaded[0]['Status'] == 'minecraft:full' for loaded in chunks), (case, pos))
        checked(water['unknown_saved_cells'] == 0 and water['center_component_reaches_threshold']
                and biome['saved_block_biome'] == point['biome'], (case, pos))
        passed = 'snail_maiden' in point['native_placement_callback_pass']
        tagged = 'snail_maiden' in point['biome_tag_members']
        cases[(passed, tagged, water['upper_state']['Name'])] += 1
        summaries[pos] = {
            'observation_index_zero_based': i, 'position': pos,
            'direct_callback_return': passed, 'biome_tag_present': tagged, 'saved_biome': biome,
            'water_readback': water, 'saved_body_margin_chunks_full': [loaded[1] for loaded in chunks],
        }
    checked(len(summaries) == 22 and cases == {(True, True, 'minecraft:water'): 20,
            (False, True, 'minecraft:deepslate'): 1, (False, False, 'minecraft:water'): 1}, (case, cases))
    checked(summaries[NEGATIVE]['water_readback']['upper_state']['Name'] == 'minecraft:deepslate'
            and not summaries[NEGATIVE]['direct_callback_return']
            and summaries[CONTROL]['direct_callback_return']
            and not summaries[OUTSIDE_TAG]['biome_tag_present'], case)
    return {
        'log': binding(log), 'source_observations': binding(observations), 'save_level': binding(level),
        'region_inputs': [binding(path) for path in sorted(archive.paths)],
        'source_water_positions': [summaries[pos] for pos in sorted(summaries)],
        'classification': [{'direct_callback_return': p, 'biome_tag_present': b, 'saved_upper_block': s, 'count': v}
                           for (p, b, s), v in sorted(cases.items())],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--verify', action='store_true')
    args = parser.parse_args()
    locked = ACCEPTANCE / 'frozen-source-sha256.json'
    frozen_files = load(locked)
    inputs = {
        HOOKS: [(21, 29), (32, 36), (53, 70)],
        'src/main/java/com/dynasty/expansion/SecondaryMobs.java': [(31, 35), (53, 58)],
        'src/main/java/com/dynasty/blueprint/EcologyManager.java': [(46, 61)],
    }
    sources = []
    for name, spans in inputs.items():
        frozen = source(WORK / 'frozen' / name, spans)
        current = source(ROOT / name, spans)
        checked(frozen['sha256'] == current['sha256'] == frozen_files[name], name)
        sources.append({'frozen': frozen, 'current': current})
    spec = importlib.util.spec_from_file_location('ecology_saved_nbt', NBT_READER)
    nbt = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(nbt)
    runs = {case: read_save(case, nbt) for case in ('normal-run1', 'normal-run2')}
    projected = lambda run: {tuple(row['position']): (row['direct_callback_return'], row['biome_tag_present'],
                                                     row['water_readback']['literal_water_mask_hex'])
                             for row in run['source_water_positions']}
    checked(projected(runs['normal-run1']) == projected(runs['normal-run2']), 'Expected replicated points')
    archive_binding = binding(MAPPED)
    checked(archive_binding['sha256'] == ARCHIVE_DIGESTS[MAPPED], MAPPED)
    with ZipFile(MAPPED) as archive:
        geometry = source_ranges(archive, {
            MC + 'world/entity/EntityDimensions.java': [(17, 24)],
            MC + 'world/level/CollisionGetter.java': [(46, 60), (71, 76)],
            MC + 'world/level/block/Blocks.java': [(1107, 1107)],
            MC + 'world/level/block/RotatedPillarBlock.java': [(11, 35)],
            MC + 'world/level/block/state/BlockBehaviour.java': [(323, 331), (675, 685), (971, 975)],
        })
    receipt = {
        'stage': 'TWO_ARCHIVED_FIXED_RUNS_SAME_AQUATIC_POSITIVE_AND_NEGATIVES',
        'date_asia_shanghai': DATE,
        'observed_cases': runs, 'retained_nbt_reader': binding(NBT_READER),
        'frozen_manifest': binding(locked), 'dynasty_source': sources,
        'native_collision_source': {'archive': archive_binding, 'members': geometry},
        'conclusion': [
            'Both runs probed the same 22 source-water positions. All 22 have a qualifying component containing '
            'the feet in the matching saved block palette. This stricter literal-water reconstruction suffices '
            'as a lower bound for the live predicate, which can use any connected WATER-tagged component.',
            'The sole tagged false at (-508, 0, 512) has 48 literal-water cells in 27 columns. Dry-space collision '
            'is tested before water connectivity in Dynasty. The saved full colliding deepslate at '
            '(-508, 1, 512) intersects the 0.8 by 1.1 bounding box grown from its feet.',
            'At (-512, 0, 512), four blocks away in the same cold ocean, a connected water component '
            'and a water block above coincide with a true return in both runs. At (512, 61, -508), the '
            'archived biome is forest and the actual tag membership is absent despite connected water.',
            'The geometry and tag independently suffice to reject those saved positions under the fixed default '
            'predicate. The exact first live rejecting branch was not recorded, and saved FULL status is not '
            'proof of in-memory availability earlier in the run. The direct calls used prescribed spawn types '
            'and do not demonstrate weighted native selection, entity survival or admission.',
        ],
        'formal_credit_added': 0, 'native_credit_added': 0, 'game_or_java_starts': 0,
    }
    body = json.dumps(receipt, indent=2, ensure_ascii=False) + '\n'
    if args.verify:
        checked(OUTPUT.read_text() == body, OUTPUT)
        print('Verified', OUTPUT.relative_to(ROOT))
    else:
        with OUTPUT.open('x', encoding='utf-8') as stream:
            stream.write(body)
        print('Wrote', OUTPUT.relative_to(ROOT))


if __name__ == '__main__':
    main()
