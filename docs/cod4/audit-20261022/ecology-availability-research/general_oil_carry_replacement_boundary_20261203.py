"""Compare historical carry-and-rethrow code with the specific old oil and nearby rat observations."""

import argparse
from collections import Counter
from hashlib import sha256
import json
from math import dist
import subprocess
from zipfile import ZipFile

from general_ecology_gap_audit_20261129 import AUDIT, MAPPED, ROOT, binding, checked, ranges
from general_fixed_ecology_references_20261129 import ARCHIVE_DIGESTS, MC, source_ranges
from general_oil_historical_field_join_20261129 import BASE, OIL, record
from general_oil_player_stat_continuity_20261203 import OUTPUT as STATS, load
from general_oil_retained_holder_inventory_20261203 import OUTPUT as HOLDERS


OUTPUT = AUDIT / 'general-lantern-oil-mob-carry-replacement-boundary-20261203.json'
DESTINATIONS = AUDIT / 'general-oil-original-uuid-destination-fields-20261202.json'
FROZEN = BASE.parent / 'frozen-source-sha256.json'
INTEGRITY = BASE / 'phase8-integrity-during-run.json'
SOURCE = 'src/main/java/com/dynasty/expansion/SecondaryMob.java'
COMMIT = 'f2ae4856b3e8e407f9fabde360d0a1291cba08ca'
RAT = 'dynasty:clockwork_rat'
DOLPHIN = 'minecraft:dolphin'


def historical_code():
    subprocess.run(['git', 'merge-base', '--is-ancestor', COMMIT, 'HEAD'], cwd=ROOT, check=True)
    raw = subprocess.check_output(['git', 'show', f'{COMMIT}:{SOURCE}'], cwd=ROOT)
    hashed = sha256(raw).hexdigest()
    stage = load(INTEGRITY)
    checked(hashed == load(FROZEN)[SOURCE] and stage['frozen_unchanged'] and stage['phase8_runtime_inputs_unchanged'],
            SOURCE)
    lines = raw.decode().splitlines()
    checked('clockwork_rat' in lines[157] and 'inflate(2)' in lines[158]
            and '.orElse(items.get(0))' in lines[162] and 'split(1)' in lines[163]
            and 'spawnAtLocation(stolen)' in lines[341] and 'Cod4Stolen' in lines[342], SOURCE)
    return {'git_commit': COMMIT, 'git_source_file': SOURCE, 'sha256': hashed,
            'frozen_input_manifest': binding(FROZEN), 'phase8_input_integrity': binding(INTEGRITY),
            'exact_ranges': ranges(raw, [(79, 94), (158, 166), (342, 344)])}


def coords(value):
    return [float(v) for v in value.strip('()').split(', ')]


def known_scope(stats):
    prior = load(DESTINATIONS)
    locations = {}
    for row in prior['recorded_original_uuid_scope']['first_and_last_known_live_positions']:
        locations.setdefault(row['uuid'], {})[row['end']] = row
    result = {}
    for origin in stats['real_original_unit_drops']:
        uid = origin['entity_uuid']
        ends = locations[uid]
        result[uid] = (origin['death_game_tick'], ends['last']['world_tick'])
    return result


