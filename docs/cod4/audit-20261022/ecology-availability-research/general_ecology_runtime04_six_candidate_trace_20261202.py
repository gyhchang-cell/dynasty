"""Join the original six pending species to the verified runtime-04 inputs and raw trace."""

import argparse
from collections import Counter, defaultdict
import importlib.util
from itertools import product
import json
from math import floor
from zipfile import ZipFile

from general_ecology_gap_audit_20261129 import AUDIT, ROOT, binding, checked
from general_ecology_observed_phase_boundaries_20261202 import DATE, load
from general_ecology_oil_location_habitats_20261202 import Archive, scan_tags
from general_ecology_private_jar_birth_inputs_20261202 import LAUNCH, OUTPUT as JAR_RECEIPT
from general_ecology_river_water_scope_20261202 import wet_components
from general_ecology_saved_origin_join_20261202 import (
    ACCEPTANCE, NATIVE_LOGS, NBT_READER, PRIVATE, SIX, WORK, actual_spawner_stack,
)
from general_oil_historical_field_join_20261129 import record


OUTPUT = AUDIT / 'general-ecology-runtime04-six-birth-candidate-trace-20261202.json'
RAW_BIRTHS = ACCEPTANCE / 'static-natural-birth-species.json'
OLD = ACCEPTANCE / 'live-run1/events.jsonl'
PREPARED = NATIVE_LOGS / 'session-inputs.json'
RUNTIME = NATIVE_LOGS / 'runtime-04'
TAGS = {
    'famished_refugee': ('blueprint/ghost_sites', 'secondary/ruins'),
    'night_watchman': ('ecology/roads', 'blueprint/military_sites'),
    'swindler': ('ecology/roads',),
}


def raw_rows(path, kinds):
    tokens = [json.dumps(label).encode() for label in kinds]
    offset = 0
    with path.open('rb') as stream:
        for n, line in enumerate(stream, 1):
            if any(token in line for token in tokens):
                row = json.loads(line)
                if row['kind'] in kinds:
                    yield row, record(n, offset, line)
            offset += len(line)


def old_rows(pending, observed):
    rows = {name: {} for name in sorted(pending)}
    counts = Counter()
    for row, anchor in raw_rows(OLD, {'positive_native_position', 'confirmed_natural_spawn'}):
        name = row.get('species', '').split(':')[-1]
        if name not in pending:
            continue
        checked(row['kind'] == 'positive_native_position', ('Unexpected target birth record', anchor))
        pos = tuple(map(int, row['pos'].split(', ')))
        counts[name] += 1
        rows[name].setdefault(pos, {**row, 'raw': anchor})
    checked(all(len(values) == 3 for values in rows.values()), rows)
    checked(counts == observed, counts)
    return rows, counts


def read_packed_structure_inputs(pack):
    tags = {}
    adaptation = {}
    with ZipFile(ROOT / pack['exact_private_jar']['path']) as archive:
        for key in sorted({tag for values in TAGS.values() for tag in values}):
            path = f'data/dynasty/tags/worldgen/structure/{key}.json'
            tags[key] = set(json.loads(archive.read(path))['values'])
        for name in sorted(set().union(*tags.values())):
            checked(name.startswith('dynasty:'), name)
            path = f'data/dynasty/worldgen/structure/{name.split(":")[1]}.json'
            adaptation[name] = json.loads(archive.read(path)).get('terrain_adaptation', 'none')
    return tags, adaptation


