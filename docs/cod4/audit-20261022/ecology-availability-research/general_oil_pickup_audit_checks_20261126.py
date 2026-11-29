"""Run independent synthetic inputs through the normalized oil audit CLI."""

from copy import deepcopy
import json
from pathlib import Path
import subprocess
import sys
from uuid import UUID


AUDIT = Path(__file__).with_name('general_oil_pickup_audit_20261126.py')
ORIGINAL, OTHER, PLAYER, MOB, WORLD, SESSION = (str(UUID(int=i)) for i in range(1, 7))
PLAIN_STACK = 'a' * 64


def contact(units=2, *, previous=0, collected=2):
    scope = {'session_uuid': SESSION, 'item_uuid': ORIGINAL, 'player_uuid': PLAYER, 'world_uuid': WORLD,
             'dimension': 'minecraft:overworld', 'position': [81, 10], 'stack_key': PLAIN_STACK}
    before_slots = {str(i): 0 for i in (*range(36), 40)}
    before_slots['40'] = 40  # Existing, unrelated oil is already in the destination stack.
    after_slots = before_slots | {'40': 40 + collected}
    return {
        'schema': 'dynasty-oil-contact-v1', 'session_uuid': SESSION, 'expected_player': PLAYER,
        'origin': {'session_uuid': SESSION, 'item_uuid': ORIGINAL, 'mob_uuid': MOB, 'world_uuid': WORLD,
                   'dimension': 'minecraft:overworld', 'item_id': 'dynasty:lantern_oil',
                   'stack_key': PLAIN_STACK, 'units': units, 'admission_position': [67, 3],
                   'natural_source': True, 'item_admitted': True},
        'contact': deepcopy(scope),
        'lineage': {'session_uuid': SESSION, 'complete': True, 'from_position': [67, 3],
                    'through_position': [81, 12], 'mutations': []},
        'inventory': {'scope': deepcopy(scope), 'actual_original_stack_call': True,
                      'before_position': [81, 12], 'after_position': [81, 13],
                      'before_world_units': units - previous, 'after_world_units': units - previous - collected,
                      'before_slots': before_slots, 'after_slots': after_slots,
                      'attributed_slot_gains': {'40': collected}, 'add_return': True},
        'pickup_receipt': {'scope': deepcopy(scope), 'observed_position': [81, 14], 'units': collected}
    }


def mutation(kind, donor, receiver, units, at=(76, 5)):
    return {'kind': kind, 'donor_uuid': donor, 'receiver_uuid': receiver, 'units': units, 'position': list(at)}


