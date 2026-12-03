"""Join archived coin UUIDs to persisted thrower, player slot and item-stat endpoints."""

import argparse
from hashlib import sha256
import importlib.util
from itertools import combinations
import json
from zipfile import ZipFile

from general_ecology_gap_audit_20261129 import AUDIT, MAPPED, ROOT, binding, checked
from general_ecology_item_pickup_target_reservation_20261203 import OUTPUT as PRIOR_COIN
from general_ecology_private_jar_birth_inputs_20261202 import OUTPUT as PRIVATE_JAR
from general_ecology_runtime04_release_habitat_branches_20261202 import switch_decoder
from general_ecology_runtime04_six_candidate_trace_20261202 import RUNTIME
from general_ecology_saved_origin_join_20261202 import NBT_READER, PRIVATE, WORK, base_actors, region_records, uid
from general_fixed_ecology_references_20261129 import ARCHIVE_DIGESTS, FORGE, MC, source_ranges
from general_oil_player_stat_continuity_20261203 import OUTPUT as PRIOR_STATS, load, locate_at_offset


OUTPUT = AUDIT / 'general-ecology-coins-thrower-player-slot-and-merge-endpoints-20261203.json'
COIN = 'dynasty:copper_coin'
REGION = 'entities/r.-6.-3.mca'
ANCHOR = [-168, -85]


def fixed_routes():
    mapped = binding(MAPPED)
    checked(mapped['sha256'] == ARCHIVE_DIGESTS[MAPPED], MAPPED)
    with ZipFile(MAPPED) as archive:
        source = source_ranges(archive, {
            MC + 'world/inventory/AbstractContainerMenu.java': [(487, 491)],
            MC + 'world/inventory/InventoryMenu.java': [(79, 95)],
            MC + 'world/entity/player/Player.java': [(634, 654)],
            MC + 'server/level/ServerPlayer.java': [(1526, 1544)],
            FORGE + 'common/ForgeHooks.java': [(383, 397)],
            MC + 'world/item/Item.java': [(416, 416), (431, 438)],
            MC + 'world/entity/item/ItemEntity.java': [(202, 268), (298, 335), (343, 365)],
            MC + 'world/level/block/entity/HopperBlockEntity.java': [(214, 226)],
        })
    sealed = load(PRIVATE_JAR)['exact_private_jar']
    path = ROOT / sealed['path']
    checked(binding(path) == sealed, path)
    member = 'com/dynasty/DynastyItems.class'
    with ZipFile(path) as z:
        raw = z.read(member)
    decoded = {m['name']: m for m in switch_decoder()(raw, {'<clinit>', 'basic', 'lambda$basic$0'})['selected_methods']}
    instructions = decoded['<clinit>']['instructions']
    index, = [i for i, op in enumerate(instructions) if op.get('resolved') == 'copper_coin']
    registration = instructions[index:index + 3]
    checked([op['resolved']['name'] for op in registration[1:]] == ['basic', 'COPPER_COIN'], registration)
    factory = decoded['lambda$basic$0']['instructions']
    checked([op['opcode'] for op in factory] == ['new', 'dup', 'new', 'dup', 'invokespecial', 'invokespecial', 'areturn']
            and [r.get('resolved') for r in factory if r['opcode'] == 'new'] ==
            ['net/minecraft/world/item/Item', 'net/minecraft/world/item/Item$Properties'], factory)
    return {'pinned_mapped_source': mapped, 'source_spans': source, 'sealed_coin_registration': {
        'jar': sealed, 'member': member, 'member_sha256': sha256(raw).hexdigest(),
        'registration': registration, 'factory': factory, 'unmodified_default_item_stack_limit': 64,
    }}


def snapshots(profile, nbt):
    private = load(PRIOR_STATS)['saved_statistics']
    result = {}
    for label, world in (('archived_live', WORK / 'live-run1/world'),
                         ('unchanged_copy', WORK / 'static-handoff-20261024/world'), ('later_private', PRIVATE)):
        player = world / 'playerdata' / f'{profile}.dat'
        prior_player = player.with_suffix('.dat_old')
        stats = world / 'stats' / f'{profile}.json'
        level = world / 'level.dat'
        stat_data = load(stats)['stats']
        checked(binding(stats) == private[label]['file'] and binding(level) == private[label]['level_file'], label)
        current = nbt.read(player)
        earlier = nbt.read(prior_player)
        def coin_slots(actor):
            return [row for row in actor['Inventory'] if row['id'] == COIN]
        result[label] = {'stats': binding(stats), 'level': binding(level), 'saved_tick': nbt.read(level)['Data']['Time'],
                         'stat_dropped': stat_data.get('minecraft:dropped', {}).get(COIN, 0),
                         'stat_picked_up': stat_data.get('minecraft:picked_up', {}).get(COIN, 0),
                         'current_player': binding(player), 'current_coin_slots': coin_slots(current),
                         'previous_player': binding(prior_player), 'previous_coin_slots': coin_slots(earlier)}
    checked([item['stat_dropped'] for item in result.values()] == [0, 0, 64]
            and [item['stat_picked_up'] for item in result.values()] == [63, 63, 63], result)
    new = result['later_private']
    checked(not new['current_coin_slots'] and len(new['previous_coin_slots']) == 1
            and new['previous_coin_slots'][0]['Slot'] == 20
            and new['previous_coin_slots'][0]['Count'] == 64, new)
    return result


