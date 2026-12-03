"""Separate missing structure habitats from missing biome rows at archived forest samples."""

import argparse
from collections import Counter
from hashlib import sha256
import importlib.util
import json
from zipfile import ZipFile

from general_ecology_gap_audit_20261129 import AUDIT, MAPPED, ROOT, binding, checked
from general_ecology_oil_location_habitats_20261202 import Archive, scan_tags
from general_ecology_post_house_live_history_20261203 import OLD_TABLE
from general_ecology_private_jar_birth_inputs_20261202 import OUTPUT as RELEASE
from general_ecology_refugee_plains_selection_20261203 import OUTPUT as LITERAL_TABLES
from general_ecology_runtime04_registry_and_tags_20261202 import OUTPUT as REGISTRY
from general_ecology_runtime04_release_habitat_branches_20261202 import switch_decoder
from general_ecology_runtime04_six_candidate_trace_20261202 import TAGS, read_packed_structure_inputs
from general_ecology_runtime04_structure_spawn_table_20261203 import scan
from general_ecology_saved_origin_join_20261202 import NBT_READER, PRIVATE, SIX, WORK
from general_fixed_ecology_references_20261129 import ARCHIVE_DIGESTS, BASE_DATA, FORGE_UNIVERSAL, MC, source_ranges
from general_oil_player_stat_continuity_20261203 import load


OUTPUT = AUDIT / 'general-ecology-forest-spawn-table-versus-missing-structure-20261203.json'
FOREST = 'minecraft:forest'
WORLDS = {'direct_harness_snapshot': WORK / 'normal-run2/world', 'later_private_snapshot': PRIVATE}
TARGETS = {id_.partition(':')[2] for id_ in SIX}
MUSIC_ORIGIN = (35, -33)
MUSIC_BOUNDS = [554, 63, -534, 582, 70, -506]
MUSIC_PAD = 28


def structure_inputs():
    pack = load(RELEASE)
    tags, adaptation = read_packed_structure_inputs(pack)
    tag_keys = {f'data/dynasty/tags/worldgen/structure/{tag}.json' for tag in tags}
    registry = load(REGISTRY)
    checked(registry['world_datapacks_in_launch_manifest'] == 0, REGISTRY)
    base = [binding(path) for path in (BASE_DATA, FORGE_UNIVERSAL)]
    checked(all(p['sha256'] == ARCHIVE_DIGESTS[path] for p, path in zip(base, (BASE_DATA, FORGE_UNIVERSAL))), base)
    matches, state = {}, Counter()
    for pin in [*registry['exact_outer_private_jars'], *base]:
        jar = ROOT / pin['path']
        checked(binding(jar) == pin, jar)
        with ZipFile(jar) as archive:
            scan(archive, (jar.name,), tag_keys, matches, state)
    checked(set(matches) == tag_keys and state['nested_archives'] == 54, matches.keys())
    for tag, ids in tags.items():
        entry, = matches[f'data/dynasty/tags/worldgen/structure/{tag}.json']
        checked(set(entry['value']['values']) == ids, entry)
    details = {'private_inventory': binding(REGISTRY), 'sealed_dynasty_jar': pack['exact_private_jar'],
               'fixed_tag_resources': matches, 'tags_queried_by_species': TAGS,
               'music_ruin_native_padding_rule': ruin_padding(pack, adaptation)}
    return tags, adaptation, details


