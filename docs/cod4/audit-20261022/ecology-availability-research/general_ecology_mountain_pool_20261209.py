"""Reconcile the sealed mountain biome pool with the recorded sampling scope."""

import argparse
from collections import Counter
from hashlib import sha256
import json
from zipfile import ZipFile

from general_ecology_gap_audit_20261129 import AUDIT, MAPPED, ROOT, binding, checked, ranges
from general_ecology_private_jar_birth_inputs_20261202 import JAR_RELATIVE, LAUNCH, PRIVATE
from general_ecology_private_jar_birth_inputs_20261202 import OUTPUT as PACK_REVIEW
from general_ecology_runtime04_six_candidate_trace_20261202 import ACCEPTANCE, OLD, RAW_BIRTHS, raw_rows
from general_fixed_ecology_references_20261129 import ARCHIVE_DIGESTS, BASE_DATA, MC, source_ranges
from general_oil_player_stat_continuity_20261203 import load


OUTPUT = AUDIT / 'general-ecology-herb-picker-mountain-pool-and-observation-scope-20261209.json'
TARGET = 'herb_picker'
RELATED = {'famished_refugee', 'night_watchman', 'swindler', TARGET, 'jingwei_bird'}
MOUNTAIN_TAG = 'data/minecraft/tags/worldgen/biome/is_mountain.json'


def resource(archive, member):
    body = archive.read(member)
    return {'member': member, 'sha256': sha256(body).hexdigest(), 'decoded': json.loads(body)}


def frozen_pool():
    native, private = binding(BASE_DATA), binding(PRIVATE / JAR_RELATIVE)
    checked(native['sha256'] == ARCHIVE_DIGESTS[BASE_DATA], BASE_DATA)
    checked(private['sha256'] == load(LAUNCH)['final_private_files_sha256'][JAR_RELATIVE], LAUNCH)
    checked(load(PACK_REVIEW)['exact_private_jar'] == private, PACK_REVIEW)
    path = 'data/dynasty/'
    with ZipFile(PRIVATE / JAR_RELATIVE) as jar:
        modifier = resource(jar, path + 'forge/biome_modifier/secondary_herb_picker.json')
        tag = resource(jar, path + 'tags/worldgen/biome/secondary/herb_picker.json')
    checked(tag['decoded'] == {'replace': False, 'values': ['#minecraft:is_forest', '#minecraft:is_mountain']}, tag)
    checked(modifier['decoded'] == {'type': 'forge:add_spawns', 'biomes': '#dynasty:secondary/herb_picker',
                                    'spawners': {'type': 'dynasty:herb_picker', 'weight': 1,
                                                 'minCount': 1, 'maxCount': 1}}, modifier)
    pool = {}
    with ZipFile(BASE_DATA) as archive:
        mountain = resource(archive, MOUNTAIN_TAG)
        biomes = set(mountain['decoded']['values'])
        checked(biomes == {f'minecraft:{n}' for n in ('cherry_grove', 'frozen_peaks', 'jagged_peaks',
                                                     'meadow', 'snowy_slopes', 'stony_peaks')}, mountain)
        for biome in sorted(biomes):
            item = resource(archive, f'data/minecraft/worldgen/biome/{biome.split(":")[1]}.json')
            pool[biome] = {'member': item['member'], 'sha256': item['sha256'],
                           'base_creature_entries': item['decoded']['spawners']['creature']}
    checked(not pool['minecraft:stony_peaks']['base_creature_entries'], pool['minecraft:stony_peaks'])
    return pool, {'native_data_archive': native, 'private_release_jar': private, 'private_manifest': binding(LAUNCH),
                  'prior_private_registration_review': binding(PACK_REVIEW),
                  'base_mountain_tag': mountain, 'private_herb_picker_tag': tag, 'private_modifier': modifier}


def registered_mount_entries(biomes):
    snapshots = []
    for name in ('normal-run1-observations.json', 'normal-run2-observations.json'):
        source = ACCEPTANCE / name
        by_biome = {biome: {} for biome in biomes}
        kinds = Counter()
        for i, row in enumerate(load(source)['observations']):
            kinds[row['kind']] += 1
            if row['kind'] != 'registered_species' or row['category'] != 'creature':
                continue
            for value in row['biomes']:
                if value['biome'] in by_biome:
                    entries = value['native_spawn_entries']
                    checked(entries == [{'weight': 1, 'min': 1, 'max': 1}], value)
                    by_biome[value['biome']][row['id']] = {'row_index_zero_based': i, 'entries': entries}
        checked(kinds['registered_species'] == 30 and all(set(values) == RELATED for values in by_biome.values()),
                (source, by_biome))
        snapshots.append({'file': binding(source), 'reported_kinds': kinds, 'entry_rows': by_biome})
    checked(snapshots[0]['entry_rows'] == snapshots[1]['entry_rows'], snapshots)
    return snapshots


