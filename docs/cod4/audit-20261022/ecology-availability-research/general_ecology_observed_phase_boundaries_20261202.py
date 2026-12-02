"""Recompute six-species phase evidence and the separate chunk-generation comparison offline."""

import argparse
from collections import Counter
from hashlib import sha256
import importlib.util
import json
from pathlib import Path
import subprocess
from zipfile import ZipFile

from general_ecology_gap_audit_20261129 import AUDIT, MAPPED, ROOT, binding, checked, ranges
from general_ecology_saved_origin_join_20261202 import ACCEPTANCE, NATIVE_LOGS, SIX, WORK
from general_fixed_ecology_references_20261129 import ARCHIVE_DIGESTS, BASE_DATA, FORGE, LEDGER, MC, source_ranges
from general_oil_historical_field_join_20261129 import record


DATE = '2026-12-02'
HOOKS = 'src/main/java/com/dynasty/expansion/SecondarySpawnHooks.java'
HARNESS = 'tools/cod4/ecology-acceptance/src/NaturalEcologyAcceptance.java'
OBSERVER = 'tools/cod4/ecology-native-acceptance/src/com/dynasty/ecologyqa/observer/EcologyOpportunityObserver.java'
SAVED = AUDIT / 'general-ecology-saved-native-origin-join-20261202.json'
CAP = AUDIT / 'general-six-creature-native-gates-and-private-inputs-20261122.json'
HEN = AUDIT / 'general-native-chicken-persisted-egg-clock-and-loot-20261202.json'
PHASE_OUTPUT = AUDIT / 'general-ecology-six-observed-phase-boundaries-20261202.json'
GENERATION_OUTPUT = AUDIT / 'general-native-chunk-generation-population-policy-20261202.json'
LEDGER_COMMIT = 'f40949465d8827d0bc0ff49050695acbbdba2e66'


def load(path):
    return json.loads(path.read_bytes())


def source(path, spans):
    return {**binding(path), 'ranges': ranges(path.read_bytes(), spans)}


def retained_harness(receipt):
    reader = ROOT / 'tools/cod4/legacy-migration-acceptance/check_private_srg.py'
    spec = importlib.util.spec_from_file_location('ecology_class_reader', reader)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    klass = WORK / 'gradle-output/classes/java/ecologyAcceptance/com/dynasty/expansion/NaturalEcologyAcceptance.class'
    parsed = module.parse(klass.read_bytes())
    selected_refs = [ref for ref in parsed['refs']
                     if ref['owner'] in {MC + 'world/entity/' + name
                                         for name in ('MobSpawnType', 'SpawnPlacements')}]
    checked({ref['name'] for ref in selected_refs} == {'NATURAL', 'checkSpawnRules'}, klass)
    today = source(ROOT / HARNESS, [(31, 43), (56, 60), (64, 82)])
    historical_hash = receipt['inputs_sha256'][HARNESS]
    return {
        'historically_reported_source_sha256': historical_hash,
        'retained_checkout_source': today,
        'checkout_matches_run_receipt': today['sha256'] == historical_hash,
        'retained_compiler_output': binding(klass),
        'retained_class_file_major': parsed['major'],
        'retained_class_constant_pool_references': selected_refs,
        'class_reader': binding(reader),
        'limit': 'Checked-in source hash differs from the run receipt. The retained class has no hash in the run '
                 'receipt and was not treated as the exact run binary. These are supporting comparisons. '
                 'The contemporaneous text report and observation fields establish what the archived run measured.',
    }