def ruin_padding(pack, adaptation):
    index = binding(MAPPED)
    checked(index['sha256'] == ARCHIVE_DIGESTS[MAPPED] and adaptation['dynasty:music_ruin'] == 'beard_thin', index)
    classes = []
    owner = 'com/dynasty/puzzle/PuzzleRuinStructures'
    with ZipFile(ROOT / pack['exact_private_jar']['path']) as archive:
        for child, parent in ((owner + '$Bell', owner + '$Ruin'),
                              (owner + '$Ruin', 'net/minecraft/world/level/levelgen/structure/Structure')):
            raw = archive.read(child + '.class')
            checked(b'm_226569_' not in raw and switch_decoder()(raw, set())['parent'] == parent, child)
            classes.append({'member': child + '.class', 'parent': parent, 'sha256': sha256(raw).hexdigest()})
    with ZipFile(MAPPED) as archive:
        native = source_ranges(archive, {
            MC + 'world/level/levelgen/structure/Structure.java': [(80, 82)],
            MC + 'world/level/levelgen/structure/StructureStart.java': [(71, 78)],
        })
    return {'terrain_adaptation': 'beard_thin', 'terrain_padding': 12, 'dynasty_habitat_radius': 16,
            'structure_implementation_classes_without_padding_override': classes,
            'pinned_native_source_archive': index, 'native_padding_call_sites': native}


def observations():
    rows = load(OLD_TABLE)['observations']
    entries = {}
    for i, record in enumerate(rows):
        if record['kind'] != 'registered_species' or record['id'] not in TARGETS:
            continue
        forest = [b for b in record['biomes'] if b['biome'] == FOREST]
        checked(record['category'] == 'creature' and len(forest) <= 1, record)
        if forest:
            checked(forest[0]['native_spawn_entries'] == [{'weight': 1, 'min': 1, 'max': 1}], forest)
        entries[record['id']] = {'archive_observation_index': i, 'recorded_forest_memberships': forest}
    expected = TARGETS - {'snail_maiden'}
    checked(entries.keys() == TARGETS
            and {name for name, entry in entries.items() if entry['recorded_forest_memberships']} == expected, entries)
    new_rows = load(LITERAL_TABLES)['complete_literal_data_creature_inputs']['biome_data_and_literal_rows'][FOREST]
    included = {r['type'].partition(':')[2] for r in new_rows['literal_dynasty_creature_rows']}
    checked(included & TARGETS == expected, new_rows)
    forest = [(i, r) for i, r in enumerate(rows) if r['kind'] == 'normal_world_position' and r['biome'] == FOREST]
    checked(len(forest) == 90 and all(set(r['biome_tag_members']) & TARGETS == expected for _, r in forest), forest)
    return entries, forest