def observed_coverage(biomes):
    history = OLD.parent
    frozen = history / 'phase8-inputs-before.json'
    observer = ROOT / 'tools/cod4/ecology-acceptance/src/EcologyLiveAcceptance.java'
    observer_pin = binding(observer)
    checked(load(frozen)[observer_pin['path']] == observer_pin['sha256'], observer)
    birth_table = load(RAW_BIRTHS)
    old = binding(OLD)
    checked((birth_table['original_denominator'], birth_table['actual_fresh_birth_species'],
             birth_table['events_sha256']) == (30, 24, old['sha256']), RAW_BIRTHS)
    target, = (row for row in birth_table['rows'] if row['species'] == TARGET)
    checked(target['status'] == 'PENDING_NO_BIRTH' and target['fresh_birth_count'] == 0, target)
    kinds = {'confirmed_natural_spawn', 'positive_native_position', 'native_biome_locate', 'zone_scan_finished'}
    counters = {'locates': Counter(), 'completed_scan_zones': Counter(), 'natural_joins': Counter(),
                'positive_positions': Counter()}
    target_positions = []
    for row, anchor in raw_rows(OLD, kinds):
        kind = row['kind']
        if kind == 'confirmed_natural_spawn':
            counters['natural_joins'][row['biome']] += 1
            checked(row['species'] != f'dynasty:{TARGET}', anchor)
        elif kind == 'positive_native_position':
            counters['positive_positions'][row['biome']] += 1
            if row['species'] == TARGET:
                target_positions.append({'event': row, 'raw': anchor})
        elif kind == 'native_biome_locate':
            counters['locates'][f'minecraft:{row["biome"]}'] += 1
        else:
            counters['completed_scan_zones'][row['zone']] += 1
    checked(len(target_positions) == 24 and all(row['event']['biome'] == 'minecraft:forest'
                                               for row in target_positions), target_positions)
    unique_targets = {row['event']['pos'] for row in target_positions}
    target_ticks = {row['event']['game_tick'] for row in target_positions}
    checked(len(unique_targets) == 3 and len(target_ticks) == 8, (unique_targets, target_ticks))
    checked(all(not (biomes & counter.keys()) for key, counter in counters.items()
                if key != 'completed_scan_zones'), counters)
    return {'raw_server_event_stream': old, 'original_birth_table': binding(RAW_BIRTHS), 'counters': counters,
            'old_harness_pin': binding(frozen), 'old_harness_source': observer_pin,
            'scope_and_observation_source': ranges(observer.read_bytes(), [(49, 76), (82, 87)]),
            'distinct_forest_herb_picker_test_positions': sorted(unique_targets),
            'forest_herb_picker_probe_ticks': sorted(target_ticks),
            'forest_herb_picker_test_positions': target_positions, 'birth_status_original': target}


def build():
    pool, roots = frozen_pool()
    checked(binding(MAPPED)['sha256'] == ARCHIVE_DIGESTS[MAPPED], MAPPED)
    with ZipFile(MAPPED) as archive:
        positions = source_ranges(archive, {MC + 'world/level/NaturalSpawner.java': [(167, 184), (208, 225),
                                                                                 (275, 282), (298, 328)]})
    return {
        'stage': 'herb_picker_has_registered_mountain_rows_without_a_native_mountain_witness',
        'source_bindings': roots, 'base_mountain_creature_pools': pool,
        'two_separate_registry_probes': registered_mount_entries(pool),
        'old_world_coverage': observed_coverage(set(pool)), 'native_selection_source': positions,
        'findings': [
            'The exact later private release admits the forest and mountain tags. The base mountain tag expands '
            'to six biomes. Both direct registry probes show the named weight-1 row in all six, alongside four '
            'other observed Dynasty secondary CREATURE rows per biome. The vanilla stony-peaks list is empty '
            'before modifiers. This is not a complete runtime probability table.',
            'The old natural run has no mountain-specific biome locate and no logged positive placement or natural '
            'join in any of the six mountain biomes. Its 24 herb-picker placement positives repeat three forest '
            'positions over eight ticks. '
            'A successful predicate probe carries neither the chosen SpawnerData nor a committed new entity.',
            'The mounted resource paths and observed separate registry entries rule out an absent declared row '
            'in those inputs. They do not resolve the presence, selection, or first authored refusal of any actual '
            'herb-picker attempt in the unobserved mountain window. Keep the old pending result.',
        ],
        'new_natural_births': 0, 'new_native_pickup_or_formal_credit': 0, 'game_or_java_started': False,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--verify', action='store_true')
    args = parser.parse_args()
    text = json.dumps(build(), ensure_ascii=False, indent=2) + '\n'
    if args.verify:
        checked(OUTPUT.read_text() == text, OUTPUT)
    else:
        with OUTPUT.open('x', encoding='utf-8') as stream:
            stream.write(text)
    print(OUTPUT.relative_to(ROOT))


if __name__ == '__main__':
    main()
