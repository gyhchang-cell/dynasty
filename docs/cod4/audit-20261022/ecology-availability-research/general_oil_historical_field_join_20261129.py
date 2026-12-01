"""Join retained live-run1 records by actor, original loot UUID and field coverage."""

from collections import Counter
import gzip
from hashlib import sha256
import importlib.util
import json
from uuid import UUID
from zipfile import ZipFile

from general_ecology_gap_audit_20261129 import AUDIT, ROOT, MAPPED, binding, checked, ranges
from general_fixed_ecology_references_20261129 import ARCHIVE_DIGESTS, MC, source_ranges


BASE = AUDIT.parent / 'ecology-acceptance/live-run1'
WORLD = ROOT / 'tools/cod4/ecology-acceptance/.work/live-run1/world'
OIL = 'dynasty:lantern_oil'
POSITIVE_ITEMS = ('dynasty:crab_shell', 'dynasty:qimen_cable', 'dynasty:python_gall')
OBSERVER = ROOT / 'tools/cod4/ecology-acceptance/src/EcologyLiveAcceptance.java'
CLIENT = ROOT / 'tools/cod4/ecology-acceptance/src/EcologyNaturalClient.java'


def record(number, offset, raw):
    return {'line': number, 'byte_offset': offset, 'bytes': len(raw), 'sha256': sha256(raw).hexdigest()}


def scan_events(baseline, parent):
    path = BASE / 'events.jsonl'
    expected_oil = baseline['lantern_oil_chains']
    by_line = {row['death_line']: item_uuid for item_uuid, row in expected_oil.items()}
    wanted_births = {row['birth_line'] for row in expected_oil.values()}
    log = binding(path)
    checked(log == baseline['historical_source'] and log['sha256'] == parent['events_sha256_at_summary'], path)
    pick_items, receivers, oil_pickups = Counter(), Counter(), []
    birth_rows, oil_rows, logins = {}, [], []
    fields = set()
    offset = 0
    with path.open('rb') as stream:
        for number, raw in enumerate(stream, 1):
            before = offset
            offset += len(raw)
            row = json.loads(raw)
            kind = row['kind']
            if kind == 'real_client_login_fixture':
                logins.append({'raw': record(number, before, raw), 'uuid': row['uuid'], 'name': row['name'],
                               'game_tick': row['game_tick'], 'connection': row['connection']})
            elif kind == 'native_item_pickup':
                fields.update(row)
                receivers[row['player']] += 1
                pick_items[row['item']] += row['count']
                if row['item'] == OIL or row.get('pickup_item_entity_uuid') in expected_oil:
                    oil_pickups.append({'raw': record(number, before, raw), 'event': row})
            elif number in wanted_births:
                checked(kind == 'confirmed_natural_spawn' and row['loaded_from_disk'] is False
                        and row['species'] == 'dynasty:lantern_ghost'
                        and any('NaturalSpawner.spawnCategoryForPosition' in f for f in row['native_spawn_stack']), number)
                birth_rows[number] = {'raw': record(number, before, raw), 'mob_uuid': row['uuid'],
                                      'game_tick': row['game_tick'], 'species': row['species']}
            elif number in by_line:
                item_uuid = by_line[number]
                birth = birth_rows[expected_oil[item_uuid]['birth_line']]
                matches = [item for item in row['drops'] if item['item'] == OIL]
                checked(len(matches) == 1, number)
                item = matches[0]
                checked(kind == 'natural_entity_death_drops' and row['uuid'] == birth['mob_uuid']
                        and row['actual_player_damage'] is True and row['game_tick'] > birth['game_tick']
                        and item['entity_uuid'] == item_uuid and item['count'] == 1
                        and logins[-1]['uuid'] == row['owner'], number)
                oil_rows.append({'raw': record(number, before, raw), 'game_tick': row['game_tick'],
                                 'natural_birth': birth, 'damage_player_uuid': row['owner'],
                                 'preceding_profile_record_line': logins[-1]['raw']['line'],
                                 'original_loot': item})
    checked(offset == log['bytes'] and len(oil_rows) == len(expected_oil) == 9, path)
    checked(len({row['uuid'] for row in logins}) == 1, 'Multiple fixture profiles')
    return {'source': log, 'profile_logins': logins, 'origin_rows': oil_rows, 'captured_matches': oil_pickups,
            'all_native_pickup_event_fields': sorted(fields), 'all_native_pickup_counts_by_reported_player': receivers,
            'positive_control_units': {item: pick_items[item] for item in POSITIVE_ITEMS}}


