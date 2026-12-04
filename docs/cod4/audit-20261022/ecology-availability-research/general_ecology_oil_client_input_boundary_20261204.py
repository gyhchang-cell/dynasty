"""Reconcile retained client attacks and slot-throw actions against real oil drops."""

import argparse
from collections import Counter
import json
import re

from general_ecology_gap_audit_20261129 import AUDIT, ROOT, binding, checked, ranges
from general_ecology_runtime04_six_candidate_trace_20261202 import OLD
from general_oil_historical_field_join_20261129 import record
from general_oil_player_stat_continuity_20261203 import OUTPUT as STATS, load


OUTPUT = AUDIT / 'general-lantern-oil-exact-client-attack-vs-slot-witness-20261204.json'


def jsonl(path):
    offset = 0
    with path.open('rb') as stream:
        for line, raw in enumerate(stream, 1):
            yield json.loads(raw), record(line, offset, raw)
            offset += len(raw)


def build():
    history = OLD.parent
    pins = history / 'phase8-inputs-before.json'
    client = ROOT / 'tools/cod4/ecology-acceptance/src/EcologyNaturalClient.java'
    observer = ROOT / 'tools/cod4/ecology-acceptance/src/EcologyLiveAcceptance.java'
    client_pin, server_pin = binding(client), binding(observer)
    frozen = load(pins)
    checked(all(frozen[b['path']] == b['sha256'] for b in (client_pin, server_pin)), pins)
    body = client.read_bytes()
    policy, = re.findall(rb'var junk=java\.util\.Set\.of\(([^\n]*)\);', body)
    eligible = {s.decode() for s in re.findall(rb'"([^"]+)"', policy)}
    checked(len(eligible) == 10 and 'dynasty:lantern_oil' not in eligible, client)
    fixture_names = ('client-attacks.jsonl', 'client-junk-throws.jsonl')
    attacks, junk = (list(jsonl(history / name)) for name in fixture_names)
    source = load(STATS)
    origins = source['real_original_unit_drops']
    pending, = (row for row in load(history / 'proof-review-receipt.json')['rows'] if row['id'] == 'lantern_oil')
    checked(pending['status'] == 'PENDING_NO_EXACT_NATIVE_PICKUP'
            and len(origins) == 9 and source['matching_original_oil_receiver'] is None
            and source['matching_original_oil_slot'] is None, pending)
    summary, = (row for row in load(history / 'summary.json')['material_proofs'] if row['id'] == 'lantern_oil')
    by_id = {row['actual_drop_entity_uuid']: row for row in summary['proofs']}
    checked(set(by_id) == {r['entity_uuid'] for r in origins}, summary)
    controls = []
    last_junk = max(row['tick'] for row, _ in junk)
    for drop in origins:
        attack, = ((row, raw) for row, raw in attacks if row['target'] == drop['source_mob_uuid'])
        client_tick = attack[0]['client_tick']
        death_tick = drop['death_game_tick']
        checked(abs(client_tick - death_tick) <= 1 and attack[0]['distance_squared'] < 16
                and last_junk < death_tick and not by_id[drop['entity_uuid']]['pickup_event_lines'], (attack, drop))
        controls.append({'original_entity_uuid': drop['entity_uuid'], 'mob_uuid': drop['source_mob_uuid'],
                         'death_tick': death_tick, 'death_source': drop['raw'],
                         'client_attack_ticks_minus_server_death_ticks': client_tick - death_tick,
                         'same_mob_client_action': {'event': attack[0], 'raw': attack[1]}})
    by_item = Counter(row['item'] for row, _ in junk)
    checked(len(attacks) == 2795 and len(junk) == 142 and by_item.keys() == eligible, by_item)
    for item, _ in junk:
        checked(9 <= item['slot'] <= 44 and item['count'] > 0 and 'ClickType.THROW' in item['method'], item)
    return {
        'stage': 'historical_oil_client_attack_join_without_player_slot_receipt',
        'original_server_result_and_ids': [binding(STATS), binding(history / 'proof-review-receipt.json'),
                                           binding(history / 'summary.json')],
        'historical_tools': {'manifest': binding(pins), 'client': client_pin, 'server': server_pin,
                             'client_spans': ranges(body, [(27, 43)]),
                             'server_spans': ranges(observer.read_bytes(), [(75, 79), (88, 90)])},
        'secondary_inputs': [binding(history / name) for name in fixture_names],
        'all_nine_original_mob_uuids_reconciled_with_only_one_client_attack': controls,
        'client_inventory_writer': {
            'logging_position': 'Before sending ClickType.THROW; the selected client slot and observed count '
                                'describe the source of a disposal request.',
            'slot_disposal_requests': len(junk), 'first_client_tick': min(row['tick'] for row, _ in junk),
            'last_client_tick': last_junk, 'first_oil_server_tick': min(row['death_game_tick'] for row in origins),
            'recorded_vanilla_stacks_by_item': by_item, 'validated_take_or_slot_write_fields': [],
        },
        'conclusions': [
            'The client attack is an independent provenance witness for each known source-mob UUID. '
            'Alternating one-tick clock skew does not change which server death matches the attack.',
            'All 142 recorded slot throw actions preceded the first oil death. The client source '
            'writes only the outgoing junk-slot request, with a literal eligible item set and no '
            'general inventory or carried-item mutation listener.',
            'The summary links the same nine drop UUIDs to empty pickup-event lists. The extra '
            'client inputs cannot settle later contact, inventory insertion, other receiver or loss.',
        ],
        'formal_or_native_credit_added': 0, 'game_or_java_started': False,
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
