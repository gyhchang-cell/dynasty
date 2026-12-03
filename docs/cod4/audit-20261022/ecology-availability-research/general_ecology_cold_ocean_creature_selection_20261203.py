"""Build the pinned cold-ocean data pool and compare it with archived natural joins."""

import argparse
from bisect import bisect_right
from collections import Counter
import json
from math import floor
from zipfile import ZipFile

from general_ecology_gap_audit_20261129 import AUDIT, MAPPED, ROOT, binding, checked
from general_ecology_local_density_saved_readback_20261203 import OUTPUT as DENSITY
from general_ecology_post_house_live_history_20261203 import OLD_TABLE, vector
from general_ecology_private_jar_birth_inputs_20261202 import LAUNCH, OUTPUT as RELEASE
from general_ecology_runtime04_join_veto_boundaries_20261202 import inspect
from general_ecology_runtime04_registry_and_tags_20261202 import OUTPUT as REGISTRY, declarations, tag_sources
from general_ecology_runtime04_release_habitat_branches_20261202 import switch_decoder
from general_ecology_runtime04_six_candidate_trace_20261202 import OLD, OUTPUT as CROSSWALK, raw_rows
from general_ecology_runtime04_structure_spawn_table_20261203 import OUTPUT as STRUCTURE
from general_fixed_ecology_references_20261129 import ARCHIVE_DIGESTS, FORGE, MC, source_ranges
from general_oil_player_stat_continuity_20261203 import load


OUTPUT = AUDIT / 'general-ecology-cold-ocean-creature-selection-and-old-joins-20261203.json'
BIOME = 'minecraft:cold_ocean'
ANCHOR = (30, 30)
MONSTER = 'monster'
CREATURE = 'creature'


def tag_applies(resources, selector, references):
    if isinstance(selector, list):
        return any(tag_applies(resources, element, references) for element in selector)
    checked(isinstance(selector, str), selector)
    if not selector.startswith('#'):
        return selector == BIOME
    return BIOME in tag_sources(resources, selector, references)


def source_pools():
    registry = load(REGISTRY)
    raw, outer, nested = declarations(load(LAUNCH))
    checked(outer == registry['exact_outer_private_jars'] and len(nested) == 54, REGISTRY)
    vanilla_member = 'data/minecraft/worldgen/biome/cold_ocean.json'
    base, = raw[vanilla_member]
    checked(base['value']['spawners']['creature'] == [], base)
    selected = []
    types, references = Counter(), {}
    for p, items in sorted(raw.items()):
        if '/forge/biome_modifier/' not in p:
            continue
        for row in items:
            obj = row['value']
            kind = obj['type']
            types[kind] += 1
            if kind == 'forge:add_spawns' and tag_applies(raw, obj['biomes'], references):
                selected.append({'resource': p, 'archive_member': row,
                                 'data_entries': obj['spawners'] if isinstance(obj['spawners'], list)
                                 else [obj['spawners']]})
    checked(types == {'forge:add_spawns': 50, 'forge:add_features': 4, 'dynasty:ecology': 4,
                      'architectury:none_biome_mod_codec': 1, 'balm:balm': 1}, types)
    return base, selected, types, references


def actual_category_bindings():
    exact = load(RELEASE)['exact_private_jar']
    jar = ROOT / exact['path']
    checked(binding(jar) == exact, jar)
    with ZipFile(jar) as archive:
        d = switch_decoder()
        secondaries = 'com/dynasty/expansion/SecondaryMobs'
        parsed = d(archive.read(secondaries + '.class'), {'<clinit>'})
        by_id = {}
        rows = parsed['selected_methods'][0]['instructions']
        names = {'river_imp', 'drowning_ghost', 'carp_spirit', 'snail_maiden', 'crab_soldier'}
        for i, row in enumerate(rows):
            if not isinstance(row.get('resolved'), str) or row['resolved'] not in names:
                continue
            name = row['resolved']
            if rows[i + 11].get('resolved', {}).get('owner') != secondaries + '$Spec':
                continue
            flag = rows[i + 8]['opcode']
            checked(flag in {'iconst_0', 'iconst_1'} and name not in by_id, row)
            by_id[name] = {'category': CREATURE if flag == 'iconst_1' else MONSTER,
                           'spec_instructions': rows[i:i + 12]}
        checked(set(by_id) == names and by_id['snail_maiden']['category'] == CREATURE
                and all(by_id[name]['category'] == MONSTER for name in names - {'snail_maiden'}), by_id)
        content = 'com/dynasty/entity/DynastyEntities'
        methods = [inspect(archive, content, name, (8,), {5: category, 25: id_})
                   for name, category, id_ in (
                       ('lambda$static$1', 'CREATURE', 'imperial_soldier'),
                       ('lambda$static$13', 'MONSTER', 'rebel_general'),
                   )]
        blueprint = inspect(archive, 'com/dynasty/blueprint/BlueprintEntities', 'lambda$mob$10', (9,),
                            {6: 'MONSTER'})
        ecology = inspect(archive, 'com/dynasty/blueprint/EcologyBiomeModifier', 'modify',
                          (22, 38, 159, 162, 165, 204), {162: 'MONSTER', 204: 'm_48376_'})
        imperial = 'com/dynasty/entity/ImperialSoldier'
        soldier = inspect(archive, imperial, 'm_5545_', (3, 15, 24, 53, 65, 88),
                          {21: 'CHUNK_GENERATION', 50: 'm_217057_'})
        hierarchy = []
        for name in (imperial, 'net/minecraft/world/entity/PathfinderMob'):
            # The mod's class does not override the Mob instance obstruction. Vanilla parent is in
            # the mapped archive and is cited in native_source below.
            if name + '.class' in archive.namelist():
                binary = archive.read(name + '.class')
                checked(b'm_6914_' not in binary and d(binary, set())['parent'] ==
                        'net/minecraft/world/entity/PathfinderMob', imperial)
                hierarchy.append({'class': name, 'parent': d(binary, set())['parent']})
    return {'jar': exact, 'secondary_spec_initializers': by_id,
            'other_entity_builders': methods, 'monster_blueprint_factory': blueprint,
            'ecology_modifier_monster_only': ecology, 'soldier_instance_rule': soldier, 'soldier_hierarchy': hierarchy}


