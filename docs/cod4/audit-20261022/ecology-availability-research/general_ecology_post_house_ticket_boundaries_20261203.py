"""Bind the old post-house witness to separate view and simulation ticket paths."""

import argparse
import json
from math import floor
from zipfile import ZipFile

from general_ecology_gap_audit_20261129 import AUDIT, MAPPED, ROOT, binding, checked, ranges
from general_ecology_night_watchman_cross_chunk_entry_20261203 import (
    ADJACENT_CHUNK, OUTPUT as WATCHMAN, TARGET_CHUNK,
)
from general_ecology_post_house_live_history_20261203 import OUTPUT as HISTORY, vector
from general_ecology_saved_origin_join_20261202 import ACCEPTANCE, WORK
from general_fixed_ecology_references_20261129 import ARCHIVE_DIGESTS, MC, source_ranges
from general_oil_player_stat_continuity_20261203 import load


OUTPUT = AUDIT / 'general-ecology-post-house-old-view-and-simulation-tickets-20261203.json'
PROPS = WORK / 'live-run1/server.properties'
SAVED_SETTINGS = ACCEPTANCE / 'static-creature-gaps/saved-server-properties.txt'
PIN = ACCEPTANCE / 'static-creature-gaps/input-sha256.json'
ENTITY_TICKING_LEVEL = 31


def fixed_properties():
    raw = PROPS.read_bytes()
    original = binding(PROPS)
    duplicate = binding(SAVED_SETTINGS)
    pin = load(PIN)
    checked(raw == SAVED_SETTINGS.read_bytes()
            and original['sha256'] == pin['input_files'][original['path']], PROPS)
    governed, line_numbers = {}, []
    for number, line in enumerate(raw.decode().splitlines(), 1):
        name, _, value = line.partition('=')
        if name in {'simulation-distance', 'view-distance'}:
            checked(name not in governed, name)
            governed[name] = int(value)
            line_numbers.append((number, number))
    checked(governed == {'view-distance': 3, 'simulation-distance': 3}, governed)
    return {'original': original, 'older_identical_saved_properties': duplicate, 'older_source_pin': binding(PIN),
            'relevant_ranges': ranges(raw, line_numbers), 'settings': governed}


def distances(centre, candidate):
    dx, dz = (abs(a - b) for a, b in zip(centre, candidate, strict=True))
    return max(dx, dz)


