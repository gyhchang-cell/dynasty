"""Recover a separate Refugee habitat on the plains edge of the saved Music Ruin."""

import argparse
from collections import Counter
import importlib.util
from itertools import product
import json
from zipfile import ZipFile

from general_ecology_desert_caravan_swindler_boundary_20261203 import numbers, packed_members
from general_ecology_flight_footing_readback_20261202 import saved_height
from general_ecology_gap_audit_20261129 import AUDIT, MAPPED, ROOT, binding, checked, ranges
from general_ecology_oil_location_habitats_20261202 import Archive, scan_tags
from general_ecology_post_house_live_history_20261203 import vector
from general_ecology_runtime04_heightmap_reach_20261202 import column_heights
from general_ecology_runtime04_release_habitat_branches_20261202 import OUTPUT as HABITAT
from general_ecology_runtime04_six_candidate_trace_20261202 import OLD, raw_rows
from general_ecology_saved_origin_join_20261202 import NATIVE_LOGS, NBT_READER, PRIVATE, WORK
from general_fixed_ecology_references_20261129 import ARCHIVE_DIGESTS, MC, source_ranges
from general_oil_player_stat_continuity_20261203 import load


OUTPUT = AUDIT / 'general-ecology-refugee-music-ruin-plains-edge-and-scan-coverage-20261203.json'
TYPE = 'famished_refugee'
STRUCTURE = 'dynasty:music_ruin'
ORIGIN = (60, -54)
SCAN_ANCHOR = (960, 64, -848)
RUNTIME_BOX = (942, 51, -882, 994, 82, -830)
EXPANDED = tuple(x - 16 for x in RUNTIME_BOX[:3]) + tuple(x + 16 for x in RUNTIME_BOX[3:])
TAGS = ('blueprint/ghost_sites', 'secondary/ruins')


def old_music_observations():
    sessions = []
    box_hit = Counter()
    named_teleport = 0
    for row, anchor in raw_rows(OLD, {'start', 'positive_native_position', 'natural_structure_start',
                                      'native_biome_locate', 'zone_scan_finished', 'observation_teleport_fixture',
                                      'confirmed_natural_spawn'}):
        kind = row['kind']
        if kind == 'start':
            sessions.append({'server_started': anchor, 'start_tick': row['game_tick'], 'refugee_probes': [],
                             'music_ruin_reads': [], 'savanna_locates': [], 'savanna_scan_completed': []})
        elif kind == 'positive_native_position' and row['species'] == TYPE:
            sessions[-1]['refugee_probes'].append({'record': row, 'raw': anchor})
        elif kind == 'natural_structure_start' and row['id'] == STRUCTURE:
            checked(row['zone'] == 'savanna' and numbers(row['chunk']) == ORIGIN
                    and numbers(row['bbox']) == RUNTIME_BOX, row)
            sessions[-1]['music_ruin_reads'].append({'record': row, 'raw': anchor})
        elif kind == 'native_biome_locate' and row['biome'] == 'savanna':
            checked(numbers(row['found']) == SCAN_ANCHOR, row)
            sessions[-1]['savanna_locates'].append({'record': row, 'raw': anchor})
        elif kind == 'zone_scan_finished' and row['zone'] == 'savanna':
            sessions[-1]['savanna_scan_completed'].append({'record': row, 'raw': anchor})
        elif kind in {'observation_teleport_fixture', 'confirmed_natural_spawn'}:
            if kind == 'observation_teleport_fixture' and row['reason'].endswith('_savanna'):
                named_teleport += 1
            if all(lo <= v < hi + 1 for v, lo, hi in zip(vector(row['pos']), EXPANDED[:3], EXPANDED[3:], strict=True)):
                box_hit[kind] += 1
    checked(len(sessions) == 8 and not box_hit and named_teleport == 0, sessions)
    for session in sessions:
        probes = session['refugee_probes']
        music, = session['music_ruin_reads']
        locate, = session['savanna_locates']
        scan, = session['savanna_scan_completed']
        checked(len(probes) == 3 and len({r['record']['pos'] for r in probes}) == 3
                and all(r['record']['zone'] == 'battlefield'
                        and r['record']['game_tick'] + 60 == music['record']['game_tick'] for r in probes)
                and music['record']['game_tick'] == scan['record']['game_tick'] == locate['record']['game_tick'], session)
    manifest = OLD.with_name('phase8-inputs-before.json')
    observer = ROOT / 'tools/cod4/ecology-acceptance/src/EcologyLiveAcceptance.java'
    obs = binding(observer)
    raw = observer.read_bytes()
    checked(load(manifest)[obs['path']] == obs['sha256']
            and b'if(seen.size()>=3)continue;if(SpawnPlacements.checkSpawnRules' in raw, observer)
    return {
        'old_event_stream': binding(OLD), 'eight_server_process_slices': sessions,
        'code_manifest_for_eighth_slice': binding(manifest),
        'observed_sample_limit_and_scan_order': {'file': obs, 'ranges': ranges(raw, [(51, 55), (57, 61), (63, 74)])},
        'named_savanna_player_teleports': named_teleport, 'logged_activity_inside_extended_box': box_hit,
    }