def position_summary(rows, species):
    name = species.split(':', 1)[1]
    registered = next(row for row in rows if row['kind'] == 'registered_species' and row['id'] == name)
    configured_rows = {row['biome']: row['native_spawn_entries'] for row in registered['biomes']}
    checked(registered['category'] == 'creature', registered)
    counts = Counter()
    matched_locations = Counter()
    untagged_passes = 0
    positive_witness = None
    for saved_index, row in enumerate(rows):
        if row['kind'] != 'normal_world_position':
            continue
        tagged = name in row['biome_tag_members']
        passed = name in row['native_placement_callback_pass']
        if tagged:
            checked(configured_rows.get(row['biome']) == [{'weight': 1, 'min': 1, 'max': 1}],
                    (species, row['biome'], configured_rows.get(row['biome'])))
        phase = 'tagged_pass' if tagged and passed else 'tagged_fail' if tagged else 'untagged'
        counts[phase] += 1
        if not tagged and passed:
            untagged_passes += 1
        if not passed:
            continue
        fluid_class = row['fluid'].partition('@')[0].rsplit('.', 1)[-1]
        matched_locations[(row['purpose'], row['biome'], fluid_class)] += 1
        if positive_witness is None:
            fields = ('pos', 'biome', 'purpose', 'day_time', 'night', 'loaded_structure_tags_radius0')
            positive_witness = {'observations_index_zero_based': saved_index, **{field: row[field] for field in fields}}
    checked(untagged_passes == 0, species)
    return {
        'registered_biomes': len(configured_rows),
        'tagged_direct_placement_return_true': counts['tagged_pass'],
        'tagged_direct_placement_return_false': counts['tagged_fail'],
        'untagged_direct_placement_return_false': counts['untagged'],
        'direct_pass_signatures': [{'purpose': purpose, 'biome': biome, 'fluid_class': fluid, 'count': count}
                                   for (purpose, biome, fluid), count in sorted(matched_locations.items())],
        'first_direct_pass': positive_witness,
        'native_weighted_draw_result': None,
        'native_species_specific_rejection': None,
        'fresh_native_birth_and_same_uuid_save_recovered': 0,
    }


def read_placement_windows(case):
    path = NATIVE_LOGS / case / 'passive/observer.jsonl'
    tagged_target_checks = Counter()
    windows = []
    samples = 0
    offset = 0
    with path.open('rb') as stream:
        for index, raw in enumerate(stream, 1):
            if b'"native_creature_placement_check_window"' in raw:
                row = json.loads(raw)
                checked(row['kind'] == 'native_creature_placement_check_window', index)
                windows.append(record(index, offset, raw))
                for key, count in row['checks'].items():
                    if key.split('/')[1] in SIX:
                        tagged_target_checks[key] += count
                checked(not row['checks'], ('Archive has a nonempty placement window', case, index))
            if b'"native_creature_placement_check_sample"' in raw:
                samples += 1
            offset += len(raw)
    checked(not tagged_target_checks and samples == 0, case)
    return {'observer': binding(path), 'empty_CREATURE_placement_windows': windows,
            'placement_sample_rows': samples,
            'coverage': 'Only recorded windows and bounded observer operation. The sample listener is downstream '
                        'of selection and early geometry checks. Counts include no target-specific refusal.'}


def positive_control(saved):
    uuid = '71f72547-00bf-4352-b77c-9f34ea054911'
    run = saved['detached_later_host_lineage']['native_cases']['runtime-04']
    for log in run['source']:
        checked(binding(ROOT / log['path']) == log, log['path'])
    example = next(row for row in run['same_uuid_saved_with_native_chain'] if row['saved_actor']['uuid'] == uuid)
    for event, filename in (('observer_natural_stack', 'passive/observer.jsonl'),
                            ('driver_fresh_join', 'native-driver.jsonl'),
                            ('later_same_object_presence', 'native-driver.jsonl')):
        anchor = example[event]
        with (NATIVE_LOGS / 'runtime-04' / filename).open('rb') as stream:
            stream.seek(anchor['byte_offset'])
            raw = stream.read(anchor['bytes'])
        checked(record(anchor['line'], anchor['byte_offset'], raw) == anchor and uuid.encode() in raw, event)
    return example


