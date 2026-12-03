"""Read native axolotl cohort age assignment and one later same-UUID admission control."""

import argparse
from collections import Counter
from hashlib import sha256
import importlib.util
import json
from zipfile import ZipFile

from general_ecology_gap_audit_20261129 import AUDIT, MAPPED, binding, checked
from general_ecology_runtime04_six_candidate_trace_20261202 import OLD, RUNTIME, raw_rows
from general_ecology_saved_origin_join_20261202 import (
    NBT_READER, PRIVATE, WORK, actual_spawner_stack, base_actors, region_records, uid,
)
from general_fixed_ecology_references_20261129 import ARCHIVE_DIGESTS, BASE_DATA, FORGE, LEDGER, MC, source_ranges
from general_oil_player_stat_continuity_20261203 import load


OUTPUT = AUDIT / 'general-ecology-axolotl-ordinal-cohort-age-and-admission-candidate-20261203.json'
SPECIES = 'minecraft:axolotl'
OLD_ENTITY_REGION = 'entities/r.1.0.mca'
LATER_ENTITY_REGION = 'entities/r.-6.-3.mca'
COMPARATORS = {
    'EA-0018': 'Hereditary variant and parent payload survive eggs, stacks and buckets. No birth-order or '
               'persistent genetic ownership is inferred from the separate fresh group initialization.',
    'EA-0051': 'The accepted axolotl mechanism is damage-driven play-dead memory and recovery. Its fixed file '
               'includes finalizeSpawn elsewhere, but no damage, attacker or recovery triggers this age rule.',
    'EA-0087': 'Tropical fish uses the initiating fish phenotype or its stop-schooling branch. Here the '
               'distinction is the group counter assigning juvenile status after two initialized adults. '
               'The shared axolotl colors are supporting context and receive zero identity credit.',
    'EA-0092': 'Egg impact can request zero, one, or four young. Axolotl age depends on finalization ordinal '
               'inside a weighted native biome group, and a bucket exits before this group policy.',
    'EA-0096': 'Decoration-time CREATURE budgeting is a different route from live AXOLOTLS finalization. '
               'Instantiated and saved adult counts are not derived from the weighted group-size fields.',
}


def fixed_sources():
    pins = [binding(path) for path in (MAPPED, BASE_DATA)]
    checked(all(bound['sha256'] == ARCHIVE_DIGESTS[path]
                for bound, path in zip(pins, (MAPPED, BASE_DATA))), pins)
    with ZipFile(MAPPED) as source:
        chain = source_ranges(source, {
            MC + 'world/entity/animal/axolotl/Axolotl.java': [(110, 147), (444, 459), (490, 501), (525, 538)],
            MC + 'world/entity/AgeableMob.java': [(27, 40), (88, 99), (163, 198)],
            MC + 'world/entity/EntityType.java': [(172, 172)],
            MC + 'world/entity/SpawnPlacements.java': [(63, 71)],
            MC + 'world/level/NaturalSpawner.java': [(139, 190), (208, 225)],
            FORGE + 'event/ForgeEventFactory.java': [(263, 289)],
            FORGE + 'event/entity/living/MobSpawnEvent.java': [(263, 274), (328, 346)],
        })
    entries = {}
    names = ('lush_caves', 'cold_ocean', 'forest')
    with ZipFile(BASE_DATA) as pack:
        for biome in names:
            path = f'data/minecraft/worldgen/biome/{biome}.json'
            raw = pack.read(path)
            rows = json.loads(raw)['spawners']['axolotls']
            entries[biome] = {'member': path, 'sha256': sha256(raw).hexdigest(), 'rows': rows}
        tag = 'data/minecraft/tags/blocks/axolotls_spawnable_on.json'
        tag_data = pack.read(tag)
    checked(json.loads(tag_data)['values'] == ['minecraft:clay'] and entries['lush_caves']['rows'] ==
            [{'type': SPECIES, 'weight': 10, 'minCount': 4, 'maxCount': 6}]
            and not entries['cold_ocean']['rows'] and not entries['forest']['rows'], entries)
    return {'archives': pins, 'source_spans': chain, 'base_spawn_rows': entries,
            'base_support_tag': {'member': tag, 'sha256': sha256(tag_data).hexdigest(), 'values': ['minecraft:clay']}}


def saved_rows(world, rel, nbt):
    region = world / rel
    _, chunks = region_records(region, world, nbt)
    found = {}
    for packet, entities in chunks:
        for address, actor in base_actors(entities):
            if actor['id'] != SPECIES:
                continue
            key = uid(actor['UUID'])
            checked(key not in found and actor.get('forge:spawn_type') == 'NATURAL', key)
            found[key] = {'chunk_packet': packet, 'entity_path': address, 'position_at_save': actor['Pos'],
                          'age_at_save': actor['Age'], 'variant_at_save': actor['Variant'],
                          'spawn_type': actor['forge:spawn_type']}
    return binding(region), found


