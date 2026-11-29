"""Exercise same-UUID oil proof rules with synthetic Forge 47.4.10 contacts.

Run with python3 -B. The fixture neither parses old logs nor awards live credit.
Slot snapshots contain counts of the source's exact item and stack identity.
"""

from dataclasses import dataclass, replace
import json


MAIN_AND_OFFHAND = (*range(36), 40)


@dataclass(frozen=True)
class Contact:
    original_item: str
    player: str
    dimension: str
    tick: int
    sequence: int
    stack_identity: str


@dataclass(frozen=True)
class DropOrigin:
    original_item: str
    dimension: str
    admitted_tick: int
    stack_identity: str
    from_living_natural_source: bool


def native_add_for_undamaged_stack(count, available_capacity, instabuild):
    """Model the final-iteration return from Inventory.add and its resulting stack."""
    inserted = min(count, available_capacity)
    remainder = count - inserted
    if remainder == 0:
        return True, inserted, 0
    # With space exhausted, the last addResource iteration makes no progress.
    if instabuild:
        return True, inserted, 0
    return False, inserted, remainder


def classify(source, inventory_scope, receipt_scope, *, origin,
             expected_player, exact_item_stack_reached_add, before_stack, after_stack,
             slot_before, slot_after, receipt_count):
    """Check one contact with adjacent snapshots around the actual native add call."""
    if (not origin.from_living_natural_source or origin.original_item != source.original_item
            or origin.dimension != source.dimension or origin.stack_identity != source.stack_identity
            or origin.admitted_tick > source.tick):
        return 'unbound_natural_source'
    if source.player != expected_player or inventory_scope != source:
        return 'wrong_contact_identity'
    if not exact_item_stack_reached_add:
        return 'no_attributable_native_inventory_call'
    if set(slot_before) != set(MAIN_AND_OFFHAND) or set(slot_after) != set(MAIN_AND_OFFHAND):
        return 'incomplete_main_or_offhand_snapshot'
    deltas = [slot_after[slot] - slot_before[slot] for slot in MAIN_AND_OFFHAND]
    inserted = sum(deltas)
    if min(deltas) < 0 or inserted < 0 or not 0 <= after_stack <= before_stack:
        return 'inconsistent_transaction'
    removed = before_stack - after_stack
    if removed != inserted:
        return 'world_stack_debit_differs_from_destination_gain'
    if receipt_scope is None:
        return 'insertion_without_required_native_receipt'
    if receipt_scope != source:
        return 'wrong_receipt_contact_identity'
    if not (inserted > 0 and type(receipt_count) is int and receipt_count == inserted):
        return 'invalid_or_inconsistent_receipt_amount'
    return 'eligible_for_independent_live_review'


def run_fixtures():
    source = Contact('original-oil', 'saved-player', 'minecraft:overworld', 604900, 1,
                     'dynasty:lantern_oil|plain')
    origin = DropOrigin(source.original_item, source.dimension, source.tick - 20,
                        source.stack_identity, True)
    results = []
    for name, count, capacity, creative, slot, expected in (
        ('survival_main', 1, 1, False, 3, 'eligible_for_independent_live_review'),
        ('survival_offhand', 1, 1, False, 40, 'eligible_for_independent_live_review'),
        ('survival_partial_without_notification', 2, 1, False, 3,
         'insertion_without_required_native_receipt'),
        ('creative_full_positive_notification', 1, 0, True, 3,
         'world_stack_debit_differs_from_destination_gain'),
        ('creative_partial_overstated_notification', 2, 1, True, 3,
         'world_stack_debit_differs_from_destination_gain'),
    ):
        native_return, inserted, remainder = native_add_for_undamaged_stack(count, capacity, creative)
        before = dict.fromkeys(MAIN_AND_OFFHAND, 0)
        if slot == 40:
            before[40] = 63  # Vanilla merges into an existing offhand stack.
        after = before.copy()
        after[slot] += inserted
        amount = count - remainder if native_return else None
        verdict = classify(source, source, source if native_return else None,
                           origin=origin, expected_player=source.player,
                           exact_item_stack_reached_add=True, before_stack=count,
                           after_stack=remainder, slot_before=before, slot_after=after,
                           receipt_count=amount)
        assert verdict == expected, (name, verdict)
        results.append({'case': name, 'native_add_return': native_return, 'world_remainder': remainder,
                        'native_event_count': amount, 'destination_gain': inserted, 'verdict': verdict})

    before = dict.fromkeys(MAIN_AND_OFFHAND, 0)
    after = before | {3: 1}
    base = dict(origin=origin, expected_player=source.player,
                exact_item_stack_reached_add=True, before_stack=1, after_stack=0,
                slot_before=before, slot_after=after, receipt_count=1)
    for name, receipt, changes, expected in (
        ('later_unrelated_gain', source, {'exact_item_stack_reached_add': False},
         'no_attributable_native_inventory_call'),
        ('wrong_player', replace(source, player='other-player'), {},
         'wrong_receipt_contact_identity'),
        ('merge_receiver', replace(source, original_item='merge-receiver'), {},
         'wrong_receipt_contact_identity'),
        ('different_stack_identity', replace(source, stack_identity='dynasty:lantern_oil|tagged'), {},
         'wrong_receipt_contact_identity'),
        ('elapsed_tick', replace(source, tick=source.tick + 1), {},
         'wrong_receipt_contact_identity'),
        ('second_contact_same_tick', replace(source, sequence=source.sequence + 1), {},
         'wrong_receipt_contact_identity'),
        ('missing_offhand', source, {'slot_after': {k: v for k, v in after.items() if k != 40}},
         'incomplete_main_or_offhand_snapshot'),
        ('canceled_before_inventory_add', None, {'exact_item_stack_reached_add': False},
         'no_attributable_native_inventory_call'),
        ('listener_handled_before_vanilla_add', source, {'exact_item_stack_reached_add': False},
         'no_attributable_native_inventory_call'),
        ('unbound_drop_admission', source, {'origin': replace(origin, from_living_natural_source=False)},
         'unbound_natural_source'),
        ('drop_admitted_after_contact', source, {'origin': replace(origin, admitted_tick=source.tick + 1)},
         'unbound_natural_source'),
        ('world_mismatch', source, {'origin': replace(origin, dimension='minecraft:the_nether')},
         'unbound_natural_source'),
    ):
        verdict = classify(source, source, receipt, **(base | changes))
        assert verdict == expected, (name, verdict)
        results.append({'case': name, 'verdict': verdict})
    return results


if __name__ == '__main__':
    print(json.dumps({'scope': 'synthetic_only', 'live_credit_added': 0,
                      'cases': run_fixtures()}, indent=2))
