"""Read one normalized oil-contact record and report its evidence consistency.

The exporter must bind observations to the actual isolated server and archive.
This reader does not establish that binding, start QA, or award live credit.
"""

import argparse
import json
from pathlib import Path
import re
import sys
from uuid import UUID


SCHEMA = 'dynasty-oil-contact-v1'
ITEM = 'dynasty:lantern_oil'
SLOTS = {str(i) for i in (*range(36), 40)}


class SchemaError(ValueError):
    pass


def fields(value, *keys):
    if not isinstance(value, dict) or set(value) != set(keys):
        raise SchemaError(f'Expected exactly these fields: {", ".join(keys)}')
    return value


def uuid(value):
    if not isinstance(value, str) or str(UUID(value)) != value:
        raise SchemaError('Expected a canonical UUID')
    return value


def boolean(value):
    if type(value) is not bool:
        raise SchemaError('Expected a JSON boolean')
    return value


def count(value):
    if type(value) is not int or value < 0:
        raise SchemaError('Expected a non-negative integer')
    return value


def position(value):
    if not isinstance(value, list) or len(value) != 2:
        raise SchemaError('Expected [server tick, event sequence]')
    return tuple(count(v) for v in value)


def fingerprint(value):
    if not isinstance(value, str) or re.fullmatch(r'[a-f0-9]{64}', value) is None:
        raise SchemaError('Expected a lowercase SHA-256 stack identity')
    return value


def scope(value):
    data = fields(value, 'session_uuid', 'item_uuid', 'player_uuid', 'world_uuid', 'dimension', 'position', 'stack_key')
    for k in ('session_uuid', 'item_uuid', 'player_uuid', 'world_uuid'):
        uuid(data[k])
    position(data['position'])
    fingerprint(data['stack_key'])
    if not isinstance(data['dimension'], str) or not data['dimension']:
        raise SchemaError('Expected a dimension ID')
    return data


def slots(value):
    if not isinstance(value, dict) or set(value) != SLOTS:
        raise SchemaError('Expected all snapshot counts for main slots 0–35 and offhand 40')
    return {slot: count(v) for slot, v in value.items()}