def scan_relevant_births(stats, dates):
    archive = BASE / 'events.jsonl'
    checked(binding(archive) == stats['historical_event_archive'], archive)
    birth_counts, same_time_as_oil = Counter(), Counter()
    candidates = []
    offset = 0
    for index, raw in enumerate(archive.open('rb'), 1):
        if b'"confirmed_natural_spawn"' in raw and (RAT.encode() in raw or DOLPHIN.encode() in raw):
            row = json.loads(raw)
            if (kind := row['species']) in (RAT, DOLPHIN):
                birth_counts[kind] += 1
                current = [key for key, (first, last) in dates.items() if first <= row['game_tick'] <= last]
                if current:
                    same_time_as_oil[kind] += 1
                    candidates.append({'raw': record(index, offset, raw), 'species': kind,
                                       'actor_uuid': row['uuid'], 'game_tick': row['game_tick'],
                                       'coordinates': coords(row['pos']), 'overlapping_oil_lookup_windows': current,
                                       'native_spawn_stack': row.get('native_spawn_stack'),
                                       'loaded_from_disk': row['loaded_from_disk']})
        offset += len(raw)
    checked(birth_counts == {DOLPHIN: 261, RAT: 32} and same_time_as_oil == {RAT: 1}, same_time_as_oil)
    rat, = candidates
    original, = rat['overlapping_oil_lookup_windows']
    checked(not rat['loaded_from_disk'] and rat['game_tick'] == 123363
            and any('NaturalSpawner.spawnCategoryForPosition' in frame for frame in rat['native_spawn_stack']),
            rat['raw'])
    interested = ('recover_existing_unpicked_natural_ItemEntity_' + original).encode()
    anchors = {}
    exact_rat_mentions = []
    offset = 0
    with archive.open('rb') as stream:
        for index, raw in enumerate(stream, 1):
            if rat['actor_uuid'].encode() in raw:
                exact_rat_mentions.append(record(index, offset, raw))
            if interested in raw:
                row = json.loads(raw)
                if abs(row['game_tick'] - rat['game_tick']) <= 23 or row['game_tick'] == dates[original][1]:
                    anchors[row['game_tick']] = {
                        'raw': record(index, offset, raw), 'same_original_item_uuid': original,
                        'coords': coords(row['pos']),
                        'distance_to_rat_birth_coordinates': dist(coords(row['pos']), rat['coordinates']),
                    }
            offset += len(raw)
    checked(set(anchors) == {123346, 123386, 123746}
            and all(row['distance_to_rat_birth_coordinates'] > 72 for row in anchors.values())
            and exact_rat_mentions == [rat['raw']], anchors)
    return {'file': binding(archive), 'all_observed_birth_rows': birth_counts,
            'birth_rows_while_an_oil_uuid_was_being_followed': same_time_as_oil,
            'only_matching_time_window_rat': rat, 'recovery_snapshots_around_rat_birth_and_window_end': anchors,
            'rat_exact_uuid_mentions': exact_rat_mentions,
            'comparison_bound': 'The distance compares independently logged coordinates at separate ticks. '
                                'There are no later tracking records for this particular rat.'}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--verify', action='store_true')
    args = parser.parse_args()
    stats = load(STATS)
    holder = load(HOLDERS)
    saved = holder['retained_world_snapshots']
    checked(all('dynasty:lantern_oil' not in v['entity_nbt']['cod4_stolen_stack_item_keys'] for v in saved.values()),
            HOLDERS)
    pinned = binding(MAPPED)
    checked(pinned['sha256'] == ARCHIVE_DIGESTS[MAPPED], MAPPED)
    with ZipFile(MAPPED) as arc:
        matching = source_ranges(arc, {
            MC + 'world/entity/Entity.java': [(221, 225), (1815, 1838), (2589, 2594)],
            MC + 'world/entity/Mob.java': [(365, 393), (540, 564), (687, 693)],
            MC + 'world/entity/animal/Dolphin.java': [(71, 80), (204, 223), (471, 527)],
            MC + 'world/entity/animal/Fox.java': [(460, 501)],
        })
    prior = AUDIT / 'independent-reviews/general-EA0028.json'
    old_dolphin = load(prior)
    checked(any('Toypickup' in row and 'each0' in row for row in old_dolphin['mandatory_package_constraints']), prior)
    result = {
        'stage': 'HISTORICAL_MOB_CARRY_CAN_REMOVE_SOURCE_ITEM_IDENTITY_WITH_NO_OBSERVED_OIL_CUSTODY',
        'date_asia_shanghai': '2026-12-03', 'saved_holder_endpoints': binding(HOLDERS),
        'historical_oil_drops_and_receiver_stats': binding(STATS),
        'frozen_dynasty_source': historical_code(),
        'same_archive_species_witnesses': scan_relevant_births(stats, known_scope(stats)),
        'native_support': {'archive': pinned, 'members': matching},
        'prior_explicit_zero_credit_item_play_comparator': binding(prior),
        'findings': [
            'The exact source frozen for the original QA run allows an empty-handed clockwork rat to '
            'prefer gear but fall back to any nonempty drop in the expanded box. It takes one item into '
            'Cod4Stolen and discards an emptied ItemEntity. The NBT for a held stack includes item data, '
            'without the loose-source UUID. A later death calls spawnAtLocation with that stack. The '
            'native helper constructs a new loose entity and may capture it as loot.',
            'One archived fresh natural rat overlapped the first oil lookup window. Its birth position '
            'was over 72 blocks from the oil positions recorded immediately before and after that birth. '
            'The original oil UUID remained independently live at t123746. There is no rat movement, '
            'theft, direct contact or item handoff record for this actor.',
            'Native Dolphin and Fox are fixed examples where a carried ItemStack can reappear in a new '
            'ItemEntity, with the animal as thrower in the release path. The old records show no new '
            'dolphin in a tracked oil window. Birth rows describe logged entry only and do not enumerate '
            'already-present mobs. Dolphin item play already has a zero-credit source review under EA-0028.',
            'A saved holder with the same material would still require a direct original-UUID-to-holder '
            'handoff before assigning identity. The archive presently records no such handoff or holder.',
        ],
        'native_births': '24/30', 'same_uuid_material_pickup': '9/10',
        'new_formal_or_native_credit': 0, 'game_or_java_started': False,
    }
    rendered = json.dumps(result, ensure_ascii=False, indent=2) + '\n'
    if args.verify:
        checked(OUTPUT.read_text() == rendered, OUTPUT)
    else:
        with OUTPUT.open('x') as stream:
            stream.write(rendered)
    print('verified original frozen clockwork-rat carry path and bounded same-window evidence')


if __name__ == '__main__':
    main()