def validate_data_table(base, selected, sealed):
    typed = {f'dynasty:{name}': content['category'] for name, content in sealed['secondary_spec_initializers'].items()}
    typed.update({f'dynasty:{name}': MONSTER for name in ('xueju_mangguyu', 'baimu_mowu', 'youdeng_guimianfu',
                                                           'archer', 'assassin', 'royal_guard', 'rebel_general')})
    typed['dynasty:imperial_soldier'] = CREATURE
    data = {CREATURE: [], MONSTER: []}
    for item in selected:
        for r in item['data_entries']:
            data[typed[r['type']]].append({**r, 'source': item['resource']})
    kept = {r['type']: r['weight'] for r in data[CREATURE]}
    checked(base['value']['spawners']['creature'] == []
            and kept == {'dynasty:snail_maiden': 1, 'dynasty:imperial_soldier': 3}
            and all(r['minCount'] == r['maxCount'] == 1 for r in data[CREATURE]), data)
    return data


def historical_table():
    rows = []
    for i, row in enumerate(load(OLD_TABLE)['observations']):
        if row['kind'] != 'registered_species':
            continue
        for biome in row['biomes']:
            if biome['biome'] == BIOME:
                rows.append({'observation_index_zero_based': i, 'id': row['id'], 'category': row['category'],
                             'entries': biome['native_spawn_entries']})
    checked({r['id'] for r in rows} == {'river_imp', 'drowning_ghost', 'carp_spirit', 'snail_maiden', 'crab_soldier'}
            and [r['id'] for r in rows if r['category'] == CREATURE] == ['snail_maiden'], rows)
    return {'file': binding(OLD_TABLE), 'five_secondary_type_lists': rows,
            'reading': 'The original harness lists its 30 secondary types only. It did not query imperial_soldier.'}


