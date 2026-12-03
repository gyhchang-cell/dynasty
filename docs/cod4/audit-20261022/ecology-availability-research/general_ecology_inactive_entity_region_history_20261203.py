"""Inspect intact inactive region sectors and alternate retained bootstrap logs offline."""

import argparse
from collections import Counter
import gzip
from hashlib import sha256
import importlib.util
import json
from math import ceil
from zipfile import ZipFile
import zlib

from general_ecology_coin_same_entity_endpoints_20261203 import OUTPUT as COINS
from general_ecology_gap_audit_20261129 import AUDIT, MAPPED, ROOT, binding, checked
from general_ecology_saved_origin_join_20261202 import (
    NATIVE_LOGS, NBT_READER, PRIVATE, SECTOR, SIX, WORK, base_actors, get_dimension, uid,
)
from general_fixed_ecology_references_20261129 import ARCHIVE_DIGESTS, MC, source_ranges
from general_oil_historical_field_join_20261129 import OIL, record
from general_oil_player_stat_continuity_20261203 import OUTPUT as OIL_HISTORY, load


OUTPUT = AUDIT / 'general-ecology-inactive-region-and-auxiliary-origins-20261203.json'
CURRENT = AUDIT / 'general-ecology-saved-native-origin-join-20261202.json'
FLIGHT_COPY = (AUDIT.parent / 'immune-feedback-research/helpers/herschel-immune/delivery/ecology-flight-review'
               / '17-native-driver.jsonl')


