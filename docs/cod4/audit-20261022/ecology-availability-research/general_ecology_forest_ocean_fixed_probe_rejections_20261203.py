"""Link old direct callback returns to saved blockers for three missing species."""

import argparse
from collections import Counter, defaultdict
import importlib.util
import json
from zipfile import ZipFile

from general_ecology_gap_audit_20261129 import AUDIT, MAPPED, ROOT, binding, checked, ranges
from general_ecology_oil_location_habitats_20261202 import Archive
from general_ecology_runtime04_registry_and_tags_20261202 import OUTPUT as REGISTRY
from general_ecology_runtime04_release_habitat_branches_20261202 import OUTPUT as HABITAT
from general_ecology_runtime04_six_candidate_trace_20261202 import OUTPUT as TRACE
from general_ecology_saved_origin_join_20261202 import ACCEPTANCE, NBT_READER, WORK
from general_fixed_ecology_references_20261129 import ARCHIVE_DIGESTS, FORGE, MC, source_ranges
from general_oil_player_stat_continuity_20261203 import load


OUTPUT = AUDIT / 'general-ecology-forest-ocean-three-species-fixed-probe-rejections-20261203.json'
REGIONS = {'minecraft:forest': ('herb_picker', 'jingwei_bird'), 'minecraft:cold_ocean': ('snail_maiden',)}
SOLIDS = {'andesite', 'birch_leaves', 'birch_log', 'deepslate', 'diorite', 'dirt', 'granite',
          'grass_block', 'gravel', 'oak_leaves', 'oak_log', 'stone', 'tuff'}
EMPTY_SHAPE = {'air', 'water'}
FOREST = REGIONS['minecraft:forest']
ALL_TARGETS = FOREST + ('snail_maiden',)
BODY_REACHES_HEAD_CELL = {'herb_picker', 'snail_maiden'}


def placement_readback(species, state):
    support, feet, head = (state[k]['Name'].removeprefix('minecraft:') for k in ('support', 'feet', 'head'))
    checked(feet in SOLIDS | EMPTY_SHAPE and head in SOLIDS | EMPTY_SHAPE, state)
    body_blockers = ['feet'] if feet in SOLIDS else []
    if species in BODY_REACHES_HEAD_CELL and head in SOLIDS:
        body_blockers.append('head')
    callback_blockers = ['body_full_cube'] if body_blockers else []
    if species == 'snail_maiden' and feet != 'water':
        callback_blockers.append('no_water_at_feet')
    if species in FOREST and feet == 'water':
        callback_blockers.append('water_at_dry_feet')
    if species == 'herb_picker' and support in EMPTY_SHAPE:
        callback_blockers.append('no_sturdy_up_face')
    native_ground = []
    if species == 'herb_picker':
        if support in EMPTY_SHAPE:
            native_ground.append('support_cell')
        if feet != 'air':
            native_ground.append('feet_cell')
        if head != 'air':
            native_ground.append('head_cell')
    return {'saved_body_collision_cells': body_blockers,
            'sufficient_callback_rejection_tests_in_native_source_order': callback_blockers,
            'sufficient_native_placement_type_rejection_tests_before_callback': native_ground}