def loose_entities(profile, prior_coin, nbt):
    file = PRIVATE / REGION
    bound, chunks = region_records(file, PRIVATE, nbt.Nbt)
    packet, entities = next((p, e) for p, e in chunks if p['chunk'] == ANCHOR)
    result = []
    for address, actor in base_actors(entities):
        stack = actor.get('Item', {})
        if actor['id'] != 'minecraft:item' or stack.get('id') != COIN:
            continue
        result.append({'uuid': uid(actor['UUID']), 'pos': actor['Pos'], 'stack_nbt': stack, 'age': actor['Age'],
                       'pickup_delay': actor['PickupDelay'], 'owner': uid(actor['Owner']) if 'Owner' in actor else None,
                       'thrower': uid(actor['Thrower']) if 'Thrower' in actor else None, 'nbt_index': address})
    targets = [a for a in result if a['owner'] == profile]
    before = prior_coin['archived_save_evidence']['retained_fixture_worlds']['later_private']['saved_targeted_actors']
    checked(len(result) == 4 and {a['uuid'] for a in targets} == {a['uuid'] for a in before}, result)
    tossed, = [a for a in result if a['thrower'] == profile]
    checked(tossed['owner'] is None and tossed['stack_nbt'] == {'id': COIN, 'Count': 64}
            and all(a['thrower'] is None for a in targets), tossed)
    pairs = []
    for a, b in combinations(result, 2):
        total = a['stack_nbt']['Count'] + b['stack_nbt']['Count']
        checked(total > 64, (a, b))
        pairs.append({'uuids': [a['uuid'], b['uuid']], 'equal_player_targets': a['owner'] == b['owner'],
                      'combined_count': total, 'native_merge_possible_at_saved_stack_counts': False})
    return {'region': bound, 'packet': packet, 'four_coin_entities': result,
            'separate_full_stack_with_qa_thrower': tossed['uuid'], 'pair_checks_at_saved_counts': pairs}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--verify', action='store_true')
    args = parser.parse_args()
    spec = importlib.util.spec_from_file_location('coin_history_nbt', NBT_READER)
    nbt = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(nbt)
    profile = load(PRIOR_STATS)['recorded_damage_player_uuid']
    prior_coin = load(PRIOR_COIN)
    client = RUNTIME / 'native-client-inputs.jsonl'
    recorded = prior_coin['archived_save_evidence']['unmatched_client_inventory_throw']
    checked(binding(client) == recorded['file'] and locate_at_offset(client, recorded['raw']) == recorded['event'], client)
    outcome = load(RUNTIME / 'outcome.json')
    checked(outcome['evidence_sha256'][client.name] == recorded['file']['sha256'], client)
    receipt = {
        'stage': 'SAVED_COPPER_COIN_OWNER_AND_THROWER_DIFFERENTIAL', 'date_asia_shanghai': '2026-12-03',
        'previous_coin_and_oil_boundaries': [binding(PRIOR_COIN), binding(PRIOR_STATS)], 'qa_profile': profile,
        'archived_client_click': recorded, 'player_slot_stat_endpoints': snapshots(profile, nbt),
        'single_region_relevant_item_entities': loose_entities(profile, prior_coin, nbt), 'fixed_routes': fixed_routes(),
        'findings': [
            'The client requested THROW for 64 coins in menu slot 20. The previous private player slot '
            'has the same 64 coins, the saved final inventory has no coin stack, and the dropped stat '
            'increases by 64. The picked-up counter remains 63. ServerPlayer can award the dropped '
            'stat before the Forge toss event decides whether to add the world entity. The click and '
            'stat do not capture the UUID returned by drop.',
            'One separate saved 64-stack carries the QA player as Thrower, with no Owner target. It '
            'matches the default click path more closely than the three Owner-targeted stacks. All '
            'four have distinct raw NBT UUIDs. The three reserved stacks have 60, 62 and 64 units '
            'and no Thrower. The standard loose merge keeps the receiver fields and requires equal '
            'targets. At these saved endpoints every pair also exceeds the stack limit.',
            'These observations prove the coin paths are separate saved objects and the full ordinary '
            'thrower stack remains on disk at this endpoint. They do not prove that the full stack is the '
            'unique UUID created by the earlier click. No logged positive attribution demonstrates '
            'a partial insertion, historical count restoration or intermediate merge. A direct merge '
            'between the unlike targets is excluded while those targets are in force. Hopper or Forge '
            'transfers can change custody without updating the player pickup statistic.',
        ],
        'native_births': '24/30', 'same_uuid_pickups': '9/10', 'formal_credit_added': 0,
        'native_credit_added': 0, 'game_or_java_starts': 0,
    }
    rendered = json.dumps(receipt, ensure_ascii=False, indent=2) + '\n'
    if args.verify:
        checked(OUTPUT.read_text() == rendered, OUTPUT)
    else:
        with OUTPUT.open('x', encoding='utf-8') as handle:
            handle.write(rendered)
    print('verified one separate 64-coin thrower stack, three reserved UUIDs and unchanged pickup stat')


if __name__ == '__main__':
    main()
