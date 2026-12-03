"""Compare archived oil retries with a successful retry using the same observer."""

import argparse
from bisect import bisect_left
from collections import Counter, defaultdict
import json

from general_ecology_gap_audit_20261129 import AUDIT, ROOT, binding, checked, ranges
from general_ecology_oil_lookup_and_chunk_clocks_20261203 import OUTPUT as LOOKUPS, PREFIX
from general_ecology_runtime04_six_candidate_trace_20261202 import OLD, raw_rows
from general_ecology_saved_origin_join_20261202 import ACCEPTANCE, WORK
from general_oil_player_stat_continuity_20261203 import OUTPUT as STATS, load


OUTPUT = AUDIT / 'general-lantern-oil-named-fixture-pickup-controls-20261203.json'
MATERIALS = ACCEPTANCE / 'live-run1/proof-review-receipt.json'
OIL = 'dynasty:lantern_oil'
GALL = 'dynasty:python_gall'
GALL_UUID = '245b642d-965f-49aa-b96b-0d07be78e17c'


def archive_events():
    origins = {}
    pickups = []
    teleports = []
    lookups = defaultdict(list)
    for row, raw in raw_rows(OLD, {'natural_entity_death_drops', 'native_item_pickup',
                                   'observation_teleport_fixture'}):
        kind = row['kind']
        if kind == 'natural_entity_death_drops':
            for drop in row['drops']:
                if 'entity_uuid' in drop:
                    uuid = drop['entity_uuid']
                    checked(uuid not in origins, uuid)
                    origins[uuid] = {'drop': drop, 'death': row, 'raw': raw}
        elif kind == 'native_item_pickup':
            pickups.append({**row, 'raw': raw})
        else:
            reason = row['reason']
            teleports.append({**row, 'raw': raw})
            if reason.startswith(PREFIX):
                lookups[reason.removeprefix(PREFIX)].append(teleports[-1])
    by_item = Counter(origins[uuid]['drop']['item'] for uuid in lookups)
    checked(by_item == {GALL: 1, OIL: 9, 'dynasty:kappa_scale': 15}, by_item)
    checked(len(pickups) == 856 and sum('pickup_item_entity_uuid' in row for row in pickups) == 854, OLD)
    return origins, pickups, teleports, lookups, by_item


def summarize_pickup(row):
    return {name: row.get(name) for name in ('raw', 'game_tick', 'player', 'pickup_item_entity_uuid',
                                             'item', 'count', 'stack')}


def compare_named_fixture(origins, pickups, teleports, lookups, original_stat):
    actor = original_stat['recorded_damage_player_uuid']
    named_receipts = [row for row in pickups if row.get('pickup_item_entity_uuid') in lookups]
    control, = named_receipts
    expected = {r['id']: r for r in load(MATERIALS)['rows']}
    python, = lookups[GALL_UUID]
    originated = origins[GALL_UUID]
    checked(control['pickup_item_entity_uuid'] == GALL_UUID == expected['python_gall']['item_entity_uuid']
            and expected['python_gall']['status'] == 'PASS'
            and expected['python_gall']['source_event_lines'][1:] ==
            [originated['raw']['line'], control['raw']['line']]
            and all(control[k] == originated['drop'][k] for k in ('count', 'stack', 'item'))
            and control['player'] == originated['death']['owner'] == actor
            and control['game_tick'] == python['game_tick'] + 1 == 61807, control)
    confirmed_repeats = [row for row in teleports if 0 < row['game_tick'] - python['game_tick'] < 40
                         and row['reason'] == 'pickup_after_natural_kill' and row['pos'] == python['pos']]
    checked([r['game_tick'] for r in confirmed_repeats] == [61816, 61826, 61836], confirmed_repeats)
    return {
        'accepted_previous_control': expected['python_gall'],
        'full_only_named_lookup': python,
        'same_original_uuid_native_pickup': summarize_pickup(control),
        'retries_to_same_retained_position_after_positive_pickup': confirmed_repeats,
        'death_to_pickup_world_ticks_not_entity_age': control['game_tick'] - originated['death']['game_tick'],
    }


def compare_oil_intervals(origins, pickups, lookups, original_stat, older_lookups):
    positive = [row for row in pickups if row['count'] > 0]
    pos_ticks = [row['game_tick'] for row in positive]
    checked(pos_ticks == sorted(pos_ticks), OLD)
    old_records = {r['original_item_uuid']: r for r in older_lookups['lookups']}
    other_uuids = {r.get('pickup_item_entity_uuid') for r in pickups}
    result = []
    for oil in original_stat['real_original_unit_drops']:
        uuid = oil['entity_uuid']
        death = oil['death_game_tick']
        history = lookups[uuid]
        prior = old_records[uuid]
        start, end = history[0]['game_tick'], history[-1]['game_tick']
        checked(death < start and history[-1]['raw'] == prior['last']['raw'] and
                history[0]['raw'] == prior['first']['raw'] and
                oil['raw'] == origins[uuid]['raw'] and uuid not in other_uuids, uuid)
        # The named retry starts a 40-observer-tick loop. Restrict the comparison to the
        # corresponding 40-game-tick numeric window; this is not a second item readback.
        query_end = end + 40
        before, after = bisect_left(pos_ticks, death), bisect_left(pos_ticks, query_end)
        checked(before == after and 0 < before < len(positive), (uuid, death, query_end))
        co_drops = [drop for drop in origins[uuid]['death']['drops'] if drop['entity_uuid'] != uuid]
        checked(all(drop['item'] == 'minecraft:charcoal' and 'DynastySecondaryDrop:"yin_ember"' in drop['stack']
                    and drop['entity_uuid'] not in other_uuids and drop['entity_uuid'] not in lookups
                    for drop in co_drops), co_drops)
        result.append({
            'original_oil_uuid': uuid, 'death': {'game_tick': death, 'raw': oil['raw']},
            'first_lookup_tick': start, 'last_lookup_tick': end,
            'numeric_pickup_comparison_end_tick_exclusive': query_end,
            'positive_pickup_rows_inside_for_any_item': after - before,
            'preceding_positive_pickup': summarize_pickup(positive[before - 1]),
            'following_positive_pickup': summarize_pickup(positive[after]),
            'same_death_yin_ember_codrops': co_drops,
        })
    checked(len(result) == 9 and sum(len(row['same_death_yin_ember_codrops']) for row in result) == 3, result)
    return result