def archived_samples(reader):
    projections, indexes, region_files, original_runs, counts, brightness = {}, {}, {}, {}, {}, {}
    for run in ('normal-run1', 'normal-run2'):
        data_path = ACCEPTANCE / f'{run}-observations.json'
        log = ACCEPTANCE / f'{run}.log'
        archive = Archive(WORK / run / 'world', reader.Nbt)
        data = load(data_path)
        level = archive.world / 'level.dat'
        checked(b'ECOLOGY_NATIVE_FINISHED NATIVE_BOUNDED_CHECK_COMPLETED' in log.read_bytes()
                and reader.read(level)['Data']['WorldGenSettings']['seed'] == data['seed'] == 20261023, run)
        use_counts = defaultdict(Counter)
        use_lights = defaultdict(lambda: defaultdict(set))
        positions = {}
        indexes[run] = {}
        for index, row in enumerate(data['observations']):
            if row['kind'] != 'normal_world_position' or row['biome'] not in REGIONS:
                continue
            xyz = tuple(map(int, row['pos'].split(', ')))
            checked(row['purpose'] == 'fixed_sample' and xyz not in positions
                    and row['day_time'] == 0 and not row['night'], row)
            read = archive.readback_blocks(xyz)
            checked(all(read.values()), (run, xyz))
            species_rows = {}
            for species in REGIONS[row['biome']]:
                matched_tag = species in row['biome_tag_members']
                direct_pass = species in row['native_placement_callback_pass']
                result = placement_readback(species, read)
                first = next(iter(result['sufficient_callback_rejection_tests_in_native_source_order']), None)
                use_counts[species][first or 'no_modeled_local_blocker'] += 1
                use_lights[species][str(direct_pass)].add(row['raw_brightness'])
                checked(matched_tag and (first is None) == direct_pass, (run, xyz, species, result))
                species_rows[species] = {'recorded_direct_callback_pass': direct_pass, **result}
            indexes[run][xyz] = index
            positions[xyz] = {'position': xyz, 'biome': row['biome'],
                              'raw_brightness_recorded': row['raw_brightness'],
                              'sky_visible_recorded': row['sky_visible'], 'observed_surface_y': row['surface_y'],
                              'block_states': read, 'by_species': species_rows}
        checked(len(positions) == 180 and Counter(row['biome'] for row in positions.values()) ==
                {'minecraft:forest': 90, 'minecraft:cold_ocean': 90}, run)
        counts[run] = use_counts
        brightness[run] = {species: {result: sorted(values) for result, values in result_use.items()}
                           for species, result_use in use_lights.items()}
        original_runs[run] = {'data': binding(data_path), 'log': binding(log), 'world': binding(level)}
        projections[run] = positions
        region_files[run] = [{'chunk': key, 'packet': archive.open(key)[1]} for key in sorted(archive.decoded)]
    checked(projections['normal-run1'] == projections['normal-run2']
            and counts['normal-run1'] == counts['normal-run2']
            and brightness['normal-run1'] == brightness['normal-run2'], 'replication')
    joined = [{**row, 'direct_sample_index_by_run_zero_based': {run: per_run[pos] for run, per_run in indexes.items()}}
              for pos, row in projections['normal-run2'].items()]
    return original_runs, region_files, joined, counts['normal-run2'], brightness['normal-run2']