def saved_witnesses(samples, tags, adaptation):
    spec = importlib.util.spec_from_file_location('forest_structure_nbt', NBT_READER)
    nbt = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(nbt)
    archives = {name: Archive(world, nbt.Nbt) for name, world in WORLDS.items()}
    counts = Counter()
    complete = []
    music_origin_packets = {}
    for i, row in samples:
        coords = tuple(map(int, row['pos'].split(', ')))
        scans = {name: scan_tags(archive, coords, tags, adaptation) for name, archive in archives.items()}
        coverage = tuple(len(snapshot['full_saved_neighbors']) for snapshot in scans.values())
        counts[coverage] += 1
        if coverage != (9, 9):
            continue
        saved = {}
        for name, archive in archives.items():
            records = scans[name]['tags']
            tagged = {tag: values['matching_saved_starts'] for tag, values in records.items()
                      if values['saved_reference_count_before_dedup'] or values['matching_saved_starts']}
            if tagged:
                checked(tagged == {'secondary/ruins': [{'id': 'dynasty:music_ruin', 'origin_chunk': MUSIC_ORIGIN,
                                                       'has_full_saved_start': False}]}
                        and records['secondary/ruins']['saved_reference_count_before_dedup'] == 3, tagged)
                if name not in music_origin_packets:
                    data, packet = archive.open(MUSIC_ORIGIN)
                    built = data['structures']['starts']['dynasty:music_ruin']
                    checked(data['Status'] == 'minecraft:carvers' and [p['BB'] for p in built['Children']] ==
                            [MUSIC_BOUNDS], packet)
                    music_origin_packets[name] = {
                        'packet': packet, 'status': data['Status'], 'actual_serialized_piece_bbox': MUSIC_BOUNDS,
                        'query_min_x_with_terrain_and_habitat_padding': MUSIC_BOUNDS[0] - MUSIC_PAD,
                    }
                checked(coords[0] < MUSIC_BOUNDS[0] - MUSIC_PAD, (coords, music_origin_packets))
            read = archive.readback_biome(coords, 20261023)
            checked(read['saved_block_biome'] == row['biome'], (coords, name, read))
            saved[name] = {
                'full_saved_neighbor_chunks': scans[name]['full_saved_neighbors'],
                'seen_structure_keys': scans[name]['all_stored_structure_keys_in_full_neighbors'],
                'biome_quart': read['chosen_noise_quart'],
                'any_tagged_reference': bool(tagged),
            }
        direct = sorted(set(row['native_placement_callback_pass']) & TARGETS)
        checked(set(direct) <= {'herb_picker', 'jingwei_bird'}, (coords, row))
        complete.append({'old_observation_index': i, 'xyz': coords, 'night': row['night'],
                         'direct_six_species_passes': direct, 'archives': saved})
    checked(len(complete) == 65 and counts == {(9, 9): 65, (6, 6): 20, (4, 4): 5}, counts)
    found_music = [row for row in complete if row['archives']['later_private_snapshot']['any_tagged_reference']]
    checked(len(found_music) == 20 and all(len({t['any_tagged_reference'] for t in row['archives'].values()}) == 1
                                          for row in complete), found_music)
    return {
        'world_snapshots': {name: {'level': binding(world / 'level.dat'),
                                   'archive_regions_read': [binding(p) for p in sorted(archives[name].paths)]}
                            for name, world in WORLDS.items()},
        'sample_count_by_saved_full_chunk_coverage': [{'full_counts': key, 'samples': n}
                                                       for key, n in sorted(counts.items())],
        'complete_no_qualifying_structure_points': complete,
        'referenced_partial_music_ruin_outside_query_bounds': music_origin_packets,
        'no_relevant_reference_count': len(complete) - len(found_music),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--verify', action='store_true')
    args = parser.parse_args()
    tags, adaptation, details = structure_inputs()
    older, samples = observations()
    result = {
        'stage': 'FOREST_POINTS_DISTINGUISH_DECLARED_BIOME_ROWS_AND_ABSENT_STRUCTURE_HABITAT',
        'date_asia_shanghai': '2026-12-03',
        'older_table_and_sample_source': binding(OLD_TABLE), 'old_effective_forest_entries': older,
        'sealed_literal_forest_table_source': binding(LITERAL_TABLES), 'structure_input_details': details,
        'cross_snapshot_comparison': saved_witnesses(samples, tags, adaptation),
        'findings': [
            'The old effective forest biome CREATURE table and later pinned standard declarations list '
            'Famished Refugee, Night Watchman, Swindler, Herb Picker and Jingwei, each with weight one. '
            'The old scan records only biomes with the target tag and omitted forest for the Snail Maiden. '
            'The later pinned standard declarations place no Snail Maiden row in the forest table.',
            'At 65 distinct forest positions all nine chunks scanned by the structure predicate were '
            'present as full chunks in both archives. Forty-five have no tagged start or reference. The '
            'remaining 20 only reference a music-ruin CARVERS origin. Its saved piece starts at X=554, '
            'and even the expanded bound starts at X=526. The two sampled X values there are 512 and 516. '
            'The recorded direct calls took place by day. These stored scenes lack a qualifying tagged '
            'structure for the refugee, watchman and swindler despite their forest entries. Twenty-five '
            'points have incomplete saved neighborhoods.',
            'The archive data cannot show what was selected at a live attempt or reconstruct earlier '
            'runtime listeners. Do not count the old callback outcomes as native selection or measure '
            'per-attempt failure rates from these samples.',
        ],
        'formal_credit_added': 0, 'native_spawn_credit_added': 0, 'game_or_java_starts': 0,
    }
    encoded = json.dumps(result, ensure_ascii=False, indent=2) + '\n'
    if args.verify:
        checked(OUTPUT.read_text() == encoded, OUTPUT)
    else:
        with OUTPUT.open('x', encoding='utf-8') as handle:
            handle.write(encoded)
    print('verified 45 forest locations without tagged references and 20 outside the only referenced ruin')


if __name__ == '__main__':
    main()