def phase_receipt(mapped, counts):
    frozen = ACCEPTANCE / 'frozen-source-sha256.json'
    historical_hooks = WORK / 'frozen' / HOOKS
    checked(binding(historical_hooks)['sha256'] == load(frozen)[HOOKS] == binding(ROOT / HOOKS)['sha256'], HOOKS)
    log = ACCEPTANCE / 'normal-run2.log'
    receipt = ACCEPTANCE / 'normal-run2-receipt.json'
    observations = ACCEPTANCE / 'normal-run2-observations.json'
    original = load(receipt)
    checked(original['exit_code'] == 0 and original['frozen_source_verified'] and original['inputs_unchanged'],
            receipt)
    checked(original['log_sha256'] == binding(log)['sha256'], log)
    checked(original['inputs_sha256'][str(frozen.relative_to(ROOT))] == binding(frozen)['sha256'], frozen)
    rows = load(observations)['observations']
    positions = [row for row in rows if row['kind'] == 'normal_world_position']
    checked(len(positions) == len({row['pos'] for row in positions}) == 270, observations)
    checked({(row['day_time'], row['night']) for row in positions} == {(0, False)}, observations)
    tsv = ACCEPTANCE / 'species-native-results.tsv'
    reported = {parts[0]: int(parts[3]) for line in tsv.read_text().splitlines()[1:] if (parts := line.split('\t'))}
    targets = {species: position_summary(rows, species) for species in sorted(SIX)}
    for species, row in targets.items():
        checked(row['tagged_direct_placement_return_true'] == reported[species.split(':')[1]], species)
    saved = load(SAVED)
    cap = load(CAP)['historical_runtime_04']
    return {
        'stage': 'OFFLINE_RECORDED_PHASE_BOUNDARIES',
        'date_asia_shanghai': DATE,
        'normal_run2': {
            'receipt': binding(receipt), 'observations': binding(observations), 'log': binding(log),
            'contemporaneous_report': binding(ACCEPTANCE / 'normal-run2-historical-report.txt'),
            'reported_species_results': binding(tsv), 'harness_comparison': retained_harness(original),
            'frozen_predicate': source(historical_hooks, [(18, 29), (32, 52), (53, 70)]),
            'unique_positions': len(positions), 'all_positions_day_time': 0, 'night_positions': 0,
            'limit': 'The harness directly invoked the NATURAL placement callback for each named species. '
                     'Its input type was prescribed by the loop. The radius-zero structure probe did not include '
                     'blueprint/military_sites and cannot establish absence within the actual 16-block check.',
        },
        'targets': targets,
        'runtime_03_04_archived_observer': {case: read_placement_windows(case)
                                            for case in ('runtime-03', 'runtime-04')},
        'observer_source': source(ROOT / OBSERVER, [(156, 165), (174, 210)]),
        'phase_order_source': source_ranges(mapped, {
            MC + 'world/level/NaturalSpawner.java': [(115, 121), (148, 189), (208, 225), (252, 264)],
            MC + 'world/level/Level.java': [(369, 375)],
            FORGE + 'event/ForgeEventFactory.java': [(202, 206), (214, 227)],
        }),
        'runtime_04_earlier_cap_audit_reused': {'receipt': binding(CAP), 'complete_scopes': cap['complete_scopes'],
                                               'closed': cap['closed'], 'local_gate_return_observed':
                                                   cap['local_gate_return_observed']},
        'save_comparison_receipt_reused': binding(SAVED),
        'positive_control_existing_corpse_beetle': positive_control(saved),
        'stages': [
            'Resolved biome rows establish table membership, not a weighted draw in a position. '
            'Native selection samples the Forge-adjusted current list and later rechecks membership after movement.',
            'The observer placement callback occurs after native distance, list membership and placement geometry. '
            'A callback result still precedes the type bounding-box test, biome charge predicate, object creation, '
            'and the actual instance position and obstruction checks.',
            'An instance finalization or an observed join can precede a veto or failed add. '
            'Same-object native readback and a later same-UUID saved NBT record close the demonstrated control only.',
            'A closed category window explains why that scope supplied no downstream evidence. It cannot assign any '
            'species-specific rejection. The daytime fixed scan never tested the Night Watchman night condition.',
            'A future trace needs the actual selected SpawnerData, then each negative decision through instance '
            'position with a correlation key for that native attempt. If added, bind reason, UUID, non-disk join, '
            'same-object level readback and the later entity-region UUID. Reuse the existing approved controls.',
        ],
        'formal_baseline_and_native_counts': counts,
        'formal_credit_added': 0, 'native_credit_added': 0, 'game_or_java_starts': 0,
    }