def build():
    spec = importlib.util.spec_from_file_location('forest_ocean_fixed_nbt', NBT_READER)
    nbt = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(nbt)
    samples, region_files, positions, counts, brightness = archived_samples(nbt)
    proof = ACCEPTANCE / 'normal-run2-receipt.json'
    verdict = load(proof)
    frozen = ACCEPTANCE / 'frozen-source-sha256.json'
    scanner = ROOT / 'tools/cod4/ecology-acceptance/src/NaturalEcologyAcceptance.java'
    scanner_pin = binding(scanner)
    historical_scanner = verdict['inputs_sha256'][scanner_pin['path']]
    historical_report = ACCEPTANCE / 'normal-run2-historical-report.txt'
    raw_log = (ACCEPTANCE / 'normal-run2.log').read_bytes()
    statement = scanner.read_bytes().splitlines()[76].strip()
    compile_excerpt = raw_log.splitlines()
    checked(verdict['native_finished'] and verdict['frozen_source_verified'] and verdict['inputs_unchanged']
            and verdict['log_sha256'] == samples['normal-run2']['log']['sha256']
            and b'/NaturalEcologyAcceptance.java:77:' in compile_excerpt[23]
            and b'SpawnPlacements.checkSpawnRules' in statement and b'MobSpawnType.NATURAL' in statement
            and statement == compile_excerpt[24].strip()
            and '8100次SpawnPlacements NATURAL检查' in historical_report.read_text()
            and verdict['inputs_sha256'][str(frozen.relative_to(ROOT))] == binding(frozen)['sha256'], proof)
    registry, trace, compiled = load(REGISTRY), load(TRACE), load(HABITAT)
    deployed = {}
    for species in ALL_TARGETS:
        row = trace['per_species'][species]
        tag = f'data/dynasty/tags/worldgen/biome/secondary/{species}.json'
        modifier = f'data/dynasty/forge/biome_modifier/secondary_{species}.json'
        checked(row['category'] == 'CREATURE'
                and row['placement_type'] == ('ON_GROUND' if species == 'herb_picker' else 'NO_RESTRICTIONS')
                and row['native_species_selected_record'] is None
                and row['native_species_specific_rejection_record'] is None
                and row['matching_native_target_join_with_later_presence'] == 0, species)
        w, h = row['private_jar_registration']['body_width_and_height']
        checked(0 < w < 1 and 0 < h < 2 and (h > 1) == (species in BODY_REACHES_HEAD_CELL), (species, w, h))
        deployed[species] = {'target_registration': row['private_jar_registration'],
                             'placement_type': row['placement_type'],
                             'tag_and_modifier': {key: registry['tag_and_modifier_resources'][key]
                                                  for key in (tag, modifier)},
                             'deployed_compiled_rule': compiled['actual_compiled_species_routes'][species]}
    native = binding(MAPPED)
    checked(native['sha256'] == ARCHIVE_DIGESTS[MAPPED], MAPPED)
    with ZipFile(MAPPED) as archive:
        spans = source_ranges(archive, {
            MC + 'world/level/NaturalSpawner.java': [(208, 225), (284, 326)],
            MC + 'world/level/CollisionGetter.java': [(46, 60)],
            MC + 'world/level/block/state/BlockBehaviour.java': [(323, 331), (675, 685), (1001, 1006), (1076, 1085)],
            MC + 'world/level/block/Blocks.java': [(45, 55), (77, 87), (93, 95), (129, 131),
                                                 (1040, 1040), (1107, 1107), (1171, 1175), (1201, 1203)],
            MC + 'world/level/block/LeavesBlock.java': [(33, 40)],
            FORGE + 'common/extensions/IForgeBlockState.java': [(156, 159)],
            FORGE + 'common/extensions/IForgeBlock.java': [(245, 248)],
        })
    return {
        'stage': 'three_species_two_equal_archived_direct_callback_probe_sets',
        'date_asia_shanghai': '2026-12-03',
        'fixed_run_receipt': binding(proof), 'frozen_manifest': binding(frozen),
        'retained_harness_comparison': {'current_file': scanner_pin,
                                        'current_source_ranges': ranges(scanner.read_bytes(), [(65, 81)]),
                                        'historical_run_scanner_sha256': historical_scanner,
                                        'match': scanner_pin['sha256'] == historical_scanner,
                                        'matched_line_in_pinned_historical_compiler_output': ranges(raw_log, [(24, 25)]),
                                        'historical_method_report': binding(historical_report)},
        'two_retained_input_worlds': samples, 'targeted_terrain_packets': region_files,
        'three_species_private_deployment': {'registry': binding(REGISTRY), 'trace': binding(TRACE),
                                             'bytecode_readback': binding(HABITAT), 'species': deployed},
        'fixed_mapped_source': {'archive': native, 'spans': spans},
        'distinct_samples': positions, 'fixed_rule_geometry_counts': counts,
        'recorded_brightness_values_by_direct_callback_return': brightness,
        'limits': [
            'The harness called the named type predicate directly. The runtime NaturalSpawner first '
            'chooses a row and tests the registered ground rules before it calls that predicate. '
            'For the two NO_RESTRICTIONS registrations, the placement type accepts before the callback.',
            'The historical run report and exact compiler excerpt show a direct SpawnPlacements check. '
            'The historical line matches the retained scanner call. The whole scanner hash changed '
            'after the historical run, so other retained statements are only comparison context.',
            'A full cube in an intersecting body cell suffices to block the compiled body. The short '
            'Jingwei body intersects only the feet cell at the proposed integer Y. '
            'Leaf noOcclusion and empty support shape do not disable leaf collision. Water/air '
            'footing and the snail water-at-feet rule reproduce other observed negative classes. '
            'Atmospheric raw brightness differs from the native ground support block light emission.',
            'The first applicable modeled reason is conditional on earlier live checks passing. '
            'These archived callback summaries have no branch trace and no native draw. '
            'Block geometry plus a repeated false result cannot identify the actual first live rejection.',
        ],
        'native_counts': {'births': '24/30', 'original_uuid_pickups': '9/10'},
        'formal_or_native_credit_added': 0,
        'game_or_java_started': False,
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
