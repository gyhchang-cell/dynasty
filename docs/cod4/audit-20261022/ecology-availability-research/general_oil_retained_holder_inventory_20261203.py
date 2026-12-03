"""Query archived entity and inventory NBT for the nine original oil identities or a held oil stack."""

import argparse
from collections import Counter
import importlib.util
import json
from zipfile import ZipFile

from general_ecology_gap_audit_20261129 import AUDIT, ROOT, binding, checked
from general_ecology_private_jar_birth_inputs_20261202 import LAUNCH
from general_ecology_runtime04_release_habitat_branches_20261202 import switch_decoder
from general_ecology_runtime04_observer_and_pool_20261202 import released_methods
from general_ecology_saved_origin_join_20261202 import NBT_READER, PRIVATE, WORK, base_actors, region_records, uid
from general_oil_destination_fields_20261202 import read_chunk
from general_oil_historical_field_join_20261129 import OIL
from general_oil_player_stat_continuity_20261203 import MANIFEST, OUTPUT as STATS, load


OUTPUT = AUDIT / 'general-lantern-oil-retained-holder-inventory-20261203.json'
PREVIOUS = AUDIT / 'general-oil-original-uuid-destination-fields-20261202.json'
LOOTR = 'mods/lootr-forge-1.20-0.7.35.94.jar'
INTERESTING_TYPES = {'dynasty:clockwork_rat', 'minecraft:fox', 'minecraft:allay', 'minecraft:piglin',
                     'minecraft:hopper_minecart', 'dynasty:swindler'}


def oil_fields(node, path=()):
    if isinstance(node, dict):
        if node.get('id') == OIL:
            yield {'nbt_path': path, 'slot': node.get('Slot'), 'count': node.get('Count'),
                   'is_positive_stack': type(node.get('Count')) is int and node['Count'] > 0}
        for name, value in node.items():
            if name != 'Passengers':
                yield from oil_fields(value, (*path, name))
    elif isinstance(node, list):
        for index, child in enumerate(node):
            yield from oil_fields(child, (*path, index))


def scan_entities(world, nbt, required_ids, positions, manifest=None):
    files, matching, stacks = [], [], []
    all_types, counts, special_types, stolen = Counter(), Counter(), Counter(), Counter()
    for path in sorted(world.glob('**/entities/r.*.*.mca')):
        checked(path.resolve() == path, path)
        header, sections = region_records(path, world, nbt)
        if manifest is not None:
            checked(manifest[str(path.relative_to(world))] == header['sha256'], path)
        files.append(header)
        counts['entity_chunks'] += len(sections)
        for location, entities in sections:
            for index, actor in base_actors(entities):
                entity_type = actor['id']
                all_types[entity_type] += 1
                near = location['dimension'] == 'minecraft:overworld' and tuple(location['chunk']) in positions
                if near:
                    counts['actors_in_first_and_last_lookup_chunks'] += 1
                    if entity_type in INTERESTING_TYPES:
                        special_types[entity_type] += 1
                    if actor.get('CanPickUpLoot') == 1:
                        counts['nearby_mobs_with_pickup_loot_flag'] += 1
                if holder := actor.get('Cod4Stolen'):
                    stolen[holder.get('id', '(missing)')] += 1
                entity = uid(actor['UUID']) if 'UUID' in actor else None
                found = list(oil_fields(actor))
                if found or entity in required_ids:
                    evidence = {'region_record': location, 'root_and_passenger_indices': index,
                                'id': entity_type, 'entity_uuid': entity, 'pos': actor.get('Pos'),
                                'oil_stack_paths': found}
                    if found:
                        stacks.append(evidence)
                    if entity in required_ids:
                        matching.append(evidence)
    checked(bool(files) and sum(all_types.values()) > 900, world)
    return {
        'regions': files, 'active_packets_read': counts['entity_chunks'], 'actors_read': sum(all_types.values()),
        'tracked_actor_types_all_regions': {key: all_types[key] for key in sorted(INTERESTING_TYPES)},
        'tracked_actor_types_in_lookup_chunks': {key: special_types[key] for key in sorted(INTERESTING_TYPES)},
        'actors_in_lookup_chunks': counts['actors_in_first_and_last_lookup_chunks'],
        'mob_pickup_flags_in_lookup_chunks': counts['nearby_mobs_with_pickup_loot_flag'],
        'cod4_stolen_stack_item_keys': dict(stolen),
        'original_item_uuid_matches': matching, 'actors_with_oil_stack_fields': stacks,
    }


