"""Compare archived inhabited counters and real observation loci for two missing births."""

import argparse
from bisect import bisect_right
from collections import Counter
import importlib.util
from itertools import product
import json
from math import floor, hypot
from zipfile import ZipFile

from general_ecology_desert_caravan_swindler_boundary_20261203 import OUTPUT as CARAVANS, numbers
from general_ecology_gap_audit_20261129 import AUDIT, MAPPED, ROOT, binding, checked
from general_ecology_oil_location_habitats_20261202 import Archive
from general_ecology_post_house_live_history_20261203 import vector
from general_ecology_refugee_music_ruin_archive_20261203 import ORIGIN, OUTPUT as MUSIC
from general_ecology_runtime04_six_candidate_trace_20261202 import OLD, raw_rows
from general_ecology_saved_origin_join_20261202 import NBT_READER, PRIVATE, WORK
from general_fixed_ecology_references_20261129 import ARCHIVE_DIGESTS, MC, source_ranges
from general_oil_player_stat_continuity_20261203 import load


OUTPUT = AUDIT / 'general-ecology-swindler-refugee-archived-terrain-activity-20261203.json'
ANCHOR = (2112.5, -719.5)


def during(begin, end, row):
    return begin <= row['game_tick'] < end


def axis_distance(value, low, high):
    return max(low - value, value - high, 0)


def box_horizontal_distance(pos, box):
    x, _, z = pos
    return hypot(axis_distance(x, box[0], box[3]), axis_distance(z, box[2], box[5]))


def desert_history(sites):
    rows = list(raw_rows(OLD, {'observation_teleport_fixture', 'qa_control_applied', 'confirmed_natural_spawn',
                               'native_biome_locate', 'natural_structure_start'}))
    anchors, controls, named, nearby = [], [], [], Counter()
    for row, raw in rows:
        kind = row['kind']
        if kind == 'native_biome_locate' and row['biome'] == 'desert':
            checked(numbers(row['found']) == (2112, 64, -720), row)
            named.append({'row': row, 'raw': raw})
        elif kind == 'qa_control_applied':
            control = json.loads(row['control'])
            if control.get('observe_zone') == 'desert':
                controls.append((row, raw, control['hold_ticks']))
        elif kind == 'observation_teleport_fixture':
            if row['reason'].startswith(('explicit_zone_', 'natural_spawn_observation_zone_')):
                anchors.append((row, raw))
        if kind in ('observation_teleport_fixture', 'confirmed_natural_spawn'):
            pos = vector(row['pos'])
            for site in sites:
                x0, y0, z0, x1, y1, z1 = site['bbox']
                if (x0 - 16 <= pos[0] < x1 + 17 and y0 - 16 <= pos[1] < y1 + 17
                        and z0 - 16 <= pos[2] < z1 + 17):
                    nearby[kind] += 1
        if kind == 'natural_structure_start':
            checked(row['id'] != 'dynasty:desert_caravan', row)
    checked(len(named) == 8 and len(controls) == 4 and not nearby, (named, nearby))
    anchor_times = [entry[0]['game_tick'] for entry in anchors]
    obs_windows = []
    for before, raw_control, hold in controls:
        start = before['game_tick']
        cursor = bisect_right(anchor_times, start)
        anchor, raw_anchor = anchors[cursor - 1]
        following, raw_following = anchors[cursor]
        end = min(following['game_tick'], start + hold)
        checked(anchor['game_tick'] == start and anchor['reason'] == 'explicit_zone_desert'
                and raw_anchor['line'] + 1 == raw_control['line'], (anchor, before))
        x, y, z = vector(anchor['pos'])
        checked((x, z) == ANCHOR and not any(key in following['reason'] for key in ('desert', 'caravan')), anchor)
        samples, positive, teleports = Counter(), [], []
        for row, raw in rows:
            if not during(start, end, row):
                continue
            if row['kind'] == 'observation_teleport_fixture':
                teleports.append((vector(row['pos']), raw))
            if row['kind'] == 'confirmed_natural_spawn' and row['biome'] == 'minecraft:desert':
                checked(row['loaded_from_disk'] is False, row)
                samples[row['species']] += 1
                positive.append({'row': row, 'raw': raw})
        checked(positive and samples['dynasty:swindler'] == 0, samples)
        farthest, farthest_raw = max(teleports, key=lambda pair: hypot(pair[0][0] - x, pair[0][2] - z))
        nearest = []
        for site in sites:
            box = [v + (-16 if i < 3 else 16) for i, v in enumerate(site['bbox'])]
            p, raw = min(teleports, key=lambda pair: box_horizontal_distance(pair[0], box))
            distance = box_horizontal_distance(p, box)
            checked(distance > 128, (box, p))
            nearest.append({'caravan_start': site['origin'], 'query_box': box,
                            'closest_recorded_teleport_by_xz': p, 'raw': raw, 'distance_blocks': distance})
        obs_windows.append({
            'start_inclusive': start, 'end_exclusive': end, 'declared_hold_ticks': hold,
            'observer_xyz': [x, y, z], 'teleport': raw_anchor, 'control': raw_control,
            'following_zone_teleport': {'row': following, 'raw': raw_following},
            'raw_desert_entity_joins': sum(samples.values()), 'by_species': samples,
            'first_desert_join': positive[0], 'last_desert_join': positive[-1],
            'logged_teleports': len(teleports), 'most_displaced_logged_teleport': {
                'pos': farthest, 'raw': farthest_raw, 'distance_blocks': hypot(farthest[0] - x, farthest[2] - z)},
            'nearest_recorded_teleport_to_each_expanded_caravan': nearest,
        })
    checked([r['raw_desert_entity_joins'] for r in obs_windows] == [122, 175, 137, 194], obs_windows)
    return {'raw_archive': binding(OLD), 'initial_desert_locates': named, 'windows': obs_windows,
            'matching_joins_or_teleports_in_any_expanded_caravan_box': sum(nearby.values())}


