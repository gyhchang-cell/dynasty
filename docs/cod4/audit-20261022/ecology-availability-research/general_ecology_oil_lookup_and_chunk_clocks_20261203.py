"""Bind original oil entity lookups to named, time-stamped terrain packets."""

import argparse
from collections import Counter, defaultdict
import importlib.util
import json
from math import dist, floor
from zipfile import ZipFile

from general_ecology_gap_audit_20261129 import AUDIT, MAPPED, ROOT, binding, checked, ranges
from general_ecology_runtime04_six_candidate_trace_20261202 import OLD, raw_rows
from general_ecology_saved_origin_join_20261202 import NBT_READER, PRIVATE, WORK
from general_fixed_ecology_references_20261129 import ARCHIVE_DIGESTS, MC, source_ranges
from general_oil_destination_fields_20261202 import read_chunk
from general_oil_player_stat_continuity_20261203 import LAST, OUTPUT as STATS, load


OUTPUT = AUDIT / 'general-lantern-oil-live-lookups-and-chunk-save-clocks-20261203.json'
PRIOR = AUDIT / 'general-oil-original-uuid-destination-fields-20261202.json'
PREFIX = 'recover_existing_unpicked_natural_ItemEntity_'


def chunk_envelope(position):
    x, _, z = position
    # Player.aiStep expands a normal unmounted player box by 1.0 horizontally.
    # 1.5 also covers the default half-widths of the player (0.3) and item (0.125).
    return {(cx, cz) for cx in range(floor((x - 1.5) / 16), floor((x + 1.5) / 16) + 1)
            for cz in range(floor((z - 1.5) / 16), floor((z + 1.5) / 16) + 1)}


def live_lookups(uuids):
    groups = defaultdict(list)
    repeats = Counter()
    last_lookup = None
    for row, raw in raw_rows(OLD, {'observation_teleport_fixture'}):
        kind = row['reason']
        tick = row['game_tick']
        if kind.startswith(PREFIX):
            uuid = kind.removeprefix(PREFIX)
            last_lookup = None
            if uuid in uuids:
                position = tuple(map(float, row['pos'].strip('()').split(', ')))
                groups[uuid].append((tick, position, raw))
                last_lookup = tick, row['pos']
        elif last_lookup is not None:
            elapsed = tick - last_lookup[0]
            if elapsed >= 40 or elapsed < 0:
                last_lookup = None
            elif kind == 'pickup_after_natural_kill':
                repeats[elapsed, row['pos'] == last_lookup[1]] += 1

    checked(groups.keys() == uuids and sum(map(len, groups.values())) == 1338, 'oil lookup identity')
    checked(repeats == {(10, True): 1338, (20, True): 1328, (30, True): 1338}, repeats)
    summaries, latest_in_neighborhood = [], {}
    for uuid, records in groups.items():
        start_tick, start_pos, start_raw = records[0]
        end_tick, end_pos, end_raw = records[-1]
        lookups = [tick for tick, _, _ in records]
        checked(lookups == sorted(set(lookups)), uuid)
        centers = {(floor(x / 16), floor(z / 16)) for _, (x, _, z), _ in records}
        checked(len(centers) == 1, uuid)
        envelope = set()
        for tick, coords, _ in records:
            touched = chunk_envelope(coords)
            envelope.update(touched)
            for cell in touched:
                latest_in_neighborhood[cell] = max(tick, latest_in_neighborhood.get(cell, 0))
        summaries.append({
            'original_item_uuid': uuid,
            'server_lookup_count': len(records),
            'distinct_lookup_positions': len({position for _, position, _ in records}),
            'first': {'game_time': start_tick, 'position': start_pos, 'raw': start_raw},
            'last': {'game_time': end_tick, 'position': end_pos, 'raw': end_raw},
            'first_to_last_displacement_blocks': round(dist(start_pos, end_pos), 6),
            'sample_intervals_in_game_ticks': dict(sorted(Counter(
                b - a for a, b in zip(lookups, lookups[1:])).items())),
            'recorded_item_center_chunk': next(iter(centers)),
            'named_fixture_horizontal_envelope_chunks': sorted(envelope),
        })

    return summaries, latest_in_neighborhood, {delta: count for (delta, _), count in sorted(repeats.items())}


def terrain_clocks(prior, latest_in_neighborhood):
    spec = importlib.util.spec_from_file_location('oil_clock_nbt', NBT_READER)
    reader = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(reader)
    preceding_scope = {tuple(cell) for cell in prior['recorded_observation_chunk_scope']}
    checked(latest_in_neighborhood.keys() <= preceding_scope, sorted(latest_in_neighborhood))
    result = []
    for cell in sorted(preceding_scope):
        cx, cz = cell
        rel = f'region/r.{cx // 32}.{cz // 32}.mca'
        latest_lookup = latest_in_neighborhood.get(cell)
        sources = {}
        for label, world in (('live_run1', WORK / 'live-run1/world'), ('later_private', PRIVATE)):
            previous, = (packet for packet in prior['hopper_archive_scopes'][label]['terrain_chunks']
                         if tuple(packet['chunk']) == cell)
            root, packet = read_chunk(world, rel, cell, reader.Nbt)
            checked(all(previous[key] == (list(value) if key == 'chunk' else value)
                        for key, value in packet.items()), packet)
            tick = root['LastUpdate']
            checked(isinstance(tick, int) and (latest_lookup is None or tick > latest_lookup), packet)
            sources[label] = {
                'packet': packet,
                'terrain_serialization_game_time': tick,
                'ticks_after_final_named_fixture_lookup_in_envelope': (
                    tick - latest_lookup if latest_lookup is not None else None),
            }
        result.append({'chunk': cell, 'final_lookup_in_envelope': latest_lookup, 'save_packets': sources})
    return result


