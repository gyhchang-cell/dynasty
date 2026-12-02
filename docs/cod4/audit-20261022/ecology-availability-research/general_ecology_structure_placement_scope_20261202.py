"""Join older structure-bound placement positions to distinct native chunk scopes."""

import argparse
from collections import defaultdict
import importlib.util
import json

from general_ecology_gap_audit_20261129 import AUDIT, ROOT, binding, checked
from general_ecology_observed_phase_boundaries_20261202 import DATE, HOOKS, load, source
from general_ecology_oil_location_habitats_20261202 import Archive, battlefield_category_records, frozen_json, scan_tags
from general_ecology_saved_origin_join_20261202 import ACCEPTANCE, NATIVE_LOGS, NBT_READER, PRIVATE, WORK


OUTPUT = AUDIT / 'general-ecology-battlefield-road-positive-placement-scope-20261202.json'
TARGETS = {'famished_refugee': ('blueprint/ghost_sites', 'secondary/ruins'), 'swindler': ('ecology/roads',)}
EARLIER_SCOPES = {
    AUDIT / 'general-ecology-oil-location-habitats-20261202.json': 'runtime_chunk_category_overlap',
    AUDIT / 'general-ecology-river-water-scope-20261202.json': 'battlefield_native_category_distinct_overlap',
}


def archive_points(world, settings, point_groups, nbt):
    checked(world.resolve() == world, world)
    archive = Archive(world, nbt.Nbt)
    level = world / 'level.dat'
    seed = nbt.read(level)['Data']['WorldGenSettings']['seed']
    checked(seed == 20261023, level)
    result = {}
    for name, points in point_groups.items():
        tags, terrain_adaptation, expected_structure = settings[name]
        records = []
        for point in points:
            pos = point['position']
            biome = archive.readback_biome(pos, seed)
            blocks = archive.readback_blocks(pos)
            structure = scan_tags(archive, pos, tags, terrain_adaptation)
            matches = {key: [start for start in v['matching_saved_starts'] if start.get('point_inside')]
                       for key, v in structure['tags'].items()}
            checked(biome['saved_block_biome'] == point['biome']
                    and blocks['feet']['Name'] == blocks['head']['Name'] == 'minecraft:air'
                    and all({start['id'] for start in vals} == {expected_structure} for vals in matches.values())
                    and not any(v['dedup_or_budget_can_depend_on_live_iteration'] for v in structure['tags'].values()),
                    (world, name, pos))
            records.append({
                'older_positive_observation_index': point['index'], 'position': pos, 'biome': biome,
                'saved_blocks': blocks, 'saved_full_neighbor_count': len(structure['full_saved_neighbors']),
                'matching_typed_start_boxes': matches,
            })
        result[name] = records
    return {'world': binding(level), 'region_inputs': [binding(p) for p in sorted(archive.paths)],
            'species': result}