def desert_packets(world, reader, road_ids):
    archive = Archive(world, reader.Nbt)
    ax, az = ANCHOR
    centers = {(cx, cz) for cx, cz in product(range(floor(ax / 16) - 8, floor(ax / 16) + 9),
                                               range(floor(az / 16) - 8, floor(az / 16) + 9))
               if (cx * 16 + 8 - ax) ** 2 + (cz * 16 + 8 - az) ** 2 < 128 ** 2}
    scan_neighbors = {(x + dx, z + dz) for x, z in centers
                      for dx, dz in product((-1, 0, 1), repeat=2)}
    result = {}
    for group, coords in (('center_chunk_xz_allowance_at_stationary_anchor', centers),
                          ('additional_one_chunk_tag_lookup_ring', scan_neighbors - centers)):
        packets, statuses, positive, tagged = [], Counter(), [], []
        for coord in sorted(coords):
            root, packet = archive.open(coord)
            status = root['Status']
            statuses[status] += 1
            inhabit = root['InhabitedTime']
            if inhabit > 0:
                positive.append(coord)
            if status == 'minecraft:full':
                starts = root['structures']['starts']
                refs = root['structures']['References']
                tagged.extend((name, coord, 'start') for name in road_ids & starts.keys()
                              if starts[name].get('Children'))
                tagged.extend((name, coord, 'reference') for name in road_ids & refs.keys() if refs[name])
            packets.append({'chunk': coord, 'status': status, 'inhabited_time': inhabit,
                            'last_update': root['LastUpdate'], 'packet': packet})
        checked(not tagged, tagged)
        result[group] = {'status_counts': statuses, 'positive_saved_counter_count': len(positive),
                         'tagged_starts_or_typed_references_in_full_packets': tagged, 'packets': packets}
    return result