def historic_ocean():
    snapshot = load(DENSITY)['archived_saved_snapshot_reads']
    older, later = [set(row['uuid'] for row in snapshot[name]['by_species']['snail_maiden'][0]['recorded_entities'])
                    for name in ('older_frozen_terrain_and_entities', 'later_retained_private_world')]
    checked(older == later and len(older) == 4, DENSITY)
    tps, intents, water, trace = [], {}, [], {}
    wanted = {'observation_teleport_fixture', 'qa_control_applied', 'confirmed_natural_spawn'}
    known_target_seen = 0
    for row, raw in raw_rows(OLD, wanted):
        if row['kind'] == 'observation_teleport_fixture':
            tps.append({'tick': row['game_tick'], 'reason': row['reason'], 'pos': row['pos'], 'raw': raw})
        elif row['kind'] == 'qa_control_applied':
            request = json.loads(row['control'])
            if request.get('observe_zone') == 'ocean':
                intents[row['game_tick']] = {'hold': request['hold_ticks'], 'raw': raw}
        else:
            x, y, z = vector(row['pos'])
            known_target_seen += int(row['species'] == 'dynasty:snail_maiden')
            matched = row['uuid'] in older
            exact = (floor(x) // 16, floor(z) // 16) == ANCHOR
            if not matched and not exact:
                continue
            case = {'raw': raw, 'entity_uuid': row['uuid'], 'species': row['species'],
                    'actual_position': [x, y, z], 'game_tick': row['game_tick'],
                    'loaded_from_disk': row['loaded_from_disk'], 'biome': row['biome'],
                    'natural_spawner_frame': any('NaturalSpawner.spawnCategoryForPosition' in f
                                                 for f in row.get('native_spawn_stack', []))}
            if matched:
                trace[row['uuid']] = case
            if exact:
                water.append(case)
    checked(older == trace.keys() and not known_target_seen
            and all(r['natural_spawner_frame'] and not r['loaded_from_disk'] for r in trace.values()), trace)
    scopes = {}
    for i, current in enumerate(tps):
        if current['reason'] != 'explicit_zone_ocean':
            continue
        begin = current['tick']
        after = tps[i + 1]
        direct = intents[begin]
        scopes[i] = {'teleport': current, 'intent': direct, 'next_teleport': after,
                     'upper_tick_exclusive': min(begin + direct['hold'], after['tick'])}
    sorted_lines = [p['raw']['line'] for p in tps]
    linked = []
    for row in water:
        i = bisect_right(sorted_lines, row['raw']['line']) - 1
        if i in scopes and scopes[i]['teleport']['tick'] <= row['game_tick'] < scopes[i]['upper_tick_exclusive']:
            linked.append(row)
    counts = Counter(r['species'] for r in linked)
    checked(len(scopes) == 27 and len(linked) == 7 and counts == {
        'dynasty:crab_soldier': 2, 'minecraft:squid': 2, 'dynasty:carp_spirit': 2, 'dynasty:river_imp': 1,
    }, counts)
    return {'file': binding(OLD), 'ocean_visit_to_next_teleport_or_hold_end': list(scopes.values()),
            'exact_anchor_chunk': ANCHOR,
            'exact_chunk_raw_natural_rows_all_ticks': dict(Counter(r['species'] for r in water)),
            'bounded_window_joins': linked, 'same_uuid_raw_natural_controls_retained_in_both_saves': trace}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--verify', action='store_true')
    args = parser.parse_args()
    base, declarations_, kinds, tags = source_pools()
    sealed = actual_category_bindings()
    pools = validate_data_table(base, declarations_, sealed)
    artifact = binding(MAPPED)
    checked(artifact['sha256'] == ARCHIVE_DIGESTS[MAPPED], MAPPED)
    with ZipFile(MAPPED) as zip_:
        native = source_ranges(zip_, {
            MC + 'world/entity/Mob.java': [(831, 842)],
            MC + 'world/entity/PathfinderMob.java': [(1, 37)],
            MC + 'world/level/NaturalSpawner.java': [(154, 179), (208, 222), (244, 263)],
            FORGE + 'event/ForgeEventFactory.java': [(218, 225), (978, 984)],
            FORGE + 'common/world/ForgeBiomeModifiers.java': [(150, 175)],
            MC + 'util/random/WeightedRandomList.java': [(32, 42)],
            MC + 'util/random/WeightedRandom.java': [(37, 50)],
        })
    result = {
        'stage': 'COLD_OCEAN_BASE_WEIGHTED_CREATURE_DECLARATIONS_AND_HISTORY',
        'date_asia_shanghai': '2026-12-03', 'six_point_evidence': binding(CROSSWALK),
        'fixed_structure_pool_scope': binding(STRUCTURE), 'private_pack_inventory': binding(REGISTRY),
        'historical_and_private_actor_controls': binding(DENSITY),
        'vanilla_biome_declaration': base, 'literal_applicable_spawn_declarations': declarations_,
        'source_modifier_counts': kinds, 'resolved_tag_entries': tags, 'sealed_type_and_modifier_bindings': sealed,
        'reconstructed_data_rows_before_runtime_event': pools,
        'older_actual_per_secondary_type_biome_entries': historical_table(), 'older_ocean_observation': historic_ocean(),
        'native_source_order_and_placement_checks': {'archive': artifact, 'ranges': native},
        'findings': [
            'The original per-type biome table has a live weight-one CREATURE row for the target. '
            'The pinned declarative cold ocean pool has a second CREATURE row, the weight-three '
            'imperial soldier from spawn_overworld_army. The three blueprint rows and the other '
            'secondary rows select MONSTER. The exact custom Dynasty ecology modifier also only adds '
            'MONSTER types. The old per-secondary table alone cannot detect the soldier.',
            'In base declared selection, dividing one by the total four is a conditional weight for '
            'a fresh draw from just those rows. It is not a runtime attempt probability. The game '
            'draws before placement and instance obstruction, so an incompatible soldier can still '
            'occupy weight in a water position. The default inherited Mob obstruction rejects liquid.',
            'The seven logged exact-chunk joins in the old named ocean windows use water or monster '
            'categories. Four adjacent old carp/crab UUIDs independently match a native stack and '
            'both saved checkpoints. They do not observe the target category, draw or callback.',
            'Actual legacy/effective stage pools, random selections, category returns and direct '
            'target UUID receipts were not captured for those old ocean attempts. A dynamic event '
            'may change the pool. Neither empty candidate status nor known loss of a draw is established.',
        ],
        'native_births': '24/30', 'same_uuid_pickup': '9/10', 'new_formal_or_native_credit': 0,
        'game_or_java_started': False,
    }
    rendered = json.dumps(result, ensure_ascii=False, indent=2) + '\n'
    if args.verify:
        checked(OUTPUT.read_text() == rendered, OUTPUT)
    else:
        with OUTPUT.open('x') as stream:
            stream.write(rendered)
    print('verified two declarative CREATURE rows and seven exact-chunk old ocean controls')


if __name__ == '__main__':
    main()