def scan_player_storage(world, nbt, profile):
    result = {}
    for path in sorted((world / 'playerdata').glob('*.dat*')):
        checked(path.resolve() == path, path)
        native = nbt.read(path)
        identity = uid(native['UUID'])
        checked(identity == profile == path.name.split('.', 1)[0], path)
        result[path.suffix[1:]] = {
            'file': binding(path), 'uuid': identity, 'inventory_slots_native': len(native['Inventory']),
            'ender_slots_native': len(native.get('EnderItems', ())), 'oil_stack_fields': list(oil_fields(native)),
        }
    checked(set(result) == {'dat', 'dat_old'}, world)
    return result


def scan_containers(world, nbt, positions):
    packets, records, stacks = [], [], []
    for x, z in sorted(positions):
        opened = read_chunk(world, f'region/r.{x // 32}.{z // 32}.mca', (x, z), nbt)
        if opened is None:
            packets.append({'omitted_chunk': [x, z]})
            continue
        root, loc = opened
        packets.append(loc)
        for entity in root['block_entities']:
            row = {
                'block_entity': entity['id'], 'xyz': [entity.get(axis) for axis in 'xyz'],
                'plain_item_slots': len(entity.get('Items', ())), 'oil_stack_fields': list(oil_fields(entity)),
            }
            if 'tileId' in entity and entity['id'].startswith('lootr:'):
                tile = uid(entity['tileId'])
                relative = f'data/lootr/{tile[0]}/{tile[:2]}/{tile}.dat'
                row['lootr_inventory_storage'] = {
                    'container_uuid': tile, 'opened_players_native_field': entity.get('LootrOpeners'),
                    'expected_relative_file': relative, 'present': (world / relative).is_file(),
                }
            records.append(row)
            if row['oil_stack_fields']:
                stacks.append(row)
    return {
        'packets_in_first_and_last_lookup_chunks': packets,
        'containers': records, 'containers_with_oil_stack_fields': stacks,
        'recorded_lootr_storage_exists': (world / 'data/lootr').exists(),
    }