def watchman_static_geometry(settings, named_site, history):
    start, = {vector(row['initial_teleport']['pos']) for row in
              history['older_named_post_house_windows_and_raw_birth_controls']['historical_window_bounds']}
    cx, _, cz = start
    centre = (floor(cx) // 16, floor(cz) // 16)
    checked(centre == (47, -40), start)
    view = settings['view-distance']
    simulation = settings['simulation-distance']
    tracker_base = max(0, ENTITY_TICKING_LEVEL - simulation)
    all_chunks = {tuple(candidate) for route in named_site['position_routes']
                  for candidate in route['seed_chunks_in_unfiltered_four_step_geometry_bound']}
    per_chunk = []
    for candidate in sorted(all_chunks):
        steps = distances(centre, candidate)
        center2d_sq = (candidate[0] * 16 + 8 - cx) ** 2 + (candidate[1] * 16 + 8 - cz) ** 2
        per_chunk.append({
            'chunk': candidate, 'eight_neighbor_distance_from_fixture_chunk': steps,
            'view_tracker_would_request_player_ticket': steps <= view,
            'view_tracker_ticket_level_if_present': ENTITY_TICKING_LEVEL if steps <= view else None,
            'model_simulation_tracker_level_from_only_fixture_player': tracker_base + steps,
            'model_simulation_tracker_entity_ticking_allows': tracker_base + steps <= ENTITY_TICKING_LEVEL,
            'model_center_distance_squared': center2d_sq,
            'nominal_chunk_center_range_check_under_128': center2d_sq < 128 ** 2,
        })
    by_chunk = {row['chunk']: row for row in per_chunk}
    checked(all(by_chunk[key]['eight_neighbor_distance_from_fixture_chunk'] == 2
                and by_chunk[key]['view_tracker_would_request_player_ticket']
                and by_chunk[key]['model_simulation_tracker_level_from_only_fixture_player'] == 30
                for key in (TARGET_CHUNK, ADJACENT_CHUNK)), by_chunk)
    return {'named_fixture_xyz': start, 'named_fixture_player_chunk': centre, 'scope_origin_and_candidate_chunks': per_chunk}


def build():
    settings = fixed_properties()
    trace = load(WATCHMAN)
    checked(trace['older_runtime_observed_pool_and_direct_callbacks'] == binding(HISTORY), WATCHMAN)
    native = binding(MAPPED)
    checked(native['sha256'] == ARCHIVE_DIGESTS[MAPPED], MAPPED)
    with ZipFile(MAPPED) as archive:
        source = source_ranges(archive, {
            MC + 'server/dedicated/DedicatedServer.java': [(155, 161)],
            MC + 'server/dedicated/DedicatedServerProperties.java': [(81, 82)],
            MC + 'server/dedicated/DedicatedPlayerList.java': [(15, 21)],
            MC + 'server/players/PlayerList.java': [(718, 722), (821, 843)],
            MC + 'server/level/ChunkMap.java': [(362, 370), (864, 870), (967, 980), (999, 1010), (1306, 1308)],
            MC + 'server/level/ChunkHolder.java': [(330, 347), (398, 407)],
            MC + 'server/level/ChunkLevel.java': [(6, 9), (31, 49), (51, 57)],
            MC + 'server/level/ChunkTracker.java': [(34, 64)],
            MC + 'server/level/DistanceManager.java': [(38, 47), (109, 124), (237, 267), (279, 300),
                                                    (435, 446), (477, 510), (545, 547)],
            MC + 'server/level/ServerChunkCache.java': [(70, 81), (333, 363)],
            MC + 'server/level/ServerLevel.java': [(206, 214), (359, 361), (1174, 1183), (1465, 1475)],
            MC + 'world/level/entity/PersistentEntitySectionManager.java': [(144, 157), (327, 333)],
        })
    geometry = watchman_static_geometry(settings['settings'], trace, load(HISTORY))
    return {
        'stage': 'old_post_house_view_and_simulation_ticket_source_and_fixture_boundaries',
        'date_asia_shanghai': '2026-12-03',
        'exact_retained_properties': settings,
        'raw_named_fixture_dedup_and_cross_border_inputs': binding(WATCHMAN),
        'fixed_minecraft_forge_input': {'archive': native, 'source_ranges': source},
        'ordinary_single_player_steady_state_model': geometry,
        'limits': [
            'Archived view-distance and simulation-distance independently equal three. View range'
            ' drives queued regular player tickets at level 31; simulation uses a separate ticket'
            ' tracker seeded at 28. Eight-way propagation yields simulation level 30 at each'
            ' of the two relevant chunks if the player remains at the fixture position.',
            'A regular player view ticket is a request. The holder publishes entity ticking only'
            ' after the asynchronous radius-two FULL chunk future completes. The native natural'
            ' candidate check queries entity-manager visibility. It does not directly query the'
            ' independent simulation-ticket tracker. The similarly named entity tick check'
            ' intersects both paths, and ordinary block ticks consult their simulation range.',
            'The nominal player positions, threshold and archived settings make both chunks'
            ' plausible once the ordinary player tickets settle. They supply neither the promotion'
            ' completion tick nor the actual attempt phase for a Night Watchman. The static'
            ' route bound includes geometrically possible seeds; it does not count useful draws.',
            'No saved forced-chunk override appears in either preserved level used for the'
            ' route audit. That cannot establish absence of transient tickets during history.',
        ],
        'native_counts_retained': {'birth': '24/30', 'same_uuid_pickup': '9/10'},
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