def cases():
    yield 'already_owned_oil_and_exact_new_delta', contact(), 'candidate_for_independent_review'

    partial = contact(collected=1)
    partial['inventory']['before_slots']['40'] = 63
    partial['inventory']['after_slots']['40'] = 64
    partial['inventory']['add_return'] = False
    partial['pickup_receipt'] = None
    yield 'survival_partial_unnotified', partial, 'partial_or_unnotified_insertion_pending'

    partial_with_receipt = deepcopy(partial)
    partial_with_receipt['pickup_receipt'] = contact(collected=1)['pickup_receipt']
    yield 'unexpected_receipt_after_partial_native_add_false', partial_with_receipt, 'receipt_inconsistent_with_default_native_add'

    later = contact(previous=1, collected=1)
    later['lineage']['mutations'].append(mutation('debit', ORIGINAL, None, 1))
    yield 'next_contact_after_prior_partial_debit', later, 'candidate_for_independent_review'

    mixed = contact(4)
    mixed['origin']['units'] = 3
    mixed['lineage']['mutations'].append(mutation('merge', OTHER, ORIGINAL, 1, at=(81, 11)))
    yield 'original_receiver_before_inventory_with_other_source_units', mixed, 'original_receiver_has_mixed_source_units'

    replacement = contact()
    replacement['lineage']['mutations'].append(mutation('merge', ORIGINAL, OTHER, 2))
    for section in (replacement['contact'], replacement['inventory']['scope'], replacement['pickup_receipt']['scope']):
        section['item_uuid'] = OTHER
    yield 'original_spent_as_donor_and_receiver_later_picked_up', replacement, 'contact_not_original_item'

    stale = contact(1, previous=1, collected=0)
    stale['lineage']['mutations'].append(mutation('merge', ORIGINAL, OTHER, 1))
    stale['inventory']['attributed_slot_gains'] = {}
    stale['pickup_receipt'] = None
    yield 'fully_depleted_donor_cannot_be_picked_up_later', stale, 'original_entity_has_no_remaining_units'

    remaining_donor = contact(3, previous=1)
    remaining_donor['lineage']['mutations'].append(mutation('merge', ORIGINAL, OTHER, 1))
    yield 'tracked_donor_remainder_still_original_units', remaining_donor, 'candidate_for_independent_review'

    uncovered = contact()
    uncovered['lineage']['complete'] = False
    yield 'unobserved_world_mutations', uncovered, 'lineage_incomplete_or_inconsistent'

    late_scope = contact()
    late_scope['lineage']['through_position'] = [81, 10]
    yield 'lineage_only_covers_start_of_contact', late_scope, 'lineage_incomplete_or_inconsistent'

    old_run = contact()
    old_run['lineage']['session_uuid'] = str(UUID(int=7))
    yield 'previous_run_same_world_and_timestamps', old_run, 'session_binding_mismatch'

    unknown_gain = contact()
    unknown_gain['inventory']['attributed_slot_gains'] = {'40': 1}
    yield 'same_oil_gain_from_another_call_with_matching_total', unknown_gain, 'slot_gain_is_not_fully_attributed_to_original_call'

    no_gain = contact()
    no_gain['inventory']['after_slots'] = deepcopy(no_gain['inventory']['before_slots'])
    no_gain['inventory']['attributed_slot_gains'] = {}
    yield 'positive_notification_with_zero_retention', no_gain, 'world_debit_and_retained_gain_do_not_match'

    different_slot = contact()
    different_slot['inventory']['after_slots']['40'] = 41
    different_slot['inventory']['after_slots']['3'] = 1
    yield 'total_matches_but_wrong_attributed_slot', different_slot, 'slot_gain_is_not_fully_attributed_to_original_call'

    wrong_item = contact()
    wrong_item['inventory']['scope']['item_uuid'] = OTHER
    yield 'same_item_different_source_add', wrong_item, 'unbound_native_inventory_call'

    wrong_fingerprint = contact()
    wrong_fingerprint['inventory']['scope']['stack_key'] = 'b' * 64
    yield 'same_item_different_tags_or_caps', wrong_fingerprint, 'unbound_native_inventory_call'

    wrong_call = contact()
    wrong_call['pickup_receipt']['scope']['position'] = [81, 2]
    yield 'different_contact_same_tick', wrong_call, 'pickup_receipt_mismatch'

    wrong_order = contact()
    wrong_order['pickup_receipt']['observed_position'] = [81, 11]
    yield 'notification_precedes_inventory_commit', wrong_order, 'pickup_receipt_mismatch'

    later_receipt = contact()
    later_receipt['pickup_receipt']['observed_position'] = [82, 13]
    yield 'unrelated_later_notification', later_receipt, 'pickup_receipt_mismatch'

    missing_slot = contact()
    del missing_slot['inventory']['before_slots']['40']
    yield 'missing_explicit_offhand_slot', missing_slot, None

    bool_count = contact()
    bool_count['pickup_receipt']['units'] = True
    yield 'numeric_boolean_is_not_count', bool_count, None


def run(payload):
    return subprocess.run([sys.executable, '-B', str(AUDIT), '-'], input=payload,
                          capture_output=True, text=True, check=False)


def main():
    results = []
    for name, sample, expected in cases():
        child = run(json.dumps(sample))
        if expected is None:
            assert child.returncode == 2 and not child.stdout, (name, child)
            outcome = 'schema_rejected'
        else:
            assert child.returncode == 0, (name, child.stderr)
            answer = json.loads(child.stdout)
            assert answer['verdict'] == expected and answer['live_credit_added'] == 0, (name, answer)
            assert answer['session_uuid'] == SESSION and answer['original_item_uuid'] == ORIGINAL
            assert answer['contact'] == sample['contact'] and answer['origin_mob_uuid'] == MOB
            outcome = answer['verdict']
        results.append({'case': name, 'verdict': outcome})

    duplicate = run('{"schema":"dynasty-oil-contact-v1","schema":"duplicated"}')
    assert duplicate.returncode == 2 and 'Duplicate JSON field: schema' in duplicate.stderr and not duplicate.stdout
    results.append({'case': 'duplicate_json_keys', 'verdict': 'schema_rejected'})
    print(json.dumps({'scope': 'synthetic_only', 'cases': results}, indent=2))


if __name__ == '__main__':
    main()