def audit(value):
    data = fields(value, 'schema', 'session_uuid', 'expected_player', 'origin', 'contact', 'lineage',
                  'inventory', 'pickup_receipt')
    if data['schema'] != SCHEMA:
        raise SchemaError(f'Expected schema {SCHEMA}')
    session = uuid(data['session_uuid'])
    player = uuid(data['expected_player'])
    origin = fields(data['origin'], 'session_uuid', 'item_uuid', 'mob_uuid', 'world_uuid', 'dimension', 'item_id',
                    'stack_key', 'admission_position', 'units', 'natural_source', 'item_admitted')
    origin_session = uuid(origin['session_uuid'])
    original_id = uuid(origin['item_uuid'])
    uuid(origin['mob_uuid'])
    uuid(origin['world_uuid'])
    tracked = count(origin['units'])
    origin_pos = position(origin['admission_position'])
    fingerprint(origin['stack_key'])
    natural_source = boolean(origin['natural_source'])
    item_admitted = boolean(origin['item_admitted'])
    contact = scope(data['contact'])
    contact_pos = position(contact['position'])
    lineage = fields(data['lineage'], 'session_uuid', 'complete', 'from_position', 'through_position', 'mutations')
    lineage_session = uuid(lineage['session_uuid'])
    complete = boolean(lineage['complete'])
    previous = position(lineage['from_position'])
    through = position(lineage['through_position'])
    if not isinstance(lineage['mutations'], list):
        raise SchemaError('Expected a list of world-stack mutations')

    # The v1 lineage lists mutations involving the original UUID in original order.
    # A debit may leave original units live. An incoming merge makes origin mixed.
    mixed = False
    broken = previous != origin_pos
    for value in lineage['mutations']:
        mutation = fields(value, 'kind', 'position', 'units', 'donor_uuid', 'receiver_uuid')
        edge = position(mutation['position'])
        amount = count(mutation['units'])
        donor = uuid(mutation['donor_uuid'])
        receiver = mutation['receiver_uuid']
        if mutation['kind'] == 'merge':
            uuid(receiver)
            if donor == receiver or original_id not in (donor, receiver):
                raise SchemaError('Invalid merge edge for the original UUID')
        elif mutation['kind'] != 'debit' or donor != original_id or receiver is not None:
            raise SchemaError('Expected a merge or a debit from the original UUID')
        broken |= not previous < edge < through or edge == contact_pos or not amount or not tracked
        previous = edge
        if receiver == original_id:
            mixed = True
            tracked += amount
        else:
            tracked -= amount
            broken |= tracked < 0

    inv = fields(data['inventory'], 'scope', 'actual_original_stack_call', 'before_position',
                 'after_position', 'before_world_units', 'after_world_units', 'before_slots',
                 'after_slots', 'attributed_slot_gains', 'add_return')
    inv_scope = scope(inv['scope'])
    actual_call = boolean(inv['actual_original_stack_call'])
    add_return = boolean(inv['add_return'])
    inv_before = position(inv['before_position'])
    inv_after = position(inv['after_position'])
    same_contact_tick = contact_pos[0] == inv_before[0] == inv_after[0]
    before = count(inv['before_world_units'])
    after = count(inv['after_world_units'])
    old_slots, new_slots = slots(inv['before_slots']), slots(inv['after_slots'])
    gains = inv['attributed_slot_gains']
    if not isinstance(gains, dict) or set(gains) - SLOTS or any(not count(v) for v in gains.values()):
        raise SchemaError('Expected positive gains in main/offhand slots attributed to this call')
    deltas = {slot: new_slots[slot] - old_slots[slot] for slot in sorted(SLOTS, key=int)
              if new_slots[slot] != old_slots[slot]}
    gain = sum(deltas.values())
    debit = before - after
    receipt = data['pickup_receipt']
    if receipt is not None:
        fields(receipt, 'scope', 'observed_position', 'units')
        scope(receipt['scope'])
        count(receipt['units'])
        receipt_pos = position(receipt['observed_position'])

    if origin['item_id'] != ITEM or not natural_source or not item_admitted or not origin['units']:
        verdict = 'origin_unconfirmed'
    elif not session == origin_session == contact['session_uuid'] == lineage_session:
        verdict = 'session_binding_mismatch'
    elif any(contact[k] != origin[k] for k in ('item_uuid', 'world_uuid', 'dimension', 'stack_key')):
        verdict = 'contact_not_original_item'
    elif (not complete or broken or tracked != before or through != inv_before
          or not origin_pos < contact_pos):
        verdict = 'lineage_incomplete_or_inconsistent'
    elif mixed:
        verdict = 'original_receiver_has_mixed_source_units'
    elif not tracked:
        verdict = 'original_entity_has_no_remaining_units'
    elif (contact['player_uuid'] != player or inv_scope != contact or not actual_call
          or not same_contact_tick or not contact_pos < inv_before < inv_after):
        verdict = 'unbound_native_inventory_call'
    elif min(deltas.values(), default=0) < 0 or debit <= 0 or debit != gain:
        verdict = 'world_debit_and_retained_gain_do_not_match'
    elif gains != deltas:
        verdict = 'slot_gain_is_not_fully_attributed_to_original_call'
    elif receipt is None:
        verdict = 'partial_or_unnotified_insertion_pending'
    elif not add_return or after:
        verdict = 'receipt_inconsistent_with_default_native_add'
    elif (receipt['scope'] != contact or receipt['units'] != debit
          or receipt_pos[0] != contact_pos[0] or not inv_after < receipt_pos):
        verdict = 'pickup_receipt_mismatch'
    else:
        verdict = 'candidate_for_independent_review'
    return {'schema': SCHEMA, 'session_uuid': session, 'verdict': verdict,
            'original_item_uuid': original_id, 'origin_mob_uuid': origin['mob_uuid'],
            'contact': contact,
            'lineage_units_before_contact': tracked, 'world_debit': debit, 'destination_slot_deltas': deltas,
            'live_credit_added': 0}


def no_duplicates(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise SchemaError(f'Duplicate JSON field: {key}')
        result[key] = value
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('input', help='One normalized JSON record, or - to read it from stdin')
    args = parser.parse_args()
    try:
        data = sys.stdin.read() if args.input == '-' else Path(args.input).read_text(encoding='utf-8')
        result = audit(json.loads(data, object_pairs_hook=no_duplicates))
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    print(json.dumps(result, indent=2))


if __name__ == '__main__':
    main()