def biome_policy(data, biome):
    member = f'data/minecraft/worldgen/biome/{biome}.json'
    raw = data.read(member)
    body = json.loads(raw)
    return {'member': member, 'sha256': sha256(raw).hexdigest(),
            'encoded_creature_probability': body.get('creature_spawn_probability'),
            'CREATURE_rows': body['spawners']['creature']}


def generation_receipt(mapped, data, ledger, ledger_binding, counts):
    biomes = {name: biome_policy(data, name) for name in ('ice_spikes', 'snowy_plains', 'plains')}
    checked([biomes[name]['encoded_creature_probability'] for name in biomes] == [0.07, 0.07, None], biomes)
    frozen_hen = load(HEN)
    controls = frozen_hen['same_hen_storage_controls']['adult_unflagged_timer_equal']
    checked(len(controls) == 2 and controls[0]['uuid'] == controls[1]['uuid']
            and {row['stored_reason'] for row in controls} == {'CHUNK_GENERATION'}, HEN)
    comparisons = {
        'EA-0003': 'Periodic structure-conditioned potential-spawn override. The generator uses a stored CREATURE '
                   'list from the chosen biome without the periodic potential-list event or structure override.',
        'EA-0007': 'Periodic configured habitat predicates. The distinct behavior here is a generator lifecycle '
                   'start with a biome probability before the group roll, not the check shared by both callers.',
        'EA-0039': 'Periodic global/local category budget and biome charge. Initial generation has no nearby '
                   'player/cap decision and feeds a proto chunk. EA-0039 source mentions the alternative path '
                   'as context, so intake must independently decide whether this separate policy is already covered.',
        'EA-0095': 'Periodic adult hen item production. Its saved chicken is here an origin control only, '
                   'and does not measure initial generation probability or attempts.',
    }
    accepted = {row['id']: row['semantic_key'] for row in ledger['accepted']}
    return {
        'stage': 'FIXED_SOURCE_CANDIDATE_FOR_INDEPENDENT_SEMANTIC_REVIEW',
        'date_asia_shanghai': DATE,
        'scope': 'One initial biomic creature population policy for Forge 1.20.1. '
                 'Compare birth stage and reason to ongoing spawning for Dynasty.',
        'archives': [binding(MAPPED), binding(BASE_DATA)],
        'source': source_ranges(mapped, {
            MC + 'world/level/chunk/ChunkStatus.java': [(105, 110)],
            MC + 'world/level/levelgen/NoiseBasedChunkGenerator.java': [(364, 372)],
            MC + 'world/level/biome/MobSpawnSettings.java': [(30, 35), (71, 73)],
            MC + 'world/level/NaturalSpawner.java': [(115, 121), (252, 264), (330, 395), (397, 418)],
            MC + 'world/entity/SpawnPlacements.java': [(99, 106), (177, 190)],
            FORGE + 'event/ForgeEventFactory.java': [(202, 206), (218, 226)],
            MC + 'server/level/WorldGenRegion.java': [(299, 305)],
            MC + 'world/level/chunk/ProtoChunk.java': [(162, 172)],
        }),
        'base_biome_data': biomes,
        'dynasty_registration': source(ROOT / HOOKS, [(18, 29)]),
        'previous_origin_crosswalk': binding(AUDIT / 'general-native-ecology-origin-admission-crosswalk-20261126.json'),
        'previous_hen_material_receipt': binding(HEN),
        'archived_CHUNK_GENERATION_storage_control': controls,
        'mechanism': [
            'At status SPAWN, skip upgrading chunks and respect disableMobGeneration. Choose the center chunk '
            'biome at the top build Y and seed a WorldgenRandom for the chunk based on world seed and minimum X/Z.',
            'Use the selected biome CREATURE list. Each next RNG draw below its creature probability permits '
            'another weighted group draw. Default 0.1 is a loop continuation parameter, not a species probability. '
            'The bound data shows a cold-biome encoded 0.07 with different weighted rows from plains.',
            'Each group draws a size from its configured inclusive range and tries each member up to four times. '
            'The initial chunk-local random coordinates, heightmap, body bounds, position rule and instance '
            'check precede finalization. The position walk stays inside the chunk while retaining a group anchor.',
            'Placement uses the region RNG and CHUNK_GENERATION reason. Its result and post-allocation position '
            'can be changed by Forge. The callback declares completion after requesting add, while the region '
            'itself can reject a cancelled mob or write its NBT into ProtoChunk before level admission.',
            'Dynasty registers a default CHUNK_GENERATION veto for all six. An overridden merged predicate or '
            'explicit Forge event ALLOW can change the effective result. The stored hen is a reason and storage '
            'control, with no surviving initial weighted draw or later admission event attached in this receipt.',
        ],
        'semantic_dedup_review_entry_points': [
            {'id': key, 'accepted_semantic_key': accepted[key], 'difference': value}
            for key, value in comparisons.items()
        ],
        'formal_ledger_read_only': ledger_binding,
        'formal_baseline_and_native_counts': counts,
        'intake': 'Pending independent comparison with the full formal ledger and previous crosswalk. '
                  'No dedicated number reserved. Exact source and base data are pinned locally.',
        'formal_credit_added': 0, 'native_credit_added': 0, 'game_or_java_starts': 0,
    }


