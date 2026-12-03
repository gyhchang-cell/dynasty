"""Review native thrower-directed pickup criteria and the archived oil evidence boundary."""

import argparse
from hashlib import sha256
import json
from zipfile import ZipFile

from general_ecology_gap_audit_20261129 import AUDIT, MAPPED, binding, checked
from general_ecology_saved_origin_join_20261202 import PRIVATE, WORK
from general_fixed_ecology_references_20261129 import ARCHIVE_DIGESTS, BASE_DATA, LEDGER, MC, source_ranges
from general_oil_player_stat_continuity_20261203 import OUTPUT as OIL_STATS, load


OUTPUT = AUDIT / 'general-ecology-thrown-pickup-criterion-custody-candidate-20261203.json'
CRITERIA = {'husbandry/allay_deliver_item_to_player': 'minecraft:thrown_item_picked_up_by_player',
            'nether/distract_piglin': 'minecraft:thrown_item_picked_up_by_entity'}
COMPARATORS = {
    'EA-0021': 'Ecological offered food carries a thrower identity into delayed animal taming. The generic '
               'criterion reads a currently resolvable entity during native pickup and has its own receiver.',
    'EA-0045': 'Villager gift exchange uses intended recipient routing without committed intake evidence. '
               'The two native criteria attribute one live thrown object with different player recipients.',
    'EA-0062': 'Piglin currency admiration and delayed bartering own the offhand process. The advancement '
               'callback is dispatched before the Piglin AI removes a unit from the existing ground stack.',
    'EA-0066': 'Allay current custody and release own the note/liked-player delivery system. '
               'Its generated advancement is an example of the native receipt, with zero new Allay credit.',
    'EA-0088': 'Portal transfer may preserve UUID subject to destination merge. The criteria resolve a live '
               'thrower in the current world, store no item UUID and make no transfer claim.',
}


def fixed_sources():
    pins = [binding(path) for path in (MAPPED, BASE_DATA)]
    checked(all(bound['sha256'] == ARCHIVE_DIGESTS[path] for bound, path in zip(pins, (MAPPED, BASE_DATA))), pins)
    with ZipFile(MAPPED) as archive:
        chain = source_ranges(archive, {
            MC + 'world/entity/item/ItemEntity.java': [(81, 92), (298, 335), (343, 365), (404, 410)],
            MC + 'world/entity/player/Player.java': [(634, 654)],
            MC + 'world/entity/Entity.java': [(1819, 1831)],
            MC + 'world/entity/ai/behavior/BehaviorUtils.java': [(88, 97)],
            MC + 'world/entity/LivingEntity.java': [(2777, 2788)],
            MC + 'server/level/ServerPlayer.java': [(1694, 1701)],
            MC + 'world/entity/Mob.java': [(555, 565)],
            MC + 'world/entity/monster/piglin/Piglin.java': [(373, 376)],
            MC + 'world/entity/monster/piglin/PiglinAi.java': [(221, 245), (255, 264)],
            MC + 'advancements/critereon/PickedUpItemTrigger.java': [(23, 34), (46, 59)],
            MC + 'advancements/critereon/ItemPredicate.java': [(65, 90)],
            MC + 'advancements/CriterionProgress.java': [(17, 29), (40, 46)],
        })
    definitions = {}
    with ZipFile(BASE_DATA) as pack:
        for key, trigger in CRITERIA.items():
            member = f'data/minecraft/advancements/{key}.json'
            raw = pack.read(member)
            location = key.partition('/')[2]
            definition = json.loads(raw)['criteria'][location]
            checked(definition['trigger'] == trigger, definition)
            definitions[key] = {'member': member, 'sha256': sha256(raw).hexdigest(), 'criterion': definition}
    return {'source_archives': pins, 'native_source_spans': chain, 'actual_vanilla_criteria_consumers': definitions}


def saved_scope():
    old = load(OIL_STATS)
    owner = old['recorded_damage_player_uuid']
    scanned = {}
    for label, world in (('historical_live_copy', WORK / 'live-run1/world'),
                         ('checkpoint_handoff', WORK / 'static-handoff-20261024/world'),
                         ('later_pinned_private_copy', PRIVATE)):
        path = world / 'advancements' / f'{owner}.json'
        doc = load(path)
        relevant = {key: doc[f'minecraft:{key}'] for key in CRITERIA if f'minecraft:{key}' in doc}
        checked(not relevant, path)
        scanned[label] = {'file': binding(path), 'total_advance_entries': len(doc),
                          'relevant_advancements_present': relevant}
    return {'source_player_binding': binding(OIL_STATS), 'recorded_damage_uuid': owner,
            'source_drop_uuid_count_reused': len(old['real_original_unit_drops']), 'advancement_snapshots': scanned}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--verify', action='store_true')
    args = parser.parse_args()
    ledger = load(LEDGER)
    compare = {row['id']: {'semantic_key': row['semantic_key'], 'scope_comparison': COMPARATORS[row['id']]}
               for row in ledger['accepted'] if row['id'] in COMPARATORS}
    checked(compare.keys() == COMPARATORS.keys(), compare)
    receipt = {
        'stage': 'AUTHOR_COMPARATOR_THROWER_DIRECTED_PICKUP_CRITERION_RECEIPT',
        'date_asia_shanghai': '2026-12-03', 'fixed_native_mechanism': fixed_sources(), 'archived_player_scope': saved_scope(),
        'dedup': {'ledger': binding(LEDGER), 'formal_count': ledger['independently_accepted'], 'comparisons': compare},
        'mechanism': [
            'The item target gates player eligibility. The distinct Thrower field resolves an actual entity '
            'in the current ServerLevel for the two criteria. A living receiver credits a ServerPlayer '
            'thrower through BY_ENTITY; a picking ServerPlayer calls its superclass then can credit the '
            'picking player through BY_PLAYER with the thrower as counterpart.',
            'The player criterion samples the loose object stack after the add/notification path. A partial '
            'vanilla insertion can expose the remainder, and a full insertion restores the accepted count '
            'after discard before this callback. Piglin invokes the criterion before the AI removes its portion. '
            'Neither ordering serializes the loose entity UUID, destination slot or acknowledged unit transfer. '
            'The persisted criterion stores obtained time.',
            'Actual vanilla Allay delivery and distracting an adult Piglin use these opposed directions. '
            'Treat them as consumers of one attributed pickup mechanism. Normal spawnAtLocation does not '
            'populate Thrower from the source entity or the damage-causing player. No old oil pickup is '
            'assigned based on source affiliation, archived advancement state or the generic call.',
        ],
        'proposal_boundary': 'At most one generic live thrower and receiver attribution candidate. It '
                             'supports the original-item evidence boundary without producing a pickup receipt.',
        'native_births': '24/30', 'same_uuid_pickups': '9/10', 'formal_credit_added': 0,
        'native_credit_added': 0, 'game_or_java_starts': 0,
    }
    rendered = json.dumps(receipt, ensure_ascii=False, indent=2) + '\n'
    if args.verify:
        checked(OUTPUT.read_text() == rendered, OUTPUT)
    else:
        with OUTPUT.open('x', encoding='utf-8') as handle:
            handle.write(rendered)
    print('verified two native thrown-pickup criteria and three archived player advancement snapshots')


if __name__ == '__main__':
    main()