def native_coverage():
    rounds = {}
    for name in ('runtime-03', 'runtime-04'):
        log = NATIVE_LOGS / name / 'native-gates/native-gates.jsonl'
        checked(log.is_file(), name)
        nearby = []
        for row, anchor in raw_rows(log, {'native_persistent_chunk_opportunity'}):
            cx, cz = row['chunk']
            if EXPANDED[0] // 16 <= cx <= EXPANDED[3] // 16 and EXPANDED[2] // 16 <= cz <= EXPANDED[5] // 16:
                nearby.append({'row': row, 'raw': anchor})
        checked(not nearby, log)
        rounds[name] = {'file': binding(log), 'matching_box_origin_or_candidate_chunk_opportunities': nearby}
    return rounds


def saved_scan_surfaces(archive, tags, adapt):
    x0, _, z0 = SCAN_ANCHOR
    counts = Counter()
    possible = []
    for dx, dz in product(range(-24, 25, 4), repeat=2):
        x, z = x0 + dx, z0 + dz
        root, _ = archive.open((x // 16, z // 16))
        checked(root['Status'] == 'minecraft:full', (x, z))
        y = saved_height(root['Heightmaps']['MOTION_BLOCKING_NO_LEAVES'], x % 16, z % 16, -64, 384)
        point = x, y, z
        biome = archive.readback_biome(point, 20261023)['saved_block_biome']
        counts[biome] += 1
        blocks = archive.readback_blocks(point)
        if biome != 'minecraft:plains' or blocks['support']['Name'] != 'minecraft:grass_block' or any(
                blocks[k]['Name'] != 'minecraft:air' for k in ('feet', 'head')):
            continue
        nearby = scan_tags(archive, point, tags, adapt)
        music, = nearby['tags']['secondary/ruins']['matching_saved_starts']
        checked(music['id'] == STRUCTURE and music['point_inside'] and not
                nearby['tags']['blueprint/ghost_sites']['any_materialized_saved_box_contains_point'], point)
        possible.append({'position': point, 'on_historical_loaded_scan_grid': True,
                         'ruins_origin_is_direct_scan_neighbor': music['is_direct_at_a_neighbor'],
                         'matching_stored_ruin_reference_chunks': music['referenced_from_saved_chunks']})
    checked(sum(counts.values()) == 169 and counts['minecraft:plains'] == 12 and len(possible) == 8, counts)
    return {'located_origin': SCAN_ANCHOR, 'archived_surface_biomes': counts,
            'plains_air_and_grass_positions_in_saved_ruin_scope': possible}


def stored_music_routes(reader, tags, adapt):
    result = {}
    grid = list(product(range(EXPANDED[0], EXPANDED[3] + 1, 4), range(EXPANDED[2], EXPANDED[5] + 1, 4)))
    for key, world in (('archived_live', WORK / 'live-run1/world'), ('later_private', PRIVATE)):
        archive = Archive(world, reader.Nbt)
        level = world / 'level.dat'
        checked(reader.read(level)['Data']['WorldGenSettings']['seed'] == 20261023, level)
        missing, samples = [], []
        maps = {}
        for x, z in grid:
            chunk = x // 16, z // 16
            opened = archive.open(chunk)
            if not opened or opened[0]['Status'] != 'minecraft:full':
                missing.append((x, z))
                continue
            root, _ = opened
            if chunk not in maps:
                maps[chunk] = column_heights(root, -64, 384)
            y = maps[chunk][x % 16, z % 16]
            checked(EXPANDED[1] <= y <= EXPANDED[4], (x, y, z))
            xyz = (x, y, z)
            biome = archive.readback_biome(xyz, 20261023)
            sample = {'position': xyz, 'biome': biome['saved_block_biome']}
            if sample['biome'] == 'minecraft:plains':
                states = archive.readback_blocks(xyz)
                outward = scan_tags(archive, xyz, tags, adapt)
                source, = outward['tags']['secondary/ruins']['matching_saved_starts']
                checked(source['id'] == STRUCTURE and source['origin_chunk'] == ORIGIN
                        and source['point_inside'] and source['inclusive_query_box'] == list(EXPANDED)
                        and not outward['tags']['blueprint/ghost_sites']['any_materialized_saved_box_contains_point']
                        and not outward['tags']['secondary/ruins']['dedup_or_budget_can_depend_on_live_iteration'],
                        (xyz, source))
                sample.update({'stored_block_states': states, 'start_in_origin_scan': source['is_direct_at_a_neighbor'],
                               'origin_refs_before_dedup': outward['tags']['secondary/ruins']['saved_reference_count_before_dedup'],
                               'origin_refs_from_saved_chunks': source['referenced_from_saved_chunks'],
                               'raw_child_plus_16_would_match': source['point_inside_if_only_16_expansion'],
                               'available_full_neighbor_packets_within_three_by_three': len(outward['full_saved_neighbors'])})
            samples.append(sample)
        root, packet = archive.open(ORIGIN)
        checked(STRUCTURE in root['structures']['starts'], ORIGIN)
        exact_scan = saved_scan_surfaces(archive, tags, adapt)
        result[key] = {'level': binding(level), 'start_packet': packet, 'grid_point_count': len(grid),
                       'unavailable_grid_xz': missing, 'available_samples': samples,
                       'old_scan_grid_saved_surface_check': exact_scan,
                       'named_terrain_packets': [{'chunk': c, 'packet': archive.decoded[c][1]}
                                                 for c in sorted(archive.decoded) if archive.decoded[c] is not None]}
    a, b = result.values()
    checked(all(a[k] == b[k] for k in ('available_samples', 'unavailable_grid_xz', 'old_scan_grid_saved_surface_check')),
            result.keys())
    counts = Counter(row['biome'] for row in a['available_samples'])
    plains = [row for row in a['available_samples'] if row['biome'] == 'minecraft:plains']
    supported = [row for row in plains if row['stored_block_states']['support']['Name'] == 'minecraft:grass_block'
                 and all(row['stored_block_states'][k]['Name'] == 'minecraft:air' for k in ('feet', 'head'))]
    checked(len(a['unavailable_grid_xz']) == 144 and len(plains) == 33 and len(supported) == 22
            and all(not row['start_in_origin_scan'] for row in supported)
            and sum(not row['raw_child_plus_16_would_match'] for row in supported) == 15, counts)
    for row in supported:
        checked(row['start_in_origin_scan'] or bool(row['origin_refs_from_saved_chunks']), row)
    return result, counts, supported


def build():
    paths = {tag: f'data/dynasty/tags/worldgen/structure/{tag}.json' for tag in TAGS}
    requests = {f'data/dynasty/worldgen/structure/{s}.json' for s in ('music_ruin', 'ruined_battlefield')}
    requests.update(paths.values())
    biome_tag = 'data/dynasty/tags/worldgen/biome/secondary/famished_refugee.json'
    spawn = 'data/dynasty/forge/biome_modifier/secondary_famished_refugee.json'
    requests.update((biome_tag, spawn))
    pack = packed_members(requests)
    pinned = {key: row['value'] for key, row in pack['members'].items()}
    tags = {tag: set(pinned[path]['values']) for tag, path in paths.items()}
    checked(tags['blueprint/ghost_sites'] == {'dynasty:ruined_battlefield'} and STRUCTURE in tags['secondary/ruins']
            and 'minecraft:plains' in pinned[biome_tag]['values'] and 'minecraft:savanna' not in pinned[biome_tag]['values']
            and pinned[spawn]['spawners']['type'] == 'dynasty:famished_refugee', pack)
    adapt = {id: pinned[f'data/dynasty/worldgen/structure/{id.split(":")[1]}.json']['terrain_adaptation']
             for id in set.union(*tags.values())}
    spec = importlib.util.spec_from_file_location('music_ruin_nbt', NBT_READER)
    reader = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(reader)
    routes, counts, supported = stored_music_routes(reader, tags, adapt)
    raw_structure = ROOT / 'src/main/java/com/dynasty/blueprint/LoadedStructureRegions.java'
    fixed = binding(MAPPED)
    checked(fixed['sha256'] == ARCHIVE_DIGESTS[MAPPED], MAPPED)
    with ZipFile(MAPPED) as archive:
        source = source_ranges(archive, {
            MC + 'world/level/levelgen/structure/StructureStart.java': [(27, 50)],
            MC + 'world/level/levelgen/structure/Structure.java': [(102, 108)],
            MC + 'world/level/NaturalSpawner.java': [(155, 168), (208, 225)],
        })
    return {
        'stage': 'refugee_music_ruin_plains_variant_and_archived_probe_limit',
        'date_asia_shanghai': '2026-12-03',
        'observed_ruin_raw_box': RUNTIME_BOX, 'ruin_callback_box': EXPANDED,
        'deployed_source': pack, 'deployed_refugee_rule_analysis': binding(HABITAT),
        'structure_indexed_reference_rule': {'file': binding(raw_structure),
                                           'spans': ranges(raw_structure.read_bytes(), [(14, 37)])},
        'fixed_native_source': {'archive': fixed, 'members': source},
        'legacy_observation_gaps': old_music_observations(), 'known_private_native_chunk_coverage': native_coverage(),
        'two_named_stored_archives': routes, 'surface_samples_by_biome': counts,
        'grass_footing_and_ruin_plains_positions': supported,
        'findings': [
            'The retained natural start is the same Music Ruin in all eight logs. Its source '
            'structure is in secondary/ruins only. Most sampled saved surface columns are '
            'Savanna, beach or ocean, but 33 sampled surface columns resolve to plains inside the '
            'inclusive deployed terrain-adjusted box. The recorded grass-supported subset has '
            'dry cells and a saved direct start or typed reference.',
            'The stored start origin can be outside the local three-by-three scan. At many plains '
            'points the positive model depends on a reference to the loaded origin, and some '
            'also depend on the native terrain adjustment before the additional 16 block extension. '
            'Terrain packets do not show whether the origin was resident at a historical attempt.',
            'All eight process slices already logged three different battlefield callback-positive '
            'positions 60 ticks before the Savanna scan. In the exactly pinned eighth slice '
            'the helper skips future callbacks for that species after three. No Savanna callback '
            'failure or native selection can be inferred from the empty direct report.',
            'The exact historical 13 by 13 XZ grid around the actual biome-locate anchor has 12 '
            'plains surface columns in both saves. Eight have air feet/head, grass support and a '
            'matching saved Music Ruin box. These are eligible for geometry inspection at the '
            'scan height but cannot be identified as historical callback attempts.',
            'None of the retained native opportunity events for the private sessions is in the '
            'Music Ruin envelope. The old archive has structure scan reads but no named observation '
            'teleport or native join inside the checked box. The grass positions are prospective '
            'static controls with no admitted Refugee.',
        ],
        'native_counts': {'births': '24/30', 'pickup': '9/10'},
        'native_or_formal_credit_added': 0, 'game_or_java_started': False,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--verify', action='store_true')
    args = parser.parse_args()
    content = json.dumps(build(), indent=2, ensure_ascii=False) + '\n'
    if args.verify:
        checked(OUTPUT.read_text() == content, OUTPUT)
    else:
        with OUTPUT.open('x', encoding='utf-8') as stream:
            stream.write(content)
    print(OUTPUT.relative_to(ROOT))


if __name__ == '__main__':
    main()