def baseline_ledger():
    ledger_path = str(LEDGER.relative_to(ROOT))
    # The ongoing ledger must be free to advance without invalidating fixed review inputs.
    raw_ledger = subprocess.check_output(['git', 'show', f'{LEDGER_COMMIT}:{ledger_path}'], cwd=ROOT)
    if raw_ledger.startswith(b'version https://git-lfs.github.com/spec/v1\n'):
        _, oid, size = raw_ledger.decode().splitlines()
        digest = oid.removeprefix('oid sha256:')
        common_dir = subprocess.check_output(
            ['git', 'rev-parse', '--path-format=absolute', '--git-common-dir'], cwd=ROOT, text=True,
        ).strip()
        archived_ledger = Path(common_dir) / 'lfs' / 'objects' / digest[:2] / digest[2:4] / digest
        raw_ledger = archived_ledger.read_bytes()
        checked(len(raw_ledger) == int(size.removeprefix('size ')) and sha256(raw_ledger).hexdigest() == digest,
                archived_ledger)
    ledger = json.loads(raw_ledger)
    ledger_binding = {'path': ledger_path, 'bytes': len(raw_ledger), 'sha256': sha256(raw_ledger).hexdigest()}
    checked(ledger['independently_accepted'] == 94, ledger_binding)
    return ledger, ledger_binding


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--verify', action='store_true', help='Compare regenerated JSON with the saved receipts.')
    args = parser.parse_args()
    for path in (MAPPED, BASE_DATA):
        checked(binding(path)['sha256'] == ARCHIVE_DIGESTS[path], path)
    ledger, ledger_binding = baseline_ledger()
    counts = {
        'formal': [ledger['independently_accepted'], ledger['target']],
        'original_native_natural': [24, 30], 'original_same_uuid_pickup': [9, 10],
    }
    with ZipFile(MAPPED) as mapped, ZipFile(BASE_DATA) as data:
        output = ((PHASE_OUTPUT, phase_receipt(mapped, counts)),
                  (GENERATION_OUTPUT, generation_receipt(mapped, data, ledger, ledger_binding, counts)))
    for path, receipt in output:
        body = json.dumps(receipt, indent=2, ensure_ascii=False) + '\n'
        if args.verify:
            checked(path.read_text() == body, path)
            print('Verified', path.relative_to(ROOT))
        else:
            with path.open('x', encoding='utf-8') as stream:
                stream.write(body)
            print('Wrote', path.relative_to(ROOT))


if __name__ == '__main__':
    main()
