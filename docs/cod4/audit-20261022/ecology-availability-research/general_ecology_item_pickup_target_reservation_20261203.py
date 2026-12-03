"""Read owner-target reservation and the real target-bearing saved Dynasty coin actors."""

import argparse
from collections import Counter
import importlib.util
import json
from zipfile import ZipFile

from general_ecology_gap_audit_20261129 import AUDIT, MAPPED, binding, checked
from general_ecology_runtime04_six_candidate_trace_20261202 import RUNTIME, raw_rows
from general_ecology_saved_origin_join_20261202 import NBT_READER, PRIVATE, WORK, base_actors, region_records, uid
from general_ecology_thrown_pickup_criteria_20261203 import OUTPUT as THROWER
from general_fixed_ecology_references_20261129 import ARCHIVE_DIGESTS, FORGE, LEDGER, MC, source_ranges
from general_oil_player_stat_continuity_20261203 import OUTPUT as OIL_STATS, load


OUTPUT = AUDIT / 'general-ecology-pickup-target-reservation-and-coin-nbt-candidate-20261203.json'
COMPARATORS = {
    'EA-0021': 'An offering records its thrower as ecological reward beneficiary. The owner target '
               'instead restricts normal playerTouch consumption and is persisted independently.',
    'EA-0045': 'A villager routes an unbound gift toward the chosen recipient. The GiveCommand fallback '
               'sets a UUID that later playerTouch explicitly requires.',
    'EA-0057': 'The source-player kill attribution affects whether a Wither Rose is placed or dropped. '
               'This handling checks a separate persisted target on a loose object after it is spawned.',
    'EA-0088': 'Dimension-transfer reconstruction and immediate merge preserve or consume the object '
               'identity. Merge target equality supports the reservation reference and gains zero credit.',
}


def fixed_sources():
    pinned = binding(MAPPED)
    checked(pinned['sha256'] == ARCHIVE_DIGESTS[MAPPED], pinned)
    with ZipFile(MAPPED) as archive:
        chain = source_ranges(archive, {
            MC + 'server/commands/GiveCommand.java': [(34, 66)],
            FORGE + 'common/ForgeHooks.java': [(382, 398)],
            MC + 'world/entity/player/Player.java': [(634, 653)],
            MC + 'world/entity/player/Inventory.java': [(238, 278)],
            MC + 'world/inventory/AbstractContainerMenu.java': [(487, 492)],
            MC + 'world/entity/item/ItemEntity.java': [(81, 92), (218, 268), (298, 338), (343, 365), (404, 410)],
            MC + 'world/entity/Mob.java': [(535, 546), (555, 565)],
            MC + 'world/level/block/entity/HopperBlockEntity.java': [(178, 195), (214, 226), (331, 335)],
        })
    return {'fixed_archive': pinned, 'source_members': chain}