def player_data(actor, handoff):
    parser_path = ROOT / 'tools/cod4/armor-network-acceptance/read-playerdata.py'
    spec = importlib.util.spec_from_file_location('retained_player_nbt', parser_path)
    parser = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(parser)
    snapshots = {}
    for name in ('dat', 'dat_old'):
        path = WORLD / 'playerdata' / f'{actor}.{name}'
        native = parser.read(path)
        identity = str(UUID(bytes=b''.join((word & 0xffffffff).to_bytes(4, 'big') for word in native['UUID'])))
        checked(identity == actor, path)
        inv = {item['Slot'] & 255: item for item in native['Inventory']}
        checked(len(inv) == len(native['Inventory']), path)
        main = [item for slot, item in sorted(inv.items()) if slot < 36]
        bound = binding(path)
        if name == 'dat':
            checked(bound['sha256'] == handoff['files'][bound['path']] and main == handoff['inventory'],
                    'Final native snapshot no longer matches the retained handoff')
        snapshots[name] = {
            'archive': bound, 'embedded_player_uuid': identity, 'dimension': native['Dimension'],
            'occupied_main_slots': sorted(i for i in inv if 0 <= i < 36), 'selected_hotbar_slot': native['SelectedItemSlot'],
            'offhand_slot_150_occupied': 150 in inv, 'ender_entries': len(native.get('EnderItems', ())),
            'oil_slots': [slot for slot, item in sorted(inv.items()) if item['id'] == OIL],
            'forge_cap_container_visible_in_root': 'ForgeCaps' in native,
        }
    return {'reader': binding(parser_path), 'native_snapshots': snapshots,
            'reading': 'Both native files identify the real QA player. They are distant storage snapshots. '
                       'The retained handoff gives the final world save tick and no call-local stack transfer.'}


def alternative_records(actor, expected_controls):
    stats = WORLD / 'stats' / f'{actor}.json'
    raw_stats = json.loads(stats.read_bytes())['stats']
    picked = raw_stats.get('minecraft:picked_up', {})
    units = {item: picked.get(item) for item in POSITIVE_ITEMS}
    checked(expected_controls == units, 'Archived pickup positive controls no longer agree with stats')
    slot_path = BASE / 'client-junk-throws.jsonl'
    applied_slots = Counter()
    examples = {}
    offset = 0
    with slot_path.open('rb') as stream:
        for n, raw in enumerate(stream, 1):
            row = json.loads(raw)
            key = row['item']
            applied_slots[key] += 1
            examples.setdefault(key, {'raw': record(n, offset, raw), 'item': key, 'menu_slot': row['slot']})
            offset += len(raw)
    checked(OIL not in applied_slots and all(k.startswith('minecraft:') for k in applied_slots), slot_path)
    client_status = BASE / 'client-status.txt'
    checked(f'UUID={actor} ' in client_status.read_text(), client_status)
    return {
        'native_stat_snapshot': {'source': binding(stats), 'pickup_table_items': len(picked),
                                 'oil_pickup_stat_present': OIL in picked, 'oil_pickup_stat': picked.get(OIL),
                                 'positive_controls_same_units_as_raw_events': units},
        'client_slot_records': {'source': binding(slot_path), 'rows': sum(applied_slots.values()),
                                'counts_by_item': applied_slots, 'first_line_per_item': examples,
                                'reading': 'Client inventory-menu slots record an attempted THROW of allowlisted junk. '
                                           'They do not measure the destination of an original world item pickup.'},
        'client_profile_status': {'source': binding(client_status), 'player_uuid': actor},
    }