def inspect_lootr():
    host = PRIVATE.parents[1]
    path = host / LOOTR
    hashed = binding(path)
    checked(hashed['sha256'] == load(LAUNCH)['final_private_files_sha256'][LOOTR], path)
    decode = switch_decoder()
    with ZipFile(path) as jar:
        ref = 'noobanidus/mods/lootr/data/'
        data = released_methods(jar, decode, ref + 'DataStorage', {
            'getDataStorage': (0, 21, 42), 'getContainerData': (129, 138, 142, 145),
        })
        chest = released_methods(jar, decode, ref + 'ChestData', {
            'ID': None, 'm_7176_': (249, 294, 311, 324, 327, 363, 367),
        })
    ids, = [method for method in chest['methods'] if method['method'] == 'ID']
    code = {row['pc']: row for row in ids['selected_instructions']}
    checked(code[6]['opcode'] == 'iconst_0' and code[7]['resolved']['name'] == 'charAt'
            and code[11]['opcode'] == 'iconst_0' and code[12]['opcode'] == 'iconst_2'
            and code[13]['resolved']['name'] == 'substring'
            and code[17]['resolved']['bootstrap_args'] == ['lootr/\u0001/\u0001/\u0001'], chest)
    return {'jar': hashed, 'storage': data, 'chest': chest}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--verify', action='store_true')
    args = parser.parse_args()
    stats = load(STATS)
    past = load(PREVIOUS)
    positions = {tuple(chunk) for chunk in past['recorded_observation_chunk_scope']}
    original_ids = {origin['entity_uuid'] for origin in stats['real_original_unit_drops']}
    checked(len(positions) == 11 and len(original_ids) == 9, (positions, original_ids))
    manifest = load(MANIFEST)['files']
    spec = importlib.util.spec_from_file_location('lantern_oil_holder_nbt', NBT_READER)
    nbt = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(nbt)
    known_profile = stats['recorded_damage_player_uuid']
    snapshots = {}
    for name, world, expected in (('historic', WORK / 'live-run1/world', manifest),
                                   ('fixed_copy', WORK / 'static-handoff-20261024/world', manifest),
                                   ('later_private', PRIVATE, None)):
        checked(world.resolve() == world, world)
        ents = scan_entities(world, nbt.Nbt, original_ids, positions, expected)
        containers = scan_containers(world, nbt.Nbt, positions)
        players = scan_player_storage(world, nbt, known_profile)
        checked(not ents['original_item_uuid_matches'] and not ents['actors_with_oil_stack_fields']
                and not containers['containers_with_oil_stack_fields']
                and not any(row['oil_stack_fields'] for row in players.values()), name)
        snapshots[name] = {'entity_nbt': ents, 'playerdata': players, 'lookup_area_terrain': containers}
    chests = [r['lootr_inventory_storage'] for r in snapshots['later_private']['lookup_area_terrain']['containers']
              if 'lootr_inventory_storage' in r]
    checked(len(chests) == 2 and all(row['opened_players_native_field'] == [] and not row['present'] for row in chests)
            and not snapshots['later_private']['lookup_area_terrain']['recorded_lootr_storage_exists'], chests)
    output = {
        'stage': 'FROZEN_ENTITY_PLAYER_AND_LOOTR_STORAGE_HOLDER_CROSSCHECK',
        'date_asia_shanghai': '2026-12-03',
        'damaging_player_and_stats': binding(STATS), 'first_last_lookup_chunk_source': binding(PREVIOUS),
        'retained_world_manifest': binding(MANIFEST), 'first_last_lookup_chunks': sorted(positions),
        'original_item_uuids': sorted(original_ids), 'retained_world_snapshots': snapshots,
        'pinned_lootr_detached_storage': inspect_lootr(),
        'observed_match': {'original_item_entity': None, 'stored_holder': None, 'actual_pickup_receiver': None},
        'findings': [
            'The type/UUID search includes all retained entity-region records in the two distinct worlds '
            'and the verified older copy. It includes equipment, carried stacks, mounts and Cod4Stolen '
            'inside actor compounds. The covered storage snapshots have no matching original ground '
            'item UUID and no held or loose oil stack in those entity or playerdata records.',
            'Within the 11 first/last lookup chunks, the two late Lootr chest conversions have distinct '
            'container UUIDs and empty opener lists. Their player-indexed storage uses the exact '
            'installed Lootr Overworld data subtree, absent in the final archived world. No oil is in the '
            'retained block compounds of those chunks, including the older vanilla containers.',
            'None of these storage snapshots is a trace of the actual pickup call. This does not exclude '
            'earlier entity custody, movement to a different chunk, an unsaved transfer, or loss. No saved '
            'holder, encounter response or exact pickup outcome can be attributed to an original UUID.',
        ],
        'native_births': '24/30', 'same_uuid_material_pickup': '9/10',
        'native_or_formal_credit_added': 0, 'game_or_java_started': False,
    }
    rendered = json.dumps(output, indent=2, ensure_ascii=False) + '\n'
    if args.verify:
        checked(OUTPUT.read_text() == rendered, OUTPUT)
    else:
        with OUTPUT.open('x') as stream:
            stream.write(rendered)
    print('verified retained entity, player and nearby detached-container storage scopes')


if __name__ == '__main__':
    main()
