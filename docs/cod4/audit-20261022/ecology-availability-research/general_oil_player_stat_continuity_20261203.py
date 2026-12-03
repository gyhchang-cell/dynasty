"""Join frozen live-run1 pickup events to all persisted counters for the QA profile."""

import argparse
from collections import Counter
import importlib.util
import json
from zipfile import ZipFile

from general_ecology_gap_audit_20261129 import AUDIT, MAPPED, binding, checked
from general_ecology_saved_origin_join_20261202 import NBT_READER, PRIVATE, WORK
from general_fixed_ecology_references_20261129 import ARCHIVE_DIGESTS, MC, source_ranges
from general_oil_historical_field_join_20261129 import BASE, OIL, record


OUTPUT = AUDIT / 'general-lantern-oil-player-stat-continuity-20261203.json'
PREVIOUS = AUDIT / 'general-oil-historical-player-slot-join-20261129.json'
LAST = AUDIT / 'general-lantern-oil-last-uuid-window-604886-605086-20261123.json'
ACCEPTANCE = BASE / 'proof-review-receipt.json'
MANIFEST = BASE.parent / 'saved-world-checkpoint-manifest.json'


def load(file):
    return json.loads(file.read_bytes())


def locate_at_offset(path, expected):
    with path.open('rb') as stream:
        stream.seek(expected['byte_offset'])
        raw = stream.readline()
    checked(record(expected['line'], expected['byte_offset'], raw) == expected, expected)
    return json.loads(raw)


def read_events(prior, latest_oil_tick):
    path = BASE / 'events.jsonl'
    checked(binding(path) == prior['events']['source'], path)
    actor = prior['qa_player']
    origins = []
    for row in prior['events']['origin_rows']:
        original = locate_at_offset(path, row['raw'])
        match, = [drop for drop in original['drops'] if drop['item'] == OIL]
        checked(match == row['original_loot'] and original['owner'] == actor
                and original['actual_player_damage'] is True, row['raw'])
        origins.append({'entity_uuid': match['entity_uuid'], 'drop_stack_count': match['count'],
                        'source_mob_uuid': original['uuid'], 'damage_player_uuid': original['owner'],
                        'ownership_from_this_event': 'damage_source_only', 'death_game_tick': original['game_tick'],
                        'raw': row['raw']})
    uuids = {row['entity_uuid'] for row in origins}
    checked(len(uuids) == len(origins) == 9, origins)

    # Compare aggregate native stat credits. Preserve the existing acceptance judgments for the other materials.
    units, receivers = Counter(), Counter()
    latest_by_type, matches = {}, []
    offset = 0
    with path.open('rb') as stream:
        for number, raw in enumerate(stream, 1):
            if b'"native_item_pickup"' in raw:
                event = json.loads(raw)
                checked(event['kind'] == 'native_item_pickup' and event['count'] >= 0, number)
                item, tick = event['item'], event['game_tick']
                units[item] += event['count']
                receivers[event['player']] += 1
                if item == OIL or event.get('pickup_item_entity_uuid') in uuids:
                    matches.append(record(number, offset, raw))
                if event['count'] and tick > latest_oil_tick:
                    latest_by_type[item] = {'raw': record(number, offset, raw), 'game_tick': tick,
                                            'units_in_event': event['count'], 'receiver': event['player']}
            offset += len(raw)
    checked(receivers == {actor: 856} and len(units) == 42 and sum(units.values()) == 1166
            and not matches and OIL not in units, (receivers, matches))
    return origins, units, latest_by_type


def verify_saved_stats(actor, all_units, prior):
    spec = importlib.util.spec_from_file_location('oil_saved_stats_nbt', NBT_READER)
    nbt = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(nbt)
    originals = WORK / 'live-run1/world'
    frozen_copy = WORK / 'static-handoff-20261024/world'
    rel = f'stats/{actor}.json'
    pins = load(MANIFEST)['files']
    snapshots = {}
    counters = {}
    for name, root in (('archived_live', originals), ('unchanged_copy', frozen_copy), ('later_private', PRIVATE)):
        f = root / rel
        path = root / 'level.dat'
        checked(f.resolve() == f and path.resolve() == path and list(f.parent.glob('*.json')) == [f], f)
        level = nbt.read(path)
        registered = level['fml']['Registries']['minecraft:item']
        item, = [entry for entry in registered['ids'] if entry['K'] == OIL]
        checked(item['V'] == 1264 and all(
            all(OIL not in str(entry) for entry in registered[key]) for key in ('aliases', 'blocked', 'overrides')), path)
        stats = load(f)
        picked = stats['stats']['minecraft:picked_up']
        checked(OIL not in picked and all(isinstance(v, int) and v > 0 for v in picked.values()), f)
        counters[name] = picked
        snapshots[name] = {'file': binding(f), 'level_file': binding(path), 'world_saved_time': level['Data']['Time'],
                           'recorded_player': actor, 'stat_format_data_version': stats['DataVersion'],
                           'oil_item_active_registry_number': item['V'], 'picked_up_types': len(picked),
                           'oil_stat_present_in_json': False, 'oil_stat_effective_default': 0}
    checked(snapshots['archived_live']['file'] == prior['other_actual_records']['native_stat_snapshot']['source']
            and snapshots['unchanged_copy']['file']['sha256'] ==
            snapshots['archived_live']['file']['sha256'] == pins[rel], rel)
    checked(counters['archived_live'] == counters['unchanged_copy'] == all_units, rel)
    changed = {i: [old, counters['later_private'].get(i)] for i, old in sorted(all_units.items())
               if old != counters['later_private'].get(i)}
    checked(counters['later_private'].keys() == all_units.keys() and changed == {'minecraft:feather': [7, 9]},
            changed)
    return snapshots, changed


