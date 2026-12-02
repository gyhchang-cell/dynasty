"""Read the persistence fields of the already indexed native join controls."""

import argparse
from collections import Counter
import gzip
from hashlib import sha256
import importlib.util
import json
from zipfile import ZipFile
import zlib

from general_ecology_gap_audit_20261129 import AUDIT, MAPPED, ROOT, binding, checked
from general_ecology_observed_phase_boundaries_20261202 import DATE, SAVED, load, source
from general_ecology_saved_origin_join_20261202 import NBT_READER, NATIVE_LOGS, base_actors, uid
from general_fixed_ecology_references_20261129 import ARCHIVE_DIGESTS, FORGE, MC, source_ranges


OUTPUT = AUDIT / 'general-ecology-saved-actor-despawn-and-storage-20261202.json'
DRIVER = ROOT / 'tools/cod4/ecology-native-acceptance/src/com/dynasty/ecologyqa/NativeSceneDriver.java'


def saved_fields(nbt, saved):
    path = ROOT / saved['region']
    checked(path.resolve() == path, path)
    with path.open('rb') as stream:
        stream.seek(saved['byte_offset'])
        packet = stream.read(saved['bytes'])
    checked(sha256(packet).hexdigest() == saved['compression_byte_and_data_sha256'], saved['uuid'])
    raw = {1: gzip.decompress, 2: zlib.decompress, 3: bytes}[saved['compression']](packet[1:])
    checked(packet[0] == saved['compression'] and sha256(raw).hexdigest() == saved['inflated_nbt_sha256'],
            saved['uuid'])
    reader = nbt.Nbt(raw)
    checked(reader.unpack('B') == 10, saved['uuid'])
    reader.text()
    chunk = reader.tag(10)
    checked(reader.i == len(raw) and chunk['Position'] == saved['chunk'], saved['uuid'])
    tree_index = tuple(saved['root_index_and_passenger_indices'])
    actor = next(entity for index, entity in base_actors(chunk['Entities']) if index == tree_index)
    checked(uid(actor['UUID']) == saved['uuid'] and actor['id'] == saved['id']
            and actor['forge:spawn_type'] == saved['stored_reason'] == 'NATURAL', saved['uuid'])
    return {**saved, 'persistence_required_byte': actor['PersistenceRequired'],
            'root_entity_entry': len(tree_index) == 1, 'stored_health': actor.get('Health'),
            'stored_death_time': actor.get('DeathTime'), 'stored_position': actor['Pos']}