def position_chunks(points):
    by_chunk = defaultdict(list)
    for point in points:
        x, y, z = point['position']
        by_chunk[(x // 16, z // 16)].append([x, y, z])
    return by_chunk


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--verify', action='store_true')
    args = parser.parse_args()
    spec = importlib.util.spec_from_file_location('ecology_structure_nbt', NBT_READER)
    nbt = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(nbt)
    observations = ACCEPTANCE / 'normal-run2-observations.json'
    rows = load(observations)['observations']
    point_groups = {}
    settings = {}
    pinned = {}
    for name, tags in TARGETS.items():
        positive = [{'index': i, 'biome': row['biome'], 'position': tuple(map(int, row['pos'].split(', ')))}
                    for i, row in enumerate(rows) if name in row.get('native_placement_callback_pass', ())]
        point_groups[name] = positive
        per_tag = {}
        adaptations = {}
        for tag in tags:
            data, pinned[tag] = frozen_json(f'tags/worldgen/structure/{tag}.json')
            per_tag[tag] = set(data['values'])
        for key in sorted(set.union(*per_tag.values())):
            data, pinned[key] = frozen_json(f'worldgen/structure/{key.split(":")[1]}.json')
            adaptations[key] = data.get('terrain_adaptation', 'none')
        expected = 'dynasty:ruined_battlefield' if name == 'famished_refugee' else 'dynasty:post_house'
        settings[name] = per_tag, adaptations, expected
    checked({name: len(rows) for name, rows in point_groups.items()} == {'famished_refugee': 9, 'swindler': 5},
            observations)
    readbacks = {
        'normal_run2': archive_points(WORK / 'normal-run2/world', settings, point_groups, nbt),
        'later_private_runtime_fixture': archive_points(PRIVATE, settings, point_groups, nbt),
    }
    refugee = battlefield_category_records(position_chunks(point_groups['famished_refugee']), 'refugee_positive_chunks')
    matched = refugee['matching_scopes_in_observation_window']
    checked(len(matched) == 8 and all(row['creature_category_closed_before_selection'] and not row['local_result_observed']
                                   for row in matched), observations)
    old_ids = {r['scope'] for p, key in EARLIER_SCOPES.items()
               for r in load(p)[key]['matching_scopes_in_observation_window']}
    new_ids = {r['scope'] for r in matched}
    checked(len(old_ids) == 16 and new_ids & old_ids == {226, 273} and len(old_ids | new_ids) == 22, matched)
    roads = position_chunks(point_groups['swindler'])
    road_cover = {}
    for case in ('runtime-03', 'runtime-04'):
        gates = NATIVE_LOGS / case / 'native-gates/native-gates.jsonl'
        scoped = [row['scope_id'] for line in gates.read_bytes().splitlines()
                  if b'"kind":"native_persistent_chunk_opportunity"' in line
                  and tuple((row := json.loads(line))['chunk']) in roads]
        checked(not scoped, ('Road coverage changed', case, scoped))
        road_cover[case] = {'gates': binding(gates), 'matching_scope_ids': scoped}
    structure_code = ROOT / 'src/main/java/com/dynasty/blueprint/LoadedStructureRegions.java'
    result = {
        'stage': 'ARCHIVED_STRUCTURE_POSITIVE_TO_NATIVE_SCOPE_JOIN',
        'date_asia_shanghai': DATE,
        'archived_direct_callbacks': binding(observations),
        'structure_and_data': {'source': [source(structure_code, [(12, 38)]), source(ROOT / HOOKS, [(41, 52)])],
                               'tag_and_structure_data': pinned},
        'terrain_readbacks': readbacks,
        'runtime_04_battlefield_refugee_match': refugee,
        'runtime_03_04_positive_road_chunks': [list(k) for k in sorted(roads)],
        'runtime_03_04_positive_road_coverage': road_cover,
        'prior_scope_indices_reused': [binding(path) for path in EARLIER_SCOPES],
        'runtime_04_scope_dedup': {'reused_ids': sorted(new_ids & old_ids),
                                   'new_exact_chunk_overlap_ids': sorted(new_ids - old_ids),
                                   'combined_distinct_closed_scopes': len(old_ids | new_ids)},
        'boundary': [
            'Old direct placement positives have matching saved structure and biome in the two indicated QA '
            'snapshots. The same battlefield is in two tags. Treat it as a single structure, and keep independent '
            'abandoned village, graveyard or market requirements open.',
            'In the later exact battlefield chunks, recorded category false precludes local selection in eight '
            'scopes. No individual chosen position or species refusal can be inferred.',
            'The old Swindler callback positives were at a post house. Neither later native trace recorded a '
            'matching persistent chunk opportunity. Retained terrain plus coordinates identify a future sample '
            'location, without claiming observed native rejection, selected species or admission.',
        ],
        'formal_credit_added': 0, 'native_credit_added': 0, 'game_or_java_starts': 0,
    }
    body = json.dumps(result, indent=2, ensure_ascii=False) + '\n'
    if args.verify:
        checked(OUTPUT.read_text() == body, OUTPUT)
        print('Verified', OUTPUT.relative_to(ROOT))
    else:
        with OUTPUT.open('x', encoding='utf-8') as stream:
            stream.write(body)
        print('Wrote', OUTPUT.relative_to(ROOT))


if __name__ == '__main__':
    main()