def historical_scope():
    spec = importlib.util.spec_from_file_location('axolotl_saved_age_nbt', NBT_READER)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    earlier = {}
    for row, anchor in raw_rows(OLD, {'confirmed_natural_spawn'}):
        if row['species'] != SPECIES:
            continue
        key = row['uuid']
        checked(row['biome'] == 'minecraft:lush_caves' and not row['loaded_from_disk'] and key not in earlier, row)
        earlier[key] = {'record': row, 'raw': anchor}
    checked(len(earlier) == 231, len(earlier))
    original, old = saved_rows(WORK / 'live-run1/world', OLD_ENTITY_REGION, module.Nbt)
    handoff, static = saved_rows(WORK / 'static-handoff-20261024/world', OLD_ENTITY_REGION, module.Nbt)
    retained, private_old = saved_rows(PRIVATE, OLD_ENTITY_REGION, module.Nbt)
    checked(old.keys() == static.keys() == private_old.keys() and old.keys() <= earlier.keys()
            and len(old) == 3, old)
    same_age = Counter(a['age_at_save'] for a in old.values())
    checked(same_age == {0: 3} and all(r['age_at_save'] == 0 for r in private_old.values()), same_age)

    driver = RUNTIME / 'native-driver.jsonl'
    observer = RUNTIME / 'passive/observer.jsonl'
    current_region, later = saved_rows(PRIVATE, LATER_ENTITY_REGION, module.Nbt)
    key, = later
    checked(key not in earlier, key)
    present = {r['kind']: {'record': r, 'raw': a} for r, a in raw_rows(driver, {
        'driver_fresh_native_join_candidate', 'post_join_native_world_presence',
    }) if r['uuid'] == key}
    joined = present['driver_fresh_native_join_candidate']['record']
    live = present['post_join_native_world_presence']['record']
    actual, location = next((r, a) for r, a in raw_rows(observer, {'fresh_declared_natural_join'}) if r['uuid'] == key)
    checked(joined['biome'] == 'minecraft:lush_caves' and joined['support'] == 'Block{minecraft:clay}'
            and not joined['loaded_from_disk'] and joined['game_time'] == actual['game_tick'] == live['observed_join_game_time']
            and live['presence_game_time'] == joined['game_time'] + 1 and live['actual_entity_present_after_later_world_tick']
            and actual_spawner_stack(actual['native_spawner_stack']), (joined, live, actual))
    return {'older_natural_event_stream': binding(OLD), 'original_log_count': len(earlier),
            'older_three_same_uuid_saved_witnesses': {key: {'origin': earlier[key], 'saved': row}
                                                     for key, row in old.items()},
            'original_checkpoint_and_later_region_reads': [original, handoff, retained],
            'private_driver': binding(driver), 'private_observer': binding(observer),
            'independent_same_uuid_private_control': {'uuid': key, 'driver_records': present,
                                                      'native_stack_record': {'record': actual, 'raw': location},
                                                      'saved': later[key], 'region': current_region}}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--verify', action='store_true')
    args = parser.parse_args()
    ledger = load(LEDGER)
    comparisons = {row['id']: {'semantic_key': row['semantic_key'], 'comparison': COMPARATORS[row['id']]}
                   for row in ledger['accepted'] if row['id'] in COMPARATORS}
    checked(comparisons.keys() == COMPARATORS.keys(), comparisons)
    receipt = {
        'stage': 'AUTHOR_CANDIDATE_AXOLOTL_ORDINAL_GROUP_AGE_BEFORE_ADMISSION',
        'date_asia_shanghai': '2026-12-03', 'fixed_sources': fixed_sources(), 'archived_controls': historical_scope(),
        'dedup': {'ledger': binding(LEDGER), 'formal_count': ledger['independently_accepted'], 'comparisons': comparisons},
        'mechanism': 'With ordinary fresh default group data, the first two initialized members retain '
                     'default adult age. At group count >=2 the next member receives age -24000. '
                     'AgeableMob skips its generic juvenile lottery for this data and increments the '
                     'counter before the add request. The first group data also holds two independent '
                     'common variant draws; a bucket return skips both this group initialization and increment.',
        'commit_boundary': 'The age threshold counts normal finalization calls, not accepted adults. '
                           'A Forge event can replace group data, cancel initialization and return null, '
                           'or separately mark entity admission canceled. Missing placement prevents a '
                           'candidate from advancing the default group counter.',
        'archived_fit': 'The newly joined private control has clay support and a native NATURAL stack, '
                        'a next-tick same-UUID level readback and saved NATURAL NBT. Three older logged '
                        'actors also match stored UUIDs. Age=0 in these later records gives no group '
                        'ordinal, initial age, or proof two prior adults were present. AXOLOTLS is a '
                        'separate category and its admission does not close a Dynasty CREATURE gap.',
        'proposal_boundary': 'At most one ordinal adult-to-juvenile initialization reference. The color '
                             'palette, clay tag, archived actor count and Forge outcomes add zero credit.',
        'native_births': '24/30', 'same_uuid_pickups': '9/10', 'formal_credit_added': 0,
        'native_credit_added': 0, 'game_or_java_starts': 0,
    }
    encoded = json.dumps(receipt, ensure_ascii=False, indent=2) + '\n'
    if args.verify:
        checked(OUTPUT.read_text() == encoded, OUTPUT)
    else:
        with OUTPUT.open('x', encoding='utf-8') as handle:
            handle.write(encoded)
    print('verified ordinal age assignment and one private native axolotl stack, level readback and save chain')


if __name__ == '__main__':
    main()