def anchored_event(log, anchor, expected_uuid):
    with log.open('rb') as stream:
        stream.seek(anchor['byte_offset'])
        raw = stream.read(anchor['bytes'])
    checked(sha256(raw).hexdigest() == anchor['sha256'], (log, anchor))
    row = json.loads(raw)
    checked(row['uuid'] == expected_uuid, anchor)
    return row


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--verify', action='store_true')
    args = parser.parse_args()
    spec = importlib.util.spec_from_file_location('ecology_saved_actor_nbt', NBT_READER)
    nbt = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(nbt)
    saved_chain = load(SAVED)['detached_later_host_lineage']['native_cases']['runtime-04']
    controls = saved_chain['same_uuid_saved_with_native_chain']
    checked(len(controls) == 16, SAVED)
    driver = NATIVE_LOGS / 'runtime-04/native-driver.jsonl'
    checked(binding(driver) in saved_chain['source'], driver)
    records = []
    for row in controls:
        saved = saved_fields(nbt, row['saved_actor'])
        joined = anchored_event(driver, row['driver_fresh_join'], saved['uuid'])
        later = anchored_event(driver, row['later_same_object_presence'], saved['uuid'])
        checked(joined['kind'] == 'driver_fresh_native_join_candidate' and joined['loaded_from_disk'] is False
                and later['kind'] == 'post_join_native_world_presence'
                and later['actual_entity_present_after_later_world_tick'] is True
                and later['presence_game_time'] > joined['game_time']
                and joined['species'] == later['species'] == saved['id'], saved['uuid'])
        records.append({
            'entity': saved,
            'join': row['driver_fresh_join'],
            'join_nearest_player_distance_squared': joined['nearest_player_distance_squared'],
            'join_world_tick': joined['game_time'],
            'same_live_object_later': row['later_same_object_presence'],
            'same_live_object_world_tick': later['presence_game_time'],
        })
    checked(all(row['entity']['persistence_required_byte'] == 0 and row['entity']['root_entity_entry']
                for row in records), 'Stored controls changed')
    native_binding = binding(MAPPED)
    checked(native_binding['sha256'] == ARCHIVE_DIGESTS[MAPPED], MAPPED)
    with ZipFile(MAPPED) as archive:
        members = source_ranges(archive, {
            MC + 'world/entity/Mob.java': [(364, 369), (435, 448), (490, 499), (695, 740), (1077, 1079), (1105, 1107)],
            MC + 'world/entity/MobCategory.java': [(7, 14), (65, 74)],
            MC + 'world/entity/Entity.java': [(1579, 1602), (3378, 3386), (3543, 3566)],
            MC + 'world/level/NaturalSpawner.java': [(69, 81), (244, 249)],
            MC + 'server/level/ServerLevel.java': [(323, 331)],
            MC + 'world/level/entity/PersistentEntitySectionManager.java': [(199, 219), (233, 247)],
            MC + 'world/level/chunk/storage/EntityStorage.java': [(81, 104)],
            FORGE + 'event/ForgeEventFactory.java': [(305, 310)],
        })
    receipt = {
        'stage': 'POST_JOIN_ENTITY_STORAGE_CONTROLS_AND_FIXED_DESPAWN_POLICY',
        'date_asia_shanghai': DATE,
        'frozen_native_join_index': binding(SAVED), 'native_driver_log': binding(driver),
        'driver_source': source(DRIVER, [(131, 138), (231, 242)]),
        'nbt_reader': binding(NBT_READER),
        'fixed_native_source': {'archive': native_binding, 'members': members},
        'existing_saved_control_counts': dict(sorted(Counter(row['entity']['id'] for row in records).items())),
        'existing_saved_same_object_control_count': len(records),
        'existing_saved_controls_persistence_required_true': 0,
        'anchors': records,
        'policy': [
            'In an ordinary level tick, qualifying mobs can be discarded by the peaceful branch before the '
            'persistence exemption. Otherwise PersistenceRequired or passenger persistence prevents ordinary '
            'distance despawn and resets inactivity. Forge can then DENY or ALLOW a despawn for susceptible '
            'mobs, before player-dependent far distance and probabilistic inactivity branches.',
            'The entity-section save path uses shouldBeSaved and serializes roots independently of the '
            'Mob PersistenceRequired field. Slot filtering considers removal reasons and passenger relationships. '
            'Region unload schedules storage and then uses UNLOADED_TO_CHUNK, a save-compatible removal reason.',
            'Sixteen already indexed native controls had a same-object live readback and later same-UUID stored '
            'NBT with PersistenceRequired byte 0. This includes the approved corpse beetle control. '
            'Frozen save admission does not reconstruct every intervening tick.',
        ],
        'dedup_scope': 'Treat distance/Forge/flag despawn and later storage as one post-admission comparison. '
                       'EA-0039 uses the same persistence properties to exclude counts at spawn-state rebuild, '
                       'which is an earlier input, not proof of despawn or serialization. The existing origin '
                       'crosswalk supplies the UUIDs only. New membership and runtime results remain unchanged.',
        'disposition': 'Pending independent semantic comparison. No new admission, removal or survivor attribution '
                       'for any of the six. Missing saved NBT alone cannot distinguish despawn, killed, unavailable '
                       'storage or an unobserved move. Use the exact removal reason or further checkpoints.',
        'formal_credit_added': 0, 'native_credit_added': 0, 'game_or_java_starts': 0,
    }
    body = json.dumps(receipt, indent=2, ensure_ascii=False) + '\n'
    if args.verify:
        checked(OUTPUT.read_text() == body, OUTPUT)
        print('Verified', OUTPUT.relative_to(ROOT))
    else:
        with OUTPUT.open('x', encoding='utf-8') as stream:
            stream.write(body)
        print('Wrote', OUTPUT.relative_to(ROOT))


if __name__ == '__main__':
    main()