def native_rows(witness_chunks, outcomes):
    driver = RUNTIME / 'native-driver.jsonl'
    observer = RUNTIME / 'passive/observer.jsonl'
    gates = RUNTIME / 'native-gates/native-gates.jsonl'
    for path in (driver, gates):
        checked(binding(path)['sha256'] == outcomes['evidence_sha256'][path.name], path)
    joins = {}
    readback = {}
    window = {}
    for row, anchor in raw_rows(driver, {'driver_fresh_native_join_candidate', 'post_join_native_world_presence',
                                         'scene_window_started', 'scene_window_ended', 'creature_sampling_stays_pending'}):
        if row['kind'] == 'driver_fresh_native_join_candidate':
            checked(row['species'] not in SIX, anchor)
            px, _, pz = map(float, row['position'].strip('()').split(', '))
            if (floor(px) // 16, floor(pz) // 16) in witness_chunks:
                joins[row['uuid']] = {**row, 'raw': anchor}
        elif row['kind'] == 'post_join_native_world_presence':
            if row['uuid'] in joins:
                readback[row['uuid']] = {**row, 'raw': anchor}
        else:
            checked(row['kind'] not in window, anchor)
            window[row['kind']] = {**row, 'raw': anchor}
    checked(window['scene_window_started']['scene'] == window['scene_window_ended']['scene'] == 'battlefield', window)
    finalization = {}
    empty_windows = []
    for row, anchor in raw_rows(observer, {'fresh_declared_natural_join', 'native_creature_placement_check_window',
                                           'native_creature_placement_check_sample'}):
        checked(row.get('species') not in SIX, anchor)
        if row['kind'] == 'fresh_declared_natural_join':
            if row['uuid'] in joins:
                finalization[row['uuid']] = {**row, 'raw': anchor}
        elif row['kind'] == 'native_creature_placement_check_window':
            checked(not row['checks'], anchor)
            empty_windows.append(anchor)
    grouped = defaultdict(list)
    for uuid, row in joins.items():
        checked(uuid in finalization and uuid in readback, uuid)
        actual = finalization[uuid]
        later = readback[uuid]
        if not actual_spawner_stack(actual['native_spawner_stack']):
            continue
        checked(row['species'] == actual['species'] == later['species'] and row['loaded_from_disk'] is False
                and row['game_time'] == actual['game_tick'] == later['observed_join_game_time']
                and later['actual_entity_present_after_later_world_tick'] is True, uuid)
        x, _, z = map(float, row['position'].strip('()').split(', '))
        grouped[(floor(x) // 16, floor(z) // 16)].append({'driver_join': row, 'observer_finalize_then_join': actual,
                                                        'later_live_same_entity': later})
    scopes = defaultdict(dict)
    wanted = {'native_persistent_chunk_opportunity', 'actual_native_creature_category_return', 'native_chunk_loop_return'}
    for row, anchor in raw_rows(gates, wanted):
        chunk = tuple(row['chunk'])
        if chunk in witness_chunks:
            key = (chunk, row['overworld_game_time'], row['scope_id'])
            checked(row['kind'] not in scopes[key], anchor)
            scopes[key][row['kind']] = {**row, 'raw': anchor}
    by_chunk = defaultdict(list)
    for (chunk, tick, scope), data in sorted(scopes.items()):
        checked(set(data) == wanted, data)
        cat = data['actual_native_creature_category_return']
        end = data['native_chunk_loop_return']
        checked(cat['actual_category_return'] is False and not cat['local_evaluation_observed']
                and end['paired_return'], data)
        by_chunk[chunk].append({'tick': tick, 'scope': scope, 'raw_phase_rows': data})
    return {
        'raw_inputs': [binding(path) for path in (driver, observer, gates)],
        'only_entered_scene_window': window,
        'observer_empty_creature_placement_windows': empty_windows,
    }, by_chunk, grouped


def terrain_archive(nbt, launch, prepared, originals, specs, pack):
    old_world = WORK / 'static-handoff-20261024/world'
    checked(PRIVATE.resolve() == PRIVATE and old_world.resolve() == old_world, 'Private saves moved')
    early = Archive(old_world, nbt.Nbt)
    final = Archive(PRIVATE, nbt.Nbt)
    for root in (old_world, PRIVATE):
        level = root / 'level.dat'
        checked(nbt.read(level)['Data']['WorldGenSettings']['seed'] == 20261023, level)
    tags, adapt = read_packed_structure_inputs(pack)
    output = {}
    touched = {}
    for name, points in originals.items():
        records = []
        for (x, y, z), older in points.items():
            pos = (x, y, z)
            margin = 4 if specs[name]['aquatic'] else 1
            chunks = {(x // 16, z // 16)}
            chunks.update(((x + dx) // 16, (z + dz) // 16) for dx, dz in product((-margin, margin), repeat=2))
            biome_before, biome_final = (a.readback_biome(pos, 20261023) for a in (early, final))
            blocks_before, blocks_final = (a.readback_blocks(pos) for a in (early, final))
            checked(biome_before['saved_block_biome'] == biome_final['saved_block_biome'] == older['biome']
                    and blocks_before == blocks_final, (name, pos))
            for cx, cz in sorted(chunks):
                k = (cx, cz)
                if k in touched:
                    continue
                cb, lb = early.open(k)
                cf, lf = final.open(k)
                selected = ('sections', 'structures', 'Heightmaps', 'Status')
                checked(all(cb.get(field) == cf.get(field) for field in selected)
                        and cf['Status'] == 'minecraft:full', k)
                rel = f'region/r.{cx // 32}.{cz // 32}.mca'
                before, after = binding(old_world / rel), binding(PRIVATE / rel)
                checked(before['sha256'] == prepared['world_files_sha256'][rel], (k, rel))
                expected = launch['world_files_sha256'][rel]
                touched[k] = {
                    'source_checkpoint_region': before, 'post_run_region': after, 'launch_region_sha256': expected,
                    'either_full_region_matches_exact_prelaunch': expected in (before['sha256'], after['sha256']),
                    'same_relevant_chunk_nbt_fields': selected,
                    'changed_chunk_nbt_fields': sorted(key for key in cb.keys() | cf.keys() if cb.get(key) != cf.get(key)),
                    'before_packet': lb, 'after_packet': lf,
                }
            structure = {}
            if name in TAGS:
                relevant = {k: tags[k] for k in TAGS[name]}
                structure = scan_tags(final, pos, relevant, adapt)['tags']
                checked(any(v['any_materialized_saved_box_contains_point'] for v in structure.values()), (name, pos))
            water = None
            if specs[name]['aquatic']:
                water = wet_components(final, pos)
                checked(water['unknown_saved_cells'] == 0 and water['center_component_reaches_threshold'], pos)
            records.append({'old_direct_callback': older, 'position': pos,
                            'body_and_margin_saved_chunk_keys': [f'{cx},{cz}' for cx, cz in sorted(chunks)],
                            'later_saved_biome': biome_final, 'fixed_old_and_later_block_states': blocks_final,
                            'saved_structure_tags': structure, 'water_literal_lower_bound': water})
        output[name] = records
    return output, {f'{cx},{cz}': v for (cx, cz), v in sorted(touched.items())}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--verify', action='store_true')
    args = parser.parse_args()
    launch = load(LAUNCH)
    pack = load(JAR_RECEIPT)
    execution = NATIVE_LOGS / 'execution-started-runtime-04.json'
    checked(binding(LAUNCH) == pack['private_launch_manifest']
            and binding(LAUNCH)['sha256'] == load(execution)['readiness_sha256'], execution)
    checked(binding(ROOT / pack['exact_private_jar']['path']) == pack['exact_private_jar'], JAR_RECEIPT)
    baseline = load(RAW_BIRTHS)
    pending = {row['species'] for row in baseline['rows'] if row['status'] == 'PENDING_NO_BIRTH'}
    checked({f'dynasty:{name}' for name in pending} == SIX and baseline['actual_fresh_birth_species'] == 24
            and baseline['original_denominator'] == 30 and binding(OLD)['sha256'] == baseline['events_sha256'],
            RAW_BIRTHS)
    originals, counts = old_rows(pending, {'night_watchman': 15, **{key: 24 for key in pending - {'night_watchman'}}})
    spec = importlib.util.spec_from_file_location('ecology_r04_terrain_nbt', NBT_READER)
    nbt = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(nbt)
    specs = pack['target_type_initializers']['specs']
    sites, chunks = terrain_archive(nbt, launch, load(PREPARED), originals, specs, pack)
    coordinates = {name: {(x // 16, z // 16) for x, _, z in spots} for name, spots in originals.items()}
    outcome = RUNTIME / 'outcome.json'
    raw, scoped, controls = native_rows(set().union(*coordinates.values()), load(outcome))
    species = {}
    for name, points in coordinates.items():
        scopes = [row for key in sorted(points) for row in scoped.get(key, ())]
        witnesses = [row for key in sorted(points) for row in controls.get(key, ())]
        checked(len(scopes) == (3 if name == 'famished_refugee' else 0), (name, scopes))
        species[name] = {
            'private_jar_registration': {k: v for k, v in specs[name].items() if k != 'spec_init_instructions'},
            'category': 'CREATURE',
            'placement_type': 'NO_RESTRICTIONS' if specs[name]['aquatic'] or specs[name]['flying'] else 'ON_GROUND',
            'old_direct_positive_records': counts[name],
            'three_distinct_old_direct_candidate_positions': sites[name],
            'exact_chunk_category_results': scopes,
            'same_exact_chunk_independent_native_live_controls': witnesses,
            'native_species_selected_record': None, 'native_species_specific_rejection_record': None,
            'matching_native_target_join_with_later_presence': 0,
        }
    zombie = species['famished_refugee']['same_exact_chunk_independent_native_live_controls']
    checked(len(zombie) == 1 and zombie[0]['driver_join']['species'] == 'minecraft:zombie'
            and zombie[0]['driver_join']['game_time'] == 1579885, zombie)
    receipt = {
        'stage': 'SAME_PRIVATE_RUNTIME_PER_SPECIES_REGISTRATION_TERRAIN_AND_CALLBACK_CROSSWALK',
        'date_asia_shanghai': DATE,
        'original_birth_assertion': binding(RAW_BIRTHS), 'old_raw_direct_callback_archive': binding(OLD),
        'exact_package_receipt': binding(JAR_RECEIPT),
        'forge_call_sites': binding(AUDIT / 'general-ecology-forge-native-selection-and-admission-callsites-20261202.json'),
        'prepared_checkpoint': binding(PREPARED), 'runtime_04_launch_manifest': binding(LAUNCH),
        'execution_marker_read_only': binding(execution), 'runtime_outcome': binding(outcome),
        'native_coverage': raw, 'terrain_chunks': chunks, 'per_species': species,
        'bounds': [
            'The old callback probes directly prescribed a species, so every positive represents terrain and '
            'predicate evidence in the older fixture, not a random draw in runtime-04.',
            'The prior clone and final save preserve matching candidate block and biome terrain. '
            'A whole-region hash that equals the runtime-04 prelaunch manifest is exact prelaunch evidence. '
            'One differing container does not prove changed terrain. Equal pre-checkpoint and post-run selected '
            'chunk fields do not reconstruct geometry during every historical tick.',
            'The zombie provides a same-chunk fresh natural control before the three recorded closed CREATURE scopes. '
            'Its stack and after-join readback establish live admission of the control only. The forest, post house '
            'and ocean candidate chunks are absent from the retained category trace. Scene completion was battlefield only.',
        ],
        'births': [24, 30], 'same_uuid_pickups': [9, 10],
        'formal_credit_added': 0, 'new_native_births': 0, 'game_or_java_starts': 0,
    }
    payload = json.dumps(receipt, indent=2, ensure_ascii=False) + '\n'
    if args.verify:
        checked(OUTPUT.read_text() == payload, OUTPUT)
        print('Verified', OUTPUT.relative_to(ROOT))
    else:
        with OUTPUT.open('x', encoding='utf-8') as stream:
            stream.write(payload)
        print('Wrote', OUTPUT.relative_to(ROOT))


if __name__ == '__main__':
    main()