def other_server_and_client_logs(oil_rows, actor):
    probes = {
        'exact_oil_item_token': (OIL.encode(),),
        'exact_original_item_uuid': tuple(row['original_loot']['entity_uuid'].encode() for row in oil_rows),
        'player_uuid': (actor.encode(),),
        'named_pickup_or_slot_packet': (b'ClientboundTakeItemEntityPacket', b'ClientboundContainerSetSlotPacket',
                                       b'ClientboundContainerSetContentPacket'),
        'named_transaction_fields': (b'inventory_add', b'native_pickup_receipt', b'slot_before', b'slot_after',
                                     b'pickup_attempt'),
    }
    paths = list(BASE.glob('*.log'))
    private = WORLD.parent.parent
    for folder in (WORLD.parent / 'logs', private / 'client-build/client-live-run1/logs'):
        paths.extend(p for p in folder.iterdir() if p.name.endswith(('.log', '.log.gz')) and not p.is_symlink())
    files = []
    totals = Counter()
    for path in sorted(paths):
        found = Counter()
        opener = gzip.open if path.name.endswith('.gz') else open
        with opener(path, 'rb') as log:
            for line in log:
                for kind, tokens in probes.items():
                    if any(token in line for token in tokens):
                        found[kind] += 1
        totals.update(found)
        files.append({'source': binding(path), 'match_counts': found})
    return {
        'source_count': len(files), 'files': files, 'probes': {k: [s.decode() for s in v] for k, v in probes.items()},
        'match_counts': {name: totals[name] for name in probes},
        'reading': 'This scan tests these identities and transaction labels in the retained text streams only. '
                   'Structured events and saved inventory have their own evidence sections.',
    }


def main():
    baseline = AUDIT / 'general-ecology-historical-uuid-recheck-20261122.json'
    custody = AUDIT / 'general-lantern-oil-original-uuid-container-custody-20261123.json'
    identity = AUDIT / 'general-oil-identity-boundaries-20261129.json'
    parent = BASE / 'summary.json'
    handoff_path = BASE / 'saved-cursor-static-handoff.json'
    handoff = json.loads(handoff_path.read_bytes())
    checked(handoff['original_user_world_read_or_write'] is False and handoff['qa_world'] == str(WORLD), handoff_path)
    log = scan_events(json.loads(baseline.read_bytes()), json.loads(parent.read_bytes()))
    actor = log['profile_logins'][0]['uuid']
    checked(actor == handoff['qa_player_uuid'], handoff_path)
    mapped = binding(MAPPED)
    checked(ARCHIVE_DIGESTS[MAPPED] == mapped['sha256'], MAPPED)
    with ZipFile(MAPPED) as source:
        native = source_ranges(source, {
            MC + 'world/entity/item/ItemEntity.java': [(343, 364)],
            MC + 'server/level/ServerPlayer.java': [(1039, 1045)],
            MC + 'stats/ServerStatsCounter.java': [(56, 64)],
            MC + 'world/entity/player/Inventory.java': [(392, 439)],
            MC + 'world/inventory/InventoryMenu.java': [(41, 55), (79, 95)],
        })
    report = {
        'stage': 'READ_ONLY_HISTORICAL_FIELD_JOIN', 'date_asia_shanghai': '2026-11-29',
        'prior_receipts': [binding(p) for p in (baseline, custody, identity, parent, handoff_path)],
        'qa_player': actor, 'events': log, 'playerdata': player_data(actor, handoff),
        'other_actual_records': alternative_records(actor, log['positive_control_units']),
        'auxiliary_console_and_debug_logs': other_server_and_client_logs(log['origin_rows'], actor),
        'field_resolution': {
            'source': 'Nine original oil UUIDs and true player-caused drops are independently bound to the raw server lines.',
            'actual_contacting_player': None, 'collector_player_uuid_at_original_pickup': None,
            'slot_attributed_to_original_add': None,
            'pickup_log_boundary': 'All raw observer pickup lines describe the exact item UUID and actor if a reported event '
                                   'exists. There is no such row for the nine UUIDs or for the oil item anywhere in this stream.',
            'saved_inventory_boundary': 'The older and final player snapshots are independent of the actual contact order. '
                                        'The native pickup statistics are cumulative and carry no world item UUID or slot.',
            'historical_limits': 'Prior targeted reads give some live presence after drop. These files do not close '
                                 'terminal custody or the old observer’s unobserved contact and actual inventory-add interval.',
        },
        'native_source_archive': mapped, 'native_source_ranges': native,
        'observers': [{'source': binding(OBSERVER), 'lines': ranges(OBSERVER.read_bytes(), [(75, 80), (88, 91)])},
                      {'source': binding(CLIENT), 'lines': ranges(CLIENT.read_bytes(), [(26, 43)])}],
        'preserved_counts': {'native_births': '24/30', 'same_uuid_pickup': '9/10'},
        'native_credit_added': 0, 'formal_credit_added': 0, 'game_starts': 0,
    }
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
