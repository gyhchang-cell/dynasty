"""Read pending entity payloads stored in terrain chunks outside the entity region index."""

import argparse
from collections import Counter
import gzip
from hashlib import sha256
import importlib.util
import json
from zipfile import ZipFile
import zlib

from general_ecology_coin_same_entity_endpoints_20261203 import OUTPUT as COIN
from general_ecology_gap_audit_20261129 import AUDIT, MAPPED, binding, checked
from general_ecology_saved_origin_join_20261202 import NBT_READER, PRIVATE, WORK, SECTOR, SIX, base_actors, uid
from general_fixed_ecology_references_20261129 import ARCHIVE_DIGESTS, MC, source_ranges
from general_oil_player_stat_continuity_20261203 import OUTPUT as OIL_RECEIPT, load


OUTPUT = AUDIT / 'general-ecology-terrain-protochunk-resident-origin-screen-20261203.json'
ENTITY_LIST_TAG = b'\x09\x00\x08entities'


def terrain_packets(path):
    raw = path.read_bytes()
    if not raw:
        return
    _, region_x, region_z, _ = path.name.split('.')
    rx, rz = int(region_x), int(region_z)
    checked(len(raw) >= 2 * SECTOR and len(raw) % SECTOR == 0, path)
    used = {0, 1}
    for slot in range(1024):
        entry = raw[slot * 4:slot * 4 + 4]
        sector = int.from_bytes(entry[:3], 'big')
        if not sector:
            checked(not entry[3], (path, slot))
            continue
        occupied = set(range(sector, sector + entry[3]))
        checked(occupied and not used.intersection(occupied) and max(occupied) < len(raw) // SECTOR, (path, slot))
        used.update(occupied)
        seek = sector * SECTOR
        length = int.from_bytes(raw[seek:seek + 4], 'big')
        end = seek + 4 + length
        compression = raw[seek + 4]
        checked(compression in (1, 2, 3) and 1 < length <= entry[3] * SECTOR - 4, (path, slot, length))
        inflated = {1: gzip.decompress, 2: zlib.decompress, 3: bytes}[compression](raw[seek + 5:end])
        reference = {'region_slot': slot, 'sector': sector, 'offset': seek + 4, 'encoded_size': length,
                     'expected_chunk': [rx * 32 + slot % 32, rz * 32 + slot // 32]}
        yield reference, inflated


def screen(world, nbt, target_uuids):
    count = Counter()
    origin = Counter()
    witness = {}
    tracked = []
    bound_regions = {}
    inventory = []
    for path in sorted(world.glob('**/region/r.*.*.mca')):
        inventory.append(binding(path))
        for packet, decoded in terrain_packets(path):
            count['active_terrain_packets'] += 1
            if ENTITY_LIST_TAG not in decoded:
                continue
            parser = nbt(decoded)
            checked(parser.unpack('B') == 10, (path, packet))
            parser.text()
            root = parser.tag(10)
            checked(parser.i == len(decoded), (path, packet))
            if 'entities' not in root:
                continue
            checked([root['xPos'], root['zPos']] == packet['expected_chunk'] and root['Status'] != 'minecraft:full'
                    and root['DataVersion'] == 3465, (path, packet))
            count['proto_entity_lists'] += 1
            count['nonempty_proto_lists'] += bool(root['entities'])
            for index, actor in base_actors(root['entities']):
                count['pending_actors'] += 1
                species, reason = actor['id'], actor.get('forge:spawn_type')
                origin[(species, reason)] += 1
                key = uid(actor['UUID']) if 'UUID' in actor else None
                target = species in SIX or key in target_uuids or actor.get('Item', {}).get('id') == 'dynasty:lantern_oil'
                if target or reason == 'CHUNK_GENERATION':
                    if path not in bound_regions:
                        bound_regions[path] = binding(path)
                    row = {'region': bound_regions[path], 'packet': packet, 'nbt_sha256': sha256(decoded).hexdigest(),
                           'status': root['Status'], 'index': index, 'species': species, 'uuid': key,
                           'forge_origin': reason, 'pos': actor.get('Pos')}
                    if target:
                        tracked.append(row)
                    else:
                        checked(key and key not in witness, row)
                        witness[key] = row
    fingerprint = json.dumps(inventory, ensure_ascii=False, sort_keys=True, separators=(',', ':')).encode()
    return {'record_counts': count, 'tracked_entity_material_or_six_species_hits': tracked,
            'region_inventory_count': len(inventory), 'bound_ordered_region_inventory_sha256': sha256(fingerprint).hexdigest(),
            'pending_actor_counts_by_species_and_origin': [
                {'species': id_, 'forge_spawn_origin': reason, 'count': n}
                for (id_, reason), n in sorted(origin.items(), key=lambda row: (row[0][0], row[0][1] or ''))],
            'actual_chunk_generation_controls_by_uuid': witness}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--verify', action='store_true')
    args = parser.parse_args()
    coins = load(COIN)['single_region_relevant_item_entities']['four_coin_entities']
    oil = load(OIL_RECEIPT)['real_original_unit_drops']
    ids = {r['uuid'] for r in coins} | {r['entity_uuid'] for r in oil}
    checked(len(ids) == 13, ids)
    spec = importlib.util.spec_from_file_location('proto_entities_reader', NBT_READER)
    nbt = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(nbt)
    history = screen(WORK / 'live-run1/world', nbt.Nbt, ids)
    private = screen(PRIVATE, nbt.Nbt, ids)
    expected = {
        'history': {'active_terrain_packets': 12884, 'proto_entity_lists': 10484, 'nonempty_proto_lists': 27,
                    'pending_actors': 39},
        'later': {'active_terrain_packets': 13561, 'proto_entity_lists': 10881, 'nonempty_proto_lists': 30,
                  'pending_actors': 41},
    }
    checked(history['record_counts'] == expected['history'] and private['record_counts'] == expected['later']
            and not history['tracked_entity_material_or_six_species_hits']
            and not private['tracked_entity_material_or_six_species_hits'], expected)
    old_controls, new_controls = [scope['actual_chunk_generation_controls_by_uuid'] for scope in (history, private)]
    checked(len(old_controls) == 4 and old_controls.keys() == new_controls.keys()
            and all(r['species'] == 'minecraft:sheep' for r in old_controls.values()), old_controls)
    pinned = binding(MAPPED)
    checked(pinned['sha256'] == ARCHIVE_DIGESTS[MAPPED], MAPPED)
    with ZipFile(MAPPED) as archive:
        native = source_ranges(archive, {
            MC + 'world/level/chunk/storage/ChunkSerializer.java': [(215, 224), (330, 335)],
            MC + 'world/level/chunk/ProtoChunk.java': [(162, 172), (187, 189)],
            MC + 'server/level/ChunkMap.java': [(688, 709)],
            MC + 'world/level/NaturalSpawner.java': [(340, 379)],
        })
    receipt = {
        'stage': 'READ_ONLY_ACTIVE_TERRAIN_PROTOCHUNK_SCOPE_SCREEN', 'date_asia_shanghai': '2026-12-03',
        'scope_inputs': [binding(OIL_RECEIPT), binding(COIN)], 'native_source': {'archive': pinned, 'ranges': native},
        'old_owned_qa_world': history, 'later_owned_qa_world': private,
        'findings': [
            'Terrain and active level entity regions have distinct pending storage. This read examined '
            'existing terrain packets under the two owned QA worlds, including both standard and mod '
            'dimensions, using the root protochunk entities list when present.',
            'Four sheep with CHUNK_GENERATION tokens retain the same UUIDs in both snapshots. The older '
            'and newer copies also include unrelated structure or untyped pending actors. A protochunk '
            'record alone only shows pending serialization, since actual life and admission require a '
            'later full chunk handoff.',
            'No target species, original oil UUID, tracked coin UUID or loose oil stack appears in this '
            'separate terrain storage path. This search does not supply a live native birth, collector UUID '
            'or custody outcome. The sheep are support for the already accepted initial chunk generation policy.',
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
    print('verified 26,445 indexed terrain packets and four same-UUID pending sheep controls')


if __name__ == '__main__':
    main()
