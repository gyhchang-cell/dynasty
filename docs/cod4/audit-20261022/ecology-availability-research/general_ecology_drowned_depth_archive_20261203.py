"""Bind actual archived river and cold-ocean Drowned to the fixed depth conditions."""

import argparse
from collections import Counter
from hashlib import sha256
import importlib.util
import json
from zipfile import ZipFile

from general_ecology_gap_audit_20261129 import AUDIT, MAPPED, binding, checked
from general_ecology_post_house_live_history_20261203 import vector
from general_ecology_runtime04_six_candidate_trace_20261202 import OLD, raw_rows
from general_ecology_saved_origin_join_20261202 import NBT_READER, PRIVATE, WORK, base_actors, region_records, uid
from general_fixed_ecology_references_20261129 import ARCHIVE_DIGESTS, BASE_DATA, MC, source_ranges


OUTPUT = AUDIT / 'general-ecology-drowned-river-depth-native-archive-support-20261203.json'
PRIOR = AUDIT / 'general-drowned-offhand-source-through-death-candidate-20261123.json'
REVIEW = AUDIT / 'general-drowned-offhand-actual-independent-overlap-review-20261126.json'
ID = 'minecraft:drowned'
WORLD_REGION = 'entities/r.-6.-3.mca'


def native_inputs():
    bindings = {path: binding(path) for path in (MAPPED, BASE_DATA)}
    checked(all(info['sha256'] == ARCHIVE_DIGESTS[path] for path, info in bindings.items()), bindings)
    with ZipFile(MAPPED) as archive:
        sources = source_ranges(archive, {
            MC + 'world/entity/monster/Drowned.java': [(78, 111)],
            MC + 'world/entity/SpawnPlacements.java': [(70, 77)],
            MC + 'data/tags/BiomeTagsProvider.java': [(86, 90)],
            MC + 'world/entity/EntityType.java': [(189, 193)],
        })
    members = {}
    with ZipFile(BASE_DATA) as data:
        for member, fields in (
            ('tags/worldgen/biome/more_frequent_drowned_spawns', 'values'),
            ('tags/worldgen/biome/is_river', 'values'),
            ('worldgen/noise_settings/overworld', 'sea_level'),
        ):
            artifact = f'data/minecraft/{member}.json'
            raw = data.read(artifact)
            members[member] = {'path': artifact, 'hash': sha256(raw).hexdigest(), 'value': json.loads(raw)[fields]}
        checked(members['worldgen/noise_settings/overworld']['value'] == 63, members)
        for biome in ('river', 'frozen_river', 'cold_ocean'):
            key = f'data/minecraft/worldgen/biome/{biome}.json'
            raw = data.read(key)
            value, = [row for row in json.loads(raw)['spawners']['monster'] if row['type'] == ID]
            members[biome] = {'path': key, 'hash': sha256(raw).hexdigest(), 'value': value}
    return {'pack_and_mapped_archives': list(bindings.values()), 'fixed_native_sources': sources,
            'data_members': members, 'strict_outside_river_exclusive_y_threshold': 58}


def archive_witnesses():
    spec = importlib.util.spec_from_file_location('drowned_habitat_nbt', NBT_READER)
    nbt = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(nbt)
    worlds = (WORK / 'live-run1/world', WORK / 'static-handoff-20261024/world', PRIVATE)
    stored = []
    for world in worlds:
        bound, raw = region_records(world / WORLD_REGION, world, nbt.Nbt)
        where, address, mob = next((ref, index, obj) for ref, mobs in raw for index, obj in base_actors(mobs)
                                   if obj['id'] == ID and obj.get('forge:spawn_type') == 'NATURAL')
        stored.append({'region': bound, 'position': mob['Pos'], 'uuid': uid(mob['UUID']), 'packet': where,
                       'address_in_entity_list': address, 'persisted_origin': mob['forge:spawn_type']})
    uuid, = {r['uuid'] for r in stored}
    by_biome = {}
    river_high = Counter()
    joined = []
    ids = set()
    for row, anchor in raw_rows(OLD, {'confirmed_natural_spawn'}):
        if row['species'] != ID:
            continue
        y = int(vector(row['pos'])[1])
        checked(row['loaded_from_disk'] is False and row['uuid'] not in ids, (row, anchor))
        ids.add(row['uuid'])
        zone = by_biome.setdefault(row['biome'], Counter())
        zone[y] += 1
        if row['biome'] == 'minecraft:river' and y >= 58:
            river_high[y] += 1
        if row['uuid'] == uuid:
            joined.append({'event': row, 'raw': anchor})
    checked({name: sum(row.values()) for name, row in by_biome.items()} ==
            {'minecraft:river': 215, 'minecraft:cold_ocean': 34, 'minecraft:ocean': 1}
            and max(by_biome['minecraft:cold_ocean']) == 56 and river_high[62] > 0, by_biome)
    witness, = joined
    checked(witness['event']['biome'] == 'minecraft:river' and vector(witness['event']['pos'])[1] >= 58, witness)
    return {'event_file': binding(OLD), 'count_by_biome_and_integer_y': {
        biome: dict(sorted(counts.items())) for biome, counts in by_biome.items()},
            'river_entries_at_or_above_untagged_threshold': dict(sorted(river_high.items())),
            'one_event_to_saved_uuid_chain': {'origin_raw': witness, 'same_actor_in_three_archives': stored}}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--verify', action='store_true')
    args = parser.parse_args()
    receipt = {
        'stage': 'DROWNED_FIXED_DEPTH_POLICY_WITH_ARCHIVAL_COMPARISON_NO_NEW_REFERENCE_CREDIT',
        'date_asia_shanghai': '2026-12-03', 'prior_scope_bindings': [binding(PRIOR), binding(REVIEW)],
        'fixed_depth_condition': native_inputs(), 'historical_drowned_rows': archive_witnesses(),
        'findings': [
            'The fixed river tag uses the 1-in-15 Drowned placement branch and waives the untagged '
            'sea-level-minus-five test. Untagged water requires y strictly below 58 in a vanilla '
            'sea-level-63 world and has a separate 1-in-40 check. Both branches still require '
            'water below and the remaining common checks for the documented spawn reason.',
            'All 34 cold-ocean Drowned outcomes use y<=56 and the river archive includes multiple '
            'higher cases. One old logged non-disk river entity at or above y58 later has the exact '
            'same UUID and NATURAL NBT in three saved copies. The old observer omits that vanilla '
            'actor’s native stack. These archives record neither failed rolls nor the live list weight.',
            'The Drowned are MONSTER. The comparison explains a location stage independently of the '
            'Snail Maiden’s connected-water callback, and adds no CREATURE admission evidence. '
            'The underlying placement source was already read in the Drowned offhand lane. Credit '
            'only the new historical supporting comparison, with no formal mechanism increment.',
        ],
        'native_births': '24/30', 'same_uuid_pickups': '9/10', 'formal_credit_added': 0,
        'native_credit_added': 0, 'game_or_java_starts': 0,
    }
    payload = json.dumps(receipt, ensure_ascii=False, indent=2) + '\n'
    if args.verify:
        checked(OUTPUT.read_text() == payload, OUTPUT)
    else:
        with OUTPUT.open('x', encoding='utf-8') as handle:
            handle.write(payload)
    print('verified 250 old Drowned events and the one high-river event-to-NBT UUID chain')


if __name__ == '__main__':
    main()