def unclaimed_packets(path, world, nbt):
    body = path.read_bytes()
    observed = {'file': binding(path), 'unreferenced_packets': 0, 'actor_records': 0}
    if not body:
        return observed, []
    checked(len(body) >= 2 * SECTOR and len(body) % SECTOR == 0, path)
    total_sectors = len(body) // SECTOR
    active = {0, 1}
    for i in range(1024):
        word = body[4 * i:4 * (i + 1)]
        start = int.from_bytes(word[:3], 'big')
        if start:
            span = set(range(start, start + word[3]))
            checked(span and not span.intersection(active) and max(span) < total_sectors, (path, i))
            active.update(span)
        else:
            checked(not word[3], (path, i))
    _, rx, rz, _ = path.name.split('.')
    rx, rz = int(rx), int(rz)
    packets = []
    for sector in sorted(set(range(total_sectors)) - active):
        start = sector * SECTOR
        length = int.from_bytes(body[start:start + 4], 'big')
        end = start + 4 + length
        encoding = body[start + 4]
        checked(1 < length <= len(body) - start - 4 and encoding in (1, 2, 3)
                and not active.intersection(range(sector, ceil(end / SECTOR))), (path, sector, length, encoding))
        payload = body[start + 5:end]
        decoded = {1: gzip.decompress, 2: zlib.decompress, 3: bytes}[encoding](payload)
        reader = nbt(decoded)
        checked(reader.unpack('B') == 10, (path, sector))
        reader.text()
        fields = reader.tag(10)
        x, z = fields['Position']
        checked(reader.i == len(decoded) and fields['DataVersion'] == 3465 and
                (x // 32, z // 32) == (rx, rz), (path, sector, fields['Position']))
        packets.append(({'sector': sector, 'offset': start + 4, 'length': length,
                         'dimension': get_dimension(path.relative_to(world)), 'chunk': [x, z],
                         'decompressed_data_sha256': sha256(decoded).hexdigest(),
                         'compressed_packet_sha256': sha256(body[start + 4:end]).hexdigest()}, fields['Entities']))
        observed['actor_records'] += sum(1 for _ in base_actors(fields['Entities']))
    observed['unreferenced_packets'] = len(packets)
    return observed, packets


def inspect_saved_sectors(tracked, original_oil, coins):
    specs = importlib.util.spec_from_file_location('unreferenced_ecology_nbt', NBT_READER)
    nbt = importlib.util.module_from_spec(specs)
    specs.loader.exec_module(nbt)
    old = WORK / 'live-run1/world'
    copy = WORK / 'static-handoff-20261024/world'
    report = {}
    unique = set()
    matches = []
    old_rel = sorted(p.relative_to(old) for p in old.glob('**/entities/r.*.*.mca'))
    checked(old_rel == sorted(p.relative_to(copy) for p in copy.glob('**/entities/r.*.*.mca')), copy)
    duplicates = {}
    for rel in old_rel:
        a, b = binding(old / rel), binding(copy / rel)
        checked(a['sha256'] == b['sha256'], rel)
        duplicates[str(rel)] = a['sha256']
    for name, world in (('live_run1', old), ('later_native_host', PRIVATE)):
        rows = []
        counts = Counter()
        for file in sorted(world.glob('**/entities/r.*.*.mca')):
            info, packets = unclaimed_packets(file, world, nbt.Nbt)
            rows.append(info)
            counts['unreferenced_packets'] += info['unreferenced_packets']
            counts['actor_records'] += info['actor_records']
            for ref, actors in packets:
                unique.add((ref['dimension'], *ref['chunk'], ref['decompressed_data_sha256']))
                counts['nonempty_entity_packets'] += bool(actors)
                for path, actor in base_actors(actors):
                    key = uid(actor['UUID'])
                    if key not in tracked and actor['id'] not in SIX and actor.get('Item', {}).get('id') != OIL:
                        continue
                    matches.append({'file': info['file'], 'packet': ref, 'actor_index': path, 'uuid': key,
                                    'species': actor['id'], 'item_id': actor.get('Item', {}).get('id'),
                                    'age': actor.get('Age'), 'natural': actor.get('forge:spawn_type')})
        checked(counts['unreferenced_packets'] == {'live_run1': 176, 'later_native_host': 160}[name], counts)
        report[name] = {'counts': counts, 'region_files': rows}
    checked(not matches, matches)
    return {'matches': matches, 'original_oil_uuid_search_count': len(original_oil), 'tracked_coin_uuid_count': len(coins),
            'copied_older_entities_regions_byte_identical': duplicates, 'unique_packet_payloads': len(unique),
            'worlds_examined': report, 'nbt_reader': binding(NBT_READER)}


def alternate_logs(original_oil, coins, profile):
    host_logs = PRIVATE.parent.parent / 'logs'
    records = [NATIVE_LOGS / f'runtime-0{i}' / 'watchdog-client.log' for i in range(1, 5)]
    records += sorted(host_logs.glob('*.log')) + sorted(host_logs.glob('*.log.gz'))
    records += [WORK / 'static-handoff-20261024/coordinator.jsonl', FLIGHT_COPY.with_name('23-latest.log')]
    probes = {
        'original_oil_uuid': tuple(key.encode() for key in sorted(original_oil)),
        'tracked_coin_uuid': tuple(key.encode() for key in sorted(coins)),
        'target_species_id': tuple(key.encode() for key in sorted(SIX)),
        'exact_oil_item_id': (OIL.encode(),), 'profile_uuid': (profile.encode(),),
        'specific_native_pickup_or_spawn_transaction': (b'pickup_item_entity_uuid', b'fresh_natural_player_oil_drop',
                                                        b'driver_fresh_native_join_candidate', b'pickup_slot_delta'),
    }
    output = {}
    for path in records:
        count = Counter()
        witnesses = {}
        size = 0
        opener = gzip.open if path.suffix == '.gz' else open
        with opener(path, 'rb') as stream:
            for n, line in enumerate(stream, 1):
                for name, tokens in probes.items():
                    if any(token in line for token in tokens):
                        count[name] += 1
                        if name not in witnesses:
                            witnesses[name] = record(n, size, line)
                size += len(line)
        checked(all(name == 'profile_uuid' for name in count), (path, count))
        output[str(path.relative_to(ROOT))] = {'file': binding(path), 'hit_counts': count,
                                               'first_read_line_per_hit_type': witnesses, 'decoded_bytes': size}
    runtime03_driver = NATIVE_LOGS / 'runtime-03/native-driver.jsonl'
    checked(binding(runtime03_driver)['sha256'] == binding(FLIGHT_COPY)['sha256'], FLIGHT_COPY)
    n1 = NATIVE_LOGS / 'runtime-01/failure-analysis.json'
    n2 = NATIVE_LOGS / 'runtime-02/outcome.json'
    checked(load(n1)['actual_world_or_integrated_server_starts'] == 0 and not load(n2)['server_started'], (n1, n2))
    return {'review_delivery_driver_is_exact_runtime03_duplicate': [binding(FLIGHT_COPY), binding(runtime03_driver)],
            'early_failed_bootstrap_source': [binding(n1), binding(n2)], 'stream_bindings': output}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--verify', action='store_true')
    args = parser.parse_args()
    oil = load(OIL_HISTORY)
    original_oil = {row['entity_uuid'] for row in oil['real_original_unit_drops']}
    coins = {row['uuid'] for row in load(COINS)['single_region_relevant_item_entities']['four_coin_entities']}
    checked(len(original_oil) == 9 and len(coins) == 4, (original_oil, coins))
    pin = binding(MAPPED)
    checked(pin['sha256'] == ARCHIVE_DIGESTS[MAPPED], MAPPED)
    with ZipFile(MAPPED) as archive:
        source = source_ranges(archive, {
            MC + 'world/level/chunk/storage/RegionFile.java': [(59, 94), (254, 268), (272, 299)],
            MC + 'world/level/chunk/storage/EntityStorage.java': [(45, 67), (81, 109)],
        })
    receipt = {
        'stage': 'INDEPENDENT_INACTIVE_SECTOR_AND_BOOTSTRAP_TRACE_SCREEN', 'date_asia_shanghai': '2026-12-03',
        'older_active_sector_and_primary_event_receipts_reused': [binding(CURRENT), binding(OIL_HISTORY), binding(COINS)],
        'region_source': {'archive': pin, 'members': source},
        'unused_entity_region_payloads': inspect_saved_sectors(original_oil | coins, original_oil, coins),
        'alternate_result_streams': alternate_logs(original_oil, coins, oil['recorded_damage_player_uuid']),
        'findings': [
            'The active offset tables do not cover these intact sectors. They can preserve bytes from an '
            'older record after the current location is rewritten or cleared. Their former header '
            'timestamp and chronology are not recoverable from the orphaned packet itself.',
            'The original and handoff entity regions are byte-identical. The original has 176 intact '
            'unreferenced entity packets, and the later private result has 160. None contain a target '
            'species, a loose lantern oil item, one of the nine original oil UUIDs or the four later '
            'coin UUIDs. Only the bounded project QA regions were inspected.',
            'The additional watchdogs, retained host console archives and coordinator log contribute '
            'no exact original item or natural-join trace. The flight-review driver is byte-identical '
            'to runtime-03 and provides no new event coverage. The earlier two watchdog outcomes '
            'explicitly report no world or server start. Absence neither closes a birth nor describes '
            'a particular material pickup failure.',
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
    print('verified 336 intact unreferenced packets before cross-world dedup and scoped alternate logs')


if __name__ == '__main__':
    main()