def snapshots():
    scope = load(OIL_STATS)
    private_profile = scope['recorded_damage_player_uuid']
    spec = importlib.util.spec_from_file_location('targeted_drop_nbt', NBT_READER)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    result = {}
    worlds = {'earlier_live': WORK / 'live-run1/world', 'earlier_checkpoint': WORK / 'static-handoff-20261024/world',
              'later_private': PRIVATE}
    for label, world in worlds.items():
        counts = Counter()
        drops = []
        pins = []
        for path in sorted(world.glob('**/entities/r.*.*.mca')):
            region, chunks = region_records(path, world, module.Nbt)
            pins.append(region)
            for packet, entities in chunks:
                for address, actor in base_actors(entities):
                    if actor['id'] != 'minecraft:item':
                        continue
                    owner = actor.get('Owner')
                    thrower = actor.get('Thrower')
                    counts[bool(owner), bool(thrower)] += 1
                    if owner:
                        drops.append({'uuid': uid(actor['UUID']), 'owner_target': uid(owner),
                                      'thrower': uid(thrower) if thrower is not None else None,
                                      'count': actor['Item']['Count'], 'item_id': actor['Item']['id'],
                                      'position': actor['Pos'], 'age': actor['Age'], 'lifespan': actor['Lifespan'],
                                      'delay': actor['PickupDelay'], 'entity_path': address, 'saved_packet': packet})
        expected = {(False, False): 81, (False, True): 13}
        if label == 'later_private':
            expected = {(False, False): 141, (False, True): 22, (True, False): 3}
        checked(counts == expected and len(drops) == expected.get((True, False), 0), (label, counts))
        if drops:
            checked(all(r['owner_target'] == private_profile and r['item_id'] == 'dynasty:copper_coin'
                        and r['thrower'] is None and r['delay'] == 0 and r['lifespan'] == 6000 for r in drops)
                    and sorted(row['count'] for row in drops) == [60, 62, 64], drops)
        result[label] = {'bounded_level_file': binding(world / 'level.dat'), 'region_bindings': pins,
                         'pickup_target_and_thrower_counts': [
                             {'has_target': target, 'has_thrower': thrower, 'count': n}
                             for (target, thrower), n in sorted(counts.items())], 'saved_targeted_actors': drops}
    inputs = RUNTIME / 'native-client-inputs.jsonl'
    row, raw = next((r, a) for r, a in raw_rows(inputs, {'native_inventory_throw'}) if r['item'] == 'dynasty:copper_coin')
    checked(row['count'] == 64 and row['slot'] == 20, raw)
    return {'companioned_qa_player_scope': binding(OIL_STATS), 'retained_fixture_worlds': result,
            'unmatched_client_inventory_throw': {'file': binding(inputs), 'event': row, 'raw': raw}}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--verify', action='store_true')
    args = parser.parse_args()
    ledger = load(LEDGER)
    dedup = {r['id']: {'semantic_key': r['semantic_key'], 'separate_boundary': COMPARATORS[r['id']]}
             for r in ledger['accepted'] if r['id'] in COMPARATORS}
    checked(dedup.keys() == COMPARATORS.keys(), dedup)
    receipt = {
        'stage': 'AUTHOR_CANDIDATE_PERSISTED_PLAYER_PICKUP_TARGET_RESERVATION', 'date_asia_shanghai': '2026-12-03',
        'fixed_producer_and_consumers': fixed_sources(), 'archived_save_evidence': snapshots(),
        'dedup': {'ledger': binding(LEDGER), 'formal_count': ledger['independently_accepted'],
                  'comparators': dedup, 'separate_thrower_attribution_candidate': binding(THROWER)},
        'mechanism': [
            'GiveCommand tries inventory placement first. If an item remains and toss returns a loose '
            'entity, it sets zero delay and an exact player target on that returned object. Forge toss '
            'admission is a prior request and can be canceled separately. The fake animation item of '
            'the fully inserted branch never becomes eligible for normal pickup.',
            'Vanilla playerTouch with zero delay accepts an unbound target or that exact player UUID. '
            'The target persists in Owner. Merge requires equal targets even when thrower differs. '
            'The winner keeps its existing thrower; the native routine changes stack, delay and age '
            'but does not copy another item entity’s thrower or UUID.',
            'Ordinary mob equipment pickup and the native hopper loose-entity route apply their own '
            'predicates without evaluating target or thrower. An owner-tagged entity is therefore '
            'limited at native playerTouch, without an exclusive claim over every custody route.',
            'Three later saved Dynasty coin entities have the exact profile UUID under Owner and no '
            'Thrower. The producer is not observed. The one raw client THROW input names a count of 64. '
            'Default native handling for that click requests a toss with the player as Thrower and sets '
            'no pickup target. Matching the item name and count alone does not identify a saved actor '
            'or establish any source-to-slot pickup.',
        ],
        'proposal_boundary': 'At most one existing owner-target reservation reference, contingent on independent '
                             'semantic review. This is about admission of consumption, separate from who receives '
                             'a thrower-based criterion. The coin control adds no oil pickup or birth acceptance.',
        'native_births': '24/30', 'same_uuid_pickups': '9/10', 'formal_credit_added': 0,
        'native_credit_added': 0, 'game_or_java_starts': 0,
    }
    encoded = json.dumps(receipt, ensure_ascii=False, indent=2) + '\n'
    if args.verify:
        checked(OUTPUT.read_text() == encoded, OUTPUT)
    else:
        with OUTPUT.open('x', encoding='utf-8') as handle:
            handle.write(encoded)
    print('verified player pickup reservation and three distinct Owner-only Dynasty coin entities')


if __name__ == '__main__':
    main()