def native_paths():
    src = binding(MAPPED)
    checked(src['sha256'] == ARCHIVE_DIGESTS[MAPPED], MAPPED)
    with ZipFile(MAPPED) as archive:
        excerpts = source_ranges(archive, {
            MC + 'world/entity/item/ItemEntity.java': [(343, 364)],
            MC + 'stats/StatsCounter.java': [(9, 29)],
            MC + 'stats/ServerStatsCounter.java': [(41, 62), (76, 112), (124, 126), (146, 166)],
            MC + 'server/level/ServerPlayer.java': [(1039, 1048)],
            MC + 'server/players/PlayerList.java': [(330, 342), (643, 648), (792, 803)],
        })
    return {'archive': src, 'spans': excerpts}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--verify', action='store_true')
    args = parser.parse_args()
    previous = load(PREVIOUS)
    last = load(LAST)
    selected = last['original']
    last_tick = selected['last_positive_tick']
    checked(last_tick == 604886, LAST)
    accepted = load(ACCEPTANCE)
    oil, = (row for row in accepted['rows'] if row['id'] == 'lantern_oil')
    checked(oil['status'] == 'PENDING_NO_EXACT_NATIVE_PICKUP' and accepted['pass'] == 9 and accepted['fail'] == 0
            and accepted['pending'] == 1, ACCEPTANCE)
    origins, units, late = read_events(previous, last_tick)
    snaps, changed = verify_saved_stats(previous['qa_player'], units, previous)
    late_phantom = late['minecraft:phantom_membrane']
    checked(late_phantom['game_tick'] == 716384
            and late_phantom['game_tick'] > last_tick and units['minecraft:phantom_membrane'] == 63, late_phantom)
    checked(max(row['death_game_tick'] for row in origins) < last_tick, origins)
    output = {
        'stage': 'READ_ONLY_HISTORICAL_PLAYER_PICKUP_STATS_CONTINUITY',
        'date_asia_shanghai': '2026-12-03',
        'historical_event_archive': previous['events']['source'], 'prior_item_uuid_audit': binding(PREVIOUS),
        'last_known_live_uuid_window': binding(LAST), 'original_acceptance': binding(ACCEPTANCE),
        'retained_world_checkpoint_manifest': binding(MANIFEST), 'recorded_damage_player_uuid': previous['qa_player'],
        'real_original_unit_drops': origins, 'oil_pickup_event_matching_either_original_uuid_or_item_count': 0,
        'matching_original_oil_receiver': None, 'matching_original_oil_slot': None,
        'pickups_event_and_persisted_totals': dict(sorted(units.items())), 'picked_units': sum(units.values()),
        'item_types': len(units), 'latest_positive_controls_after_t604886': late, 'saved_statistics': snaps,
        'stat_changes_from_historical_to_retained_private_file': changed,
        'mapped_native_paths': native_paths(),
        'findings': [
            'All 1,166 units across 42 types in 856 pickup records reconcile to the actual live-run1 player '
            'statistics. There is a later positive control at tick 716384 for phantom membrane, 111,498 ticks '
            'after the last retained live original-oil reference. Its cumulative 63 units match the saved table.',
            'The QA player saved no positive normal lantern-oil pickup statistic. A nonzero ordinary player '
            'pickup increments the statistic by the actual stack decrement. A canceled contact, zero transfer '
            'or a storage route bypassing this award may leave the same statistic.',
            'Zero saved ordinary pickup units is corroboration scoped to this player and persistence points. '
            'It cannot distinguish a touch attempt from no contact, establish another holder or prove a '
            'specific pickup was actively rejected. The damage source UUID identifies the real killer only.',
            'The later private file differs by two feather units in this table and still has no oil. This '
            'compares stored endpoint files. No exact-byte claim is made about the intermediate stats file at '
            'the runtime-04 readiness digest, which differs from both retained files.',
        ],
        'native_counts_retained': {'births': '24/30', 'same_uuid_material_pickup': '9/10'},
        'game_or_java_started': False, 'native_or_formal_credit_added': 0,
    }
    rendered = json.dumps(output, ensure_ascii=False, indent=2) + '\n'
    if args.verify:
        checked(OUTPUT.read_text() == rendered, OUTPUT)
    else:
        with OUTPUT.open('x') as stream:
            stream.write(rendered)
    print('verified 856 pickup records, 42 saved stats keys and all nine unresolved lantern-oil origins')


if __name__ == '__main__':
    main()