def build():
    stat = load(STATS)
    raw_log = binding(OLD)
    checked(raw_log == stat['historical_event_archive'], OLD)
    old = load(LAST)
    observer = old['bound_observer']
    obs_source = ROOT / observer['path']
    obs_bytes = obs_source.read_bytes()
    checked(binding(obs_source) == {k: observer[k] for k in ('path', 'bytes', 'sha256')}, obs_source)
    obs_manifest = old['phase8_source_manifest']
    checked(binding(ROOT / obs_manifest['path']) == obs_manifest, obs_manifest)
    prior = load(PRIOR)
    lookup, scope, repeat = live_lookups({drop['entity_uuid'] for drop in stat['real_original_unit_drops']})
    checked(max(row['last']['game_time'] for row in lookup) == old['original']['last_positive_tick'], LAST)
    checked(len({row['recorded_item_center_chunk'] for row in lookup}) == 8, lookup)
    terrain = terrain_clocks(prior, scope)
    mapped = binding(MAPPED)
    checked(mapped['sha256'] == ARCHIVE_DIGESTS[MAPPED], MAPPED)
    with ZipFile(MAPPED) as archive:
        source = source_ranges(archive, {
            MC + 'world/entity/EntityType.java': [(222, 222), (290, 290)],
            MC + 'world/entity/player/Player.java': [(507, 533)],
            MC + 'world/entity/item/ItemEntity.java': [(343, 364)],
            MC + 'world/level/entity/EntitySection.java': [(28, 37)],
            MC + 'world/level/chunk/storage/ChunkSerializer.java': [(252, 261)],
            MC + 'world/level/chunk/storage/EntityStorage.java': [(68, 75), (82, 109)],
        })
    return {
        'stage': 'original_oil_live_lookup_positions_and_reused_named_terrain_packets',
        'date_asia_shanghai': '2026-12-03',
        'sources': {
            'original_observation_log': raw_log,
            'previous_custody_audit': binding(PRIOR),
            'previous_player_stat_audit': binding(STATS),
            'last_uuid_review': binding(LAST),
            'phase8_source_manifest': obs_manifest,
            'historical_observer_source': {'file': binding(obs_source),
                                           'spans': ranges(obs_bytes, [(77, 81), (86, 91)])},
            'fixed_native_source': {'archive': mapped, 'spans': source},
        },
        'lookups': lookup,
        'total_original_uuid_lookups': sum(row['server_lookup_count'] for row in lookup),
        'same_destination_retry_fixture_rows_by_offset_ticks': repeat,
        'unique_recorded_item_center_chunks': len({row['recorded_item_center_chunk'] for row in lookup}),
        'unique_horizontal_envelope_chunks': sorted(scope),
        'terrain_snapshot_clocks': terrain,
        'interpretation': [
            'The named fixture only emits its UUID marker after the server lookup returns a live ItemEntity. '
            'It records the teleport destination captured from that position on the end-tick handler.',
            'Generic pickup_after_natural_kill rows use the retained destination. They contain neither a '
            'second live UUID lookup nor playerTouch or slot commit evidence.',
            'Each original UUID stayed in one item-center chunk at the sampled instants. '
            'Neither movement between samples nor the item stack after the death capture was logged.',
            'The conditional horizontal envelope is for a normal unmounted player at the named fixture '
            'destination. It does not establish actual pose, overlap or a transfer.',
            'All sampled envelopes fit the previously bound terrain packets. Packet clocks show that these '
            'storage states postdate their applicable lookups. They do not sample the live loss window.',
            'EntityStorage writes a separate compound with position, data version and entity payload. '
            'The terrain LastUpdate cannot date the saved loose item or a hopper minecart.',
        ],
        'native_counts_retained': {'natural_birth': '24/30', 'exact_original_uuid_pickup': '9/10'},
        'native_or_formal_credit_added': 0,
        'game_or_java_started': False,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--verify', action='store_true')
    args = parser.parse_args()
    body = (json.dumps(build(), indent=2, ensure_ascii=False) + '\n').encode()
    if args.verify:
        checked(OUTPUT.read_bytes() == body, OUTPUT)
    else:
        OUTPUT.write_bytes(body)
    print(OUTPUT.relative_to(ROOT))


if __name__ == '__main__':
    main()
