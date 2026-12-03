"""Resolve the weather-sensitive clock at old post-house cadence instants."""

import argparse
from bisect import bisect_right
from collections import Counter
import json
from math import cos, floor, pi, sin
from struct import pack, unpack
from zipfile import ZipFile

from general_ecology_gap_audit_20261129 import AUDIT, MAPPED, ROOT, binding, checked
from general_ecology_post_house_live_history_20261203 import OUTPUT as HISTORY
from general_ecology_runtime04_six_candidate_trace_20261202 import OLD
from general_fixed_ecology_references_20261129 import ARCHIVE_DIGESTS, MC, source_ranges
from general_oil_historical_field_join_20261129 import record
from general_oil_player_stat_continuity_20261203 import load


OUTPUT = AUDIT / 'general-ecology-post-house-weather-bound-at-spawn-cadence-20261203.json'
OLD_CLOCK = AUDIT / 'general-ecology-post-house-night-clock-20261202.json'
WEATHER = OLD.parent / 'weather-observations.jsonl'
CADENCE = 400


def f32(value):
    return unpack('>f', pack('>f', value))[0]


def sun_factor(day_time):
    fraction = day_time / 24000.0 - .25
    angle = fraction - floor(fraction)
    correction = .5 - cos(angle * pi) / 2
    time = f32(f32(angle * 2 + correction) / 3)
    radians = f32(time * f32(f32(pi) * 2))
    index = int(f32(f32(radians * f32(10430.378)) + 16384)) & 65535
    native_cos = f32(sin(index * pi * 2 / 65536))
    return .5 + 2 * max(-.25, min(.25, native_cos))


def sky_darken(sun, rain, thunder):
    rain_factor = 1 - f32(rain * 5) / 16
    thunder_factor = 1 - f32(f32(thunder * rain) * 5) / 16
    return int((1 - sun * rain_factor * thunder_factor) * 11)


def archived_windows():
    previous = load(HISTORY)['older_named_post_house_windows_and_raw_birth_controls']
    checked(previous['raw_archive'] == binding(OLD), OLD)
    windows = previous['historical_window_bounds']
    bounds = [(w['initial_teleport']['tick'], w['end_tick_exclusive']) for w in windows]
    starts, ends = zip(*bounds, strict=True)
    checked(starts == tuple(sorted(set(starts))) and
            all(a <= b for a, b in bounds) and all(a <= b for a, b in zip(ends[:-1], starts[1:], strict=True)), bounds)
    cadence = {t: w['initial_teleport']['raw']
               for (a, b), w in zip(bounds, windows, strict=True)
               for t in range((a + CADENCE - 1) // CADENCE * CADENCE, b, CADENCE)}
    checked(len(cadence) == previous['clock_only_eligible_instants'] == 27 and len(windows) == 26, HISTORY)
    counts = Counter()
    exact = {tick: [] for tick in cadence}
    offset = 0
    with OLD.open('rb') as stream:
        for n, raw in enumerate(stream, 1):
            at = offset
            offset += len(raw)
            row = json.loads(raw)
            tick = row['game_tick']
            window = bisect_right(starts, tick) - 1
            if window < 0 or tick >= ends[window]:
                continue
            checked(row['day_time'] == tick and not any(
                key in row for key in ('night', 'rain', 'rain_level', 'thunder_level', 'sky_darken')), (n, tick))
            counts[row['kind']] += 1
            if tick in cadence:
                exact[tick].append({'row': row, 'raw': record(n, at, raw)})
    checked(counts == {'confirmed_natural_spawn': 168, 'observation_teleport_fixture': 26,
                       'qa_control_applied': 26, 'target_natural_competitor': 16}, counts)
    control, = [row for items in exact.values() for row in items]
    checked(control['row']['game_tick'] == 294000 and control['row']['species'] == 'minecraft:creeper',
            control)
    return cadence, counts, exact


def build():
    cadence, counts, exact_rows = archived_windows()
    weather = [json.loads(line) for line in WEATHER.read_bytes().splitlines()]
    times = [row['Time'] for row in weather]
    checked(times == [40822, 1579880] and not set(times) & cadence.keys(), times)
    cases = []
    pattern = Counter()
    for tick, provenance in sorted(cadence.items()):
        # ServerLevel computes skyDarken before incrementing game/day time; the
        # chunk tick and its reported gameTime % 400 condition are afterwards.
        sun = sun_factor(tick - 1)
        dry, rain, storm = (sky_darken(sun, *combo) for combo in ((0, 0), (1, 0), (1, 1)))
        # At maximum rain this is the thunder input needed for skyDarken >= 4.
        # The rounded number is for orientation, not a claim about weather telemetry.
        threshold = (1 - (7 / 11) / (sun * (1 - 5 / 16))) * (16 / 5)
        pattern[dry, rain, storm] += 1
        cases.append({
            'game_tick_in_bound_window': tick,
            'sky_update_day_time_input_if_days_advance_once_per_tick': (tick - 1) % 24000,
            'named_window': provenance,
            'simulated_sky_darken': {'dry': dry, 'max_rain_no_thunder': rain, 'max_rain_and_thunder': storm},
            'thunder_fraction_at_night_cutoff_with_max_rain_approx': round(threshold, 5),
            'same_tick_raw_records': exact_rows[tick],
        })
    checked(pattern == {(0, 3, 5): 26, (0, 3, 6): 1}, pattern)
    mapped = binding(MAPPED)
    checked(mapped['sha256'] == ARCHIVE_DIGESTS[MAPPED], MAPPED)
    with ZipFile(MAPPED) as archive:
        spans = source_ranges(archive, {
            MC + 'world/level/Level.java': [(369, 375), (595, 600), (758, 775)],
            MC + 'world/level/LevelTimeAccess.java': [(10, 14)],
            MC + 'world/level/dimension/DimensionType.java': [(95, 99)],
            MC + 'server/level/ServerLevel.java': [(290, 297), (303, 310), (363, 371)],
            MC + 'server/level/ServerChunkCache.java': [(333, 358)],
            MC + 'util/Mth.java': [(26, 31), (41, 47)],
        })
    return {
        'stage': 'post_house_cadence_instants_with_conditional_overworld_sky_bounds',
        'date_asia_shanghai': '2026-12-03',
        'existing_fixture_scope': binding(HISTORY), 'existing_direct_clock_source': binding(OLD_CLOCK),
        'archived_event_stream': binding(OLD), 'archived_weather_file': binding(WEATHER),
        'available_saved_weather_capture_ticks': times,
        'kinds_of_raw_rows_in_bound_named_windows': counts,
        'fixed_source': {'archive': mapped, 'spans': spans},
        'cadence_instants': cases,
        'interpretation': [
            'All 236 recorded lines in the 26 named fixture windows report equal game tick and day time. '
            'The 27 cadence instants assume the intervening day clock advanced normally. Earlier '
            'coordinator flags came from prior polls and are not same-tick rain or thunder strengths.',
            'For all 27, the exact source comparison gives skyDarken below 4 when thunder strength is '
            'zero, even at maximum rain. Full rain with full thunder gives at least 5. Therefore '
            'a source-time comparison alone cannot classify historical acceptance of the watchman day veto.',
            'The one same-tick row at 294000 is an already logged creeper in adjacent '
            'plains. It has no direct finalization stack or weather-strength fields and supplies no '
            'night-watchman candidate, rejection, natural join or saved UUID. Both weather snapshots '
            'lie outside these cadence instants.',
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
