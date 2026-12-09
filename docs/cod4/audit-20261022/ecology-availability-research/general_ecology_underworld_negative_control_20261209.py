"""Reconcile exact Underworld position probes with their birth and custody scope."""

import argparse
from collections import Counter
import json

from general_ecology_gap_audit_20261129 import AUDIT, ROOT, binding, checked, ranges
from general_ecology_runtime04_six_candidate_trace_20261202 import ACCEPTANCE, RAW_BIRTHS
from general_oil_player_stat_continuity_20261203 import load


OUTPUT = AUDIT / 'general-ecology-underworld-direct-gates-and-no-custody-20261209.json'
SOURCE = ROOT / 'tools/cod4/ecology-acceptance/cross-src/CrossDimensionEcology.java'


def build():
    birth = load(RAW_BIRTHS)
    pending = {r['species'] for r in birth['rows'] if r['status'] == 'PENDING_NO_BIRTH'}
    checked(len(pending) == 6, pending)
    target = pending | {'lantern_ghost'}
    reports = []
    for number in range(1, 8):
        folder = ACCEPTANCE / f'cross-dimension-run{number}'
        receipt_file, observations = (folder / name for name in ('receipt.json', 'observations.json'))
        receipt, report = load(receipt_file), load(observations)
        observation_pin = binding(observations)
        reported_pin = receipt.get('observations_sha256')
        if reported_pin is not None:
            checked(reported_pin == observation_pin['sha256'], observations)
        checked(report['dimension'] == 'dynasty:underworld' and report['seed'] == 20261023
                and report['player_journey_tested'] is False
                and report['artificial_placement_or_spawn'] is False, observations)
        rows = report['observations']
        kinds = Counter(row['kind'] for row in rows)
        checked(all(not any(word in kind for word in ('pickup', 'inventory', 'loot_drop', 'spawner_join'))
                    for kind in kinds), observations)
        point_index, = (i for i, row in enumerate(rows) if row['kind'] == 'native_position')
        point = rows[point_index]
        checks = [row for row in point['results'] if row['species'] in target]
        checked(kinds['native_position'] == 1 and len(checks) == len(target)
                and point['purpose'] == 'underworld_origin'
                and point['pos'] == '0, 80, 0' and point['biome'] == 'dynasty:underworld_wastes'
                and all(row['production_eligible'] is False and row['native_NATURAL_callback'] is False
                        for row in checks), point)
        biome_rows = {}
        for i, row in enumerate(rows):
            if row['kind'] != 'underworld_biome':
                continue
            entries = [r for r in row['species'] if r['species'] in target]
            checked(len(entries) == len(target) and all(not r['biome_tag'] and not r['spawn_entries']
                                                       for r in entries), row)
            biome_rows[row['biome']] = {'row_index_zero_based': i, 'target_rows': entries}
        checked(set(biome_rows) == {'dynasty:underworld_wastes', 'dynasty:soul_river'}, biome_rows)
        reports.append({'run': number, 'observations': observation_pin, 'report_receipt': binding(receipt_file),
                        'digest_present_in_associated_receipt': reported_pin is not None,
                        'receipt_status': receipt['status'], 'observation_kinds': kinds,
                        'native_position_index_zero_based': point_index,
                        'target_position_result': checks, 'biome_pool_readback': biome_rows})
    pin_path = ACCEPTANCE / 'cross-dimension-run7/qa-inputs-before.json'
    source = binding(SOURCE)
    checked(load(pin_path)[source['path']] == source['sha256'], SOURCE)
    return {
        'stage': 'archived_direct_underworld_negative_gate_without_natural_birth_or_material_transactions',
        'original_24_of_30_table': binding(RAW_BIRTHS), 'scope': sorted(target),
        'archive_runs': reports,
        'last_run_fixture_pin': binding(pin_path), 'last_run_harness': source,
        'last_run_method': ranges(SOURCE.read_bytes(), [(24, 43), (100, 108)]),
        'findings': [
            'Seven archived runs query the same sample in the same dimension and seed. Neither of the two '
            'read-back Underworld biomes reports a tag match or a spawn-list row for any of the six missing '
            'targets or lantern ghost. The two direct results at the one fixed point are false for all seven types.',
            'In the source fixed to run 7, the harness loads the chunk then calls the authored predicate and '
            'SpawnPlacements.checkSpawnRules with NATURAL directly. That call is a probe before entity admission '
            'and produces no NaturalSpawner selection, fresh UUID or player material transaction.',
            'The structural generation pass or failure label in each directory is independent of the one-point '
            'negative control. These files cannot replace the Overworld observation for any missing type and '
            'have no player journey or retained oil collection channels.',
        ],
        'new_births': 0, 'new_same_uuid_pickups': 0, 'new_formal_credit': 0, 'game_or_java_started': False,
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