def build():
    stat = load(STATS)
    loc = load(LOOKUPS)
    input_log = binding(OLD)
    checked(input_log == stat['historical_event_archive'] == loc['sources']['original_observation_log'], OLD)
    obs_pin = loc['sources']['historical_observer_source']['file']
    source = ROOT / obs_pin['path']
    checked(binding(source) == obs_pin, source)
    manifest = OLD.with_name('phase8-inputs-before.json')
    checked(load(manifest)[obs_pin['path']] == obs_pin['sha256'], manifest)
    startup = [{'tick': row['game_tick'], 'raw': raw} for row, raw in raw_rows(OLD, {'start'})]
    checked(len(startup) == 8 and startup[-1]['tick'] == 55566, startup)
    relative = 'src/main/resources/data/dynasty/loot_tables/entities/lantern_ghost.json'
    frozen_loot, workspace_loot = WORK / 'frozen' / relative, ROOT / relative
    base = frozen_loot.read_bytes()
    checked(base == workspace_loot.read_bytes(), relative)
    oil, ember = load(frozen_loot)['pools']
    checked(oil['conditions'][-1]['chance'] == .55 and ember['conditions'][-1]['chance'] == .15, relative)
    origins, pickups, teleports, lookups, count = archive_events()
    return {
        'stage': 'retained_same_uuid_retry_positive_and_oil_window_controls',
        'date_asia_shanghai': '2026-12-03',
        'archived_events': input_log, 'previous_oil_lookup_audit': binding(LOOKUPS),
        'previous_player_stat_audit': binding(STATS), 'prior_acceptance': binding(MATERIALS),
        'pinned_qa_observer': {'file': obs_pin, 'ranges': ranges(source.read_bytes(), [(42, 43), (77, 81), (88, 91)])},
        'retry_and_pickup_runtime_phase': {'manifest': binding(manifest), 'raw_server_start': startup[-1]},
        'fixed_release_loot_inputs': {'archived_file': binding(frozen_loot), 'workspace_match': binding(workspace_loot),
                                      'oil_player_kill_chance': .55, 'ember_player_kill_chance': .15},
        'distinct_uuids_in_named_recovery_fixtures': dict(sorted(count.items())),
        'real_positive_using_same_named_recovery_fixture': compare_named_fixture(
            origins, pickups, teleports, lookups, stat),
        'oil_interval_controls': compare_oil_intervals(origins, pickups, lookups, stat, loc),
        'interpretation': [
            'A surviving python gall was recorded by exact original UUID at a valid damage-source death, '
            'then a named server lookup and a one-unit exact UUID player pickup. It is the one earlier '
            'accepted recovery positive among 25 named original UUIDs. Its world time gap is not entity age.',
            'The gall death predates the phase-8 start. Its named lookup and exact pickup are after '
            'that start, with all nine oil retry intervals in the same observer phase.',
            'The same fixture emits three post-pickup generic retries to the old location. These establish '
            'the difference between retry control flow and an actual live item lookup or a pickup.',
            'No item has a positive pickup row for the observed QA player in any oil interval, including '
            'paired yin ember from three original death events. The observer never puts those custom '
            'charcoal drops in the targeted ten-material recovery map. Their existence at later oil lookup '
            'positions was not captured. They are an unmatched same-death contrast and cannot establish '
            'the physical overlap or receipt of either item.',
            'Preceding and following positive material pickups are same-player observer continuity '
            'controls. They have no recorded player inventory capacity, pose or slot during the oil gap.',
        ],
        'native_counts_retained': {'birth': '24/30', 'same_original_uuid_pickup': '9/10'},
        'native_or_formal_credit_added': 0,
        'game_or_java_started': False,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--verify', action='store_true')
    args = parser.parse_args()
    rendered = json.dumps(build(), indent=2, ensure_ascii=False) + '\n'
    if args.verify:
        checked(OUTPUT.read_text() == rendered, OUTPUT)
    else:
        with OUTPUT.open('x', encoding='utf-8') as stream:
            stream.write(rendered)
    print(OUTPUT.relative_to(ROOT))


if __name__ == '__main__':
    main()