def music_packets(world, reader, music):
    roles = {ORIGIN: {'required_start_origin'}}
    for r in music['grass_footing_and_ruin_plains_positions']:
        x, _, z = r['position']
        roles.setdefault((x // 16, z // 16), set()).add('candidate_block_chunk')
        for coord in r['origin_refs_from_saved_chunks']:
            roles.setdefault(tuple(coord), set()).add('typed_reference_holder')
    archive = Archive(world, reader.Nbt)
    result = []
    for coord, uses in sorted(roles.items()):
        root, packet = archive.open(coord)
        checked(root['Status'] == 'minecraft:full' and root['InhabitedTime'] == 0
                and 55566 < root['LastUpdate'] < 55686, (coord, uses, root['LastUpdate']))
        result.append({'chunk': coord, 'roles': sorted(uses), 'status': root['Status'],
                       'inhabited_time': root['InhabitedTime'], 'last_update': root['LastUpdate'], 'packet': packet})
    checked(len(result) == 10, result)
    return result


def build():
    spec = importlib.util.spec_from_file_location('archive_activity_nbt', NBT_READER)
    reader = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(reader)
    caravans, music = load(CARAVANS), load(MUSIC)
    road_ids = set(caravans['sealed_ecology_deployment']['members'][
        'data/dynasty/tags/worldgen/structure/ecology/roads.json']['value']['values'])
    checked(road_ids == {'dynasty:desert_caravan', 'dynasty:post_house'}, road_ids)
    roads, ruin, worlds = {}, {}, {}
    for name, world in (('historical_live_world', WORK / 'live-run1/world'), ('private_checkpoint', PRIVATE)):
        level = world / 'level.dat'
        state = reader.read(level)['Data']
        checked(state['GameRules']['doMobSpawning'] == 'true' and state['WorldGenSettings']['seed'] == 20261023, level)
        worlds[name] = {'level': binding(level), 'world_time': state['Time'], 'doMobSpawning': True}
        roads[name] = desert_packets(world, reader, road_ids)
        ruin[name] = music_packets(world, reader, music)
    historic, later = ruin.values()
    checked([r['packet']['body_sha256'] for r in historic] == [r['packet']['body_sha256'] for r in later],
            'Music Ruin source packet equality')
    for by_area in roads.values():
        first, ring = by_area.values()
        checked(first['status_counts'] == {'minecraft:full': 202, 'minecraft:initialize_light': 6}
                and first['positive_saved_counter_count'] == 106
                and ring['status_counts']['minecraft:full'] == 32
                and ring['positive_saved_counter_count'] == 0, by_area)
    fixed = binding(MAPPED)
    checked(fixed['sha256'] == ARCHIVE_DIGESTS[MAPPED], MAPPED)
    with ZipFile(MAPPED) as archive:
        source = source_ranges(archive, {
            MC + 'server/level/ChunkMap.java': [(201, 207), (967, 980), (999, 1006)],
            MC + 'server/level/ServerChunkCache.java': [(321, 325), (333, 363)],
            MC + 'world/level/chunk/ChunkAccess.java': [(358, 368)],
            MC + 'world/level/chunk/storage/ChunkSerializer.java': [(144, 162), (253, 261)],
        })
    return {
        'stage': 'independent_raw_desert_windows_and_saved_music_ruin_tick_evidence',
        'initial_controls': [binding(CARAVANS), binding(MUSIC)], 'saved_worlds': worlds,
        'swindler_desert_history': desert_history(caravans['site_genealogies']),
        'swindler_road_tag_members': sorted(road_ids),
        'swindler_stationary_anchor_packet_scope': roads,
        'refugee_ruin_origin_target_and_reference_chunks': ruin,
        'source': {'archive': fixed, 'members': source},
        'conclusions': [
            'Four named desert windows gave 628 raw desert join rows across other entities. '
            'No logged teleport or joined entity intersects the three qualifying caravan query boxes. '
            'Later zone teleports truncate each nominal hold; only rows before that boundary are counted.',
            'The radii use the fixed horizontal chunk-center check. In the stationary-anchor '
            'disk and the one-chunk lookup ring, 234 FULL packets per archive contain neither a '
            'road-tag start nor a road-tag reference. The disk is an archived control around '
            'the named anchor, not the complete moving-camera or live candidate set.',
            'Ten named Music Ruin chunks include all the stored plains target chunks, their typed '
            'reference holders and the separately loaded origin. Every saved counter is zero. '
            'The two world archives retain identical decompressed packets and timestamp values '
            '55669–55671, before the eighth-slice logged Savanna structure read at tick 55686.',
            'The outer native tick increments InhabitedTime before any spawn dispatch it admits. '
            'The persisted bytes do not establish player-proximity tick credit at the ruin before '
            'the archived write, nor loaded ticking status or an attempted spawn after it. '
            'A FULL read for structure geometry can exist with zero accumulated inhabited ticks.',
            'No raw per-type draw or placement denial was recovered for either missing species. '
            'Historical NATURAL and same-UUID pickup counts remain 24/30 and 9/10.',
        ],
        'native_or_formal_credit_added': 0, 'game_or_java_started': False,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--verify', action='store_true')
    args = parser.parse_args()
    content = json.dumps(build(), ensure_ascii=False, indent=2) + '\n'
    if args.verify:
        checked(OUTPUT.read_text() == content, OUTPUT)
    else:
        with OUTPUT.open('x', encoding='utf-8') as stream:
            stream.write(content)
    print(OUTPUT.relative_to(ROOT))


if __name__ == '__main__':
    main()
