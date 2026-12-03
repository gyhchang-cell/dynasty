"""Check the same private runtime's surface-water births as controls for Snail Maiden."""

import argparse
from collections import Counter
from hashlib import sha256
import importlib.util
import json
from math import floor
from zipfile import ZipFile

from general_ecology_gap_audit_20261129 import AUDIT, MAPPED, ROOT, binding, checked
from general_ecology_observed_phase_boundaries_20261202 import DATE, load
from general_ecology_oil_location_habitats_20261202 import Archive
from general_ecology_runtime04_six_candidate_trace_20261202 import OUTPUT as SIX_TRACE, RUNTIME, raw_rows
from general_ecology_saved_origin_join_20261202 import NBT_READER, PRIVATE, actual_spawner_stack
from general_fixed_ecology_references_20261129 import ARCHIVE_DIGESTS, BASE_DATA, MC, source_ranges


OUTPUT = AUDIT / 'general-ecology-runtime04-surface-water-birth-controls-20261202.json'
TYPES = {'minecraft:salmon': 'WATER_AMBIENT', 'minecraft:squid': 'WATER_CREATURE'}


def matching_native_control_traces():
    driver = RUNTIME / 'native-driver.jsonl'
    observer = RUNTIME / 'passive/observer.jsonl'
    joins, confirmed, births = {}, {}, {}
    for row, location in raw_rows(driver, {'driver_fresh_native_join_candidate', 'post_join_native_world_presence'}):
        if row['species'] not in TYPES:
            continue
        key = row['uuid']
        if row['kind'] == 'driver_fresh_native_join_candidate':
            checked(key not in joins, location)
            joins[key] = row, location
        else:
            checked(key not in confirmed, location)
            confirmed[key] = row, location
    for row, location in raw_rows(observer, {'fresh_declared_natural_join'}):
        if row['uuid'] in joins:
            checked(actual_spawner_stack(row['native_spawner_stack']), location)
            births[row['uuid']] = row, location
    checked(set(joins) == set(confirmed) == set(births) and len(joins) == 26, 'Changed control set')
    return driver, observer, joins, confirmed, births


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--verify', action='store_true')
    args = parser.parse_args()
    scope = load(SIX_TRACE)
    driver, observer, joins, presence, registry_births = matching_native_control_traces()
    checked(all(binding(path) in scope['native_coverage']['raw_inputs'] for path in (driver, observer)), SIX_TRACE)
    spec = importlib.util.spec_from_file_location('ecology_surface_water_nbt', NBT_READER)
    nbt = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(nbt)
    archive = Archive(PRIVATE, nbt.Nbt)
    level = PRIVATE / 'level.dat'
    overworld = nbt.read(level)['Data']['WorldGenSettings']['dimensions']['minecraft:overworld']['generator']
    checked(overworld['type'] == 'minecraft:noise' and overworld['settings'] == 'minecraft:overworld', level)
    for path in (MAPPED, BASE_DATA):
        checked(binding(path)['sha256'] == ARCHIVE_DIGESTS[path], path)
    member = 'data/minecraft/worldgen/noise_settings/overworld.json'
    with ZipFile(BASE_DATA) as data:
        raw = data.read(member)
        sea_level = json.loads(raw)['sea_level']
    counts = Counter()
    records = []
    for uuid, (row, join_ref) in joins.items():
        later, later_ref = presence[uuid]
        birth, birth_ref = registry_births[uuid]
        x, y, z = (floor(float(v)) for v in row['position'].strip('()').split(', '))
        expected = row['species']
        started = row['game_time']
        checked(started == birth['game_tick'] == later['observed_join_game_time']
                and later['presence_game_time'] > started
                and later['actual_entity_present_after_later_world_tick'] is True
                and row['loaded_from_disk'] is False and birth['species'] == later['species'] == expected
                and row['dimension'] == later['dimension'] == birth['dimension'] == 'minecraft:overworld',
                uuid)
        checked(sea_level - 13 <= y <= sea_level and row['biome'] == 'minecraft:river'
                and row['fluid'].startswith('net.minecraft.world.level.material.WaterFluid$')
                and row['support'].startswith('Block{minecraft:water}'), row)
        blocks = archive.readback_blocks((x, y, z))
        checked(all(value['Name'] == 'minecraft:water' for value in blocks.values()), (uuid, blocks))
        counts[expected] += 1
        records.append({
            'uuid': uuid, 'species': expected, 'fixed_native_category': TYPES[expected], 'position': [x, y, z],
            'live_join_game_tick': started, 'later_presence_game_tick': later['presence_game_time'],
            'driver_join_raw': join_ref, 'native_stack_observer_raw': birth_ref, 'later_live_raw': later_ref,
            'saved_center_column': blocks, 'native_stack': birth['native_spawner_stack'],
        })
    checked(counts == {'minecraft:squid': 14, 'minecraft:salmon': 12}, counts)
    snail = []
    for row in scope['per_species']['snail_maiden']['three_distinct_old_direct_candidate_positions']:
        pos = row['position']
        blocks = row['fixed_old_and_later_block_states']
        snail.append({'pos': pos, 'old_direct_callback_raw': row['old_direct_callback']['raw'],
                      'within_surface_y_band': sea_level - 13 <= pos[1] <= sea_level,
                      'saved_below_is_literal_water': blocks['support']['Name'] == 'minecraft:water',
                      'saved_above_is_literal_water': blocks['head']['Name'] == 'minecraft:water'})
    checked([r['saved_below_is_literal_water'] for r in snail] == [False, True, True], snail)
    with ZipFile(MAPPED) as source:
        exact = source_ranges(source, {
            MC + 'world/entity/SpawnPlacements.java': [(71, 77)],
            MC + 'world/entity/EntityType.java': [(249, 249), (264, 264)],
            MC + 'world/entity/MobCategory.java': [(8, 14)],
            MC + 'world/entity/animal/WaterAnimal.java': [(29, 33), (70, 74)],
            MC + 'world/level/NaturalSpawner.java': [(104, 119), (298, 315)],
        })
    receipt = {
        'stage': 'SAME_PRIVATE_RUNTIME_AQUATIC_POSITIVE_CONTROL_AND_SOURCE_COMPARISON',
        'date_asia_shanghai': DATE,
        'birth_trace': binding(SIX_TRACE), 'native_driver': binding(driver), 'native_observer': binding(observer),
        'private_saved_level': binding(level),
        'saved_region_inputs': [binding(path) for path in sorted(archive.paths)],
        'mc_forge_archive': binding(MAPPED), 'native_source': exact,
        'overworld_sea_level': {'base_archive': binding(BASE_DATA), 'member': member,
                               'member_sha256': sha256(raw).hexdigest(),
                               'source_value': sea_level, 'surface_rule_inclusive_y_band': [sea_level - 13, sea_level]},
        'native_verified_other_category_controls': dict(counts),
        'same_private_runtime_control_records': records,
        'three_snail_direct_positions_under_the_vanilla_comparator': snail,
        'interpretation': [
            'Squid and Salmon register the same IN_WATER placement and surface-water band. The generic type '
            'first demands water at the position and no redstone conductor above. The registered rule further '
            'checks sea level minus 13 to sea level, WATER-tag fluid below and literal water above.',
            'All 26 listed same-private-runtime controls have a NATURAL spawner frame, non-disk join and '
            'later same-object presence. The live center fluid and support were water. The later saved '
            'block column also supplies water above. It is an independent positive control for the helper, '
            'without inferring which event-listener override, if any, returned.',
            'These controls use WATER_CREATURE and WATER_AMBIENT. The missing Snail Maiden uses CREATURE '
            'even though its body is aquatic. Its connected habitat permits the gravel-bottom Y=50 sample '
            'where the literal-water projection does not satisfy the comparator lower water layer.',
        ],
        'credit_boundary': 'One surface-water band and vertical-column mechanism with two audit controls. '
                           'Closest formal comparators are EA-0090 underwater guardian sky exposure and '
                           'EA-0087 tropical fish group phenotype. Candidate only, no independent acceptance.',
        'births': [24, 30], 'same_uuid_pickups': [9, 10],
        'new_births': 0, 'formal_credit_added': 0, 'game_or_java_starts': 0,
    }
    text = json.dumps(receipt, indent=2, ensure_ascii=False) + '\n'
    if args.verify:
        checked(OUTPUT.read_text() == text, OUTPUT)
        print('Verified', OUTPUT.relative_to(ROOT))
    else:
        with OUTPUT.open('x', encoding='utf-8') as stream:
            stream.write(text)
        print('Wrote', OUTPUT.relative_to(ROOT))


if __name__ == '__main__':
    main()
