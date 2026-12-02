"""Read locked QA archives for the oil UUID and separately stored custody endpoints."""

from collections import Counter
import gzip
from hashlib import sha256
import importlib.util
import json
from math import floor
import re
from struct import unpack_from
from zipfile import ZipFile
import zlib

from general_ecology_gap_audit_20261129 import AUDIT, ROOT, MAPPED, binding, checked, ranges
from general_ecology_saved_origin_join_20261202 import WORK, PRIVATE, NBT_READER, region_records, base_actors, uid
from general_fixed_ecology_references_20261129 import ARCHIVE_DIGESTS, MC, source_ranges
from general_oil_historical_field_join_20261129 import record


BASE = AUDIT.parent / 'ecology-acceptance/live-run1'
NATIVE = AUDIT.parent / 'ecology-native-acceptance/inputs-01'
ORIGINAL = WORK / 'live-run1/world'
OIL = 'dynasty:lantern_oil'


def old_log_scope():
    earlier = AUDIT / 'general-lantern-oil-original-uuid-container-custody-20261123.json'
    binding_source = AUDIT / 'general-oil-historical-player-slot-join-20261129.json'
    earlier_rows = json.loads(earlier.read_bytes())['historic_targeted_crosscheck']
    prior = json.loads(binding_source.read_bytes())
    origins = earlier_rows['existing_distinct_natural_lanterns_and_original_unit_drops']
    anchors = {}
    for row in origins:
        for stage in ('first', 'last'):
            key = f'{stage}_existing_entity_readback_line'
            anchors[row[key]] = (stage, row['original_drop_uuid'], row[f'{stage}_existing_entity_readback_tick'])
    expected_uuid = {row['original_drop_uuid'] for row in origins}
    checked(expected_uuid == {r['original_loot']['entity_uuid'] for r in prior['events']['origin_rows']}, earlier)
    tokens = {item_uuid.encode(): item_uuid for item_uuid in expected_uuid}
    path = BASE / 'events.jsonl'
    checked(binding(path) == prior['events']['source'], path)
    fields = {}
    occurrences = {k: Counter() for k in sorted(expected_uuid)}
    references = []
    coords = set()
    offset = 0
    with path.open('rb') as stream:
        for n, raw in enumerate(stream, 1):
            hits = [item_uuid for token, item_uuid in tokens.items() if token in raw]
            if hits:
                row = json.loads(raw)
                kind = row['kind']
                fields.setdefault(kind, set()).update(row)
                for item_uuid in hits:
                    occurrences[item_uuid][kind] += 1
                if n in anchors:
                    stage, item_uuid, tick = anchors[n]
                    checked(row['game_tick'] == tick and row['reason'] ==
                            'recover_existing_unpicked_natural_ItemEntity_' + item_uuid, n)
                    x, y, z = [float(v) for v in row['pos'].strip('()').split(', ')]
                    footprint = sorted({((floor(x) + dx) // 16, (floor(z) + dz) // 16)
                                        for dx in (-1, 0, 1) for dz in (-1, 0, 1)})
                    coords.update(footprint)
                    references.append({'uuid': item_uuid, 'end': stage, 'world_tick': tick, 'pos': [x,y,z],
                                       'overworld_chunks_for_one_block_neighborhood': footprint,
                                       'raw': record(n, offset, raw)})
            offset += len(raw)
    checked(len(references) == 2 * len(expected_uuid), 'Lost position anchor')
    return {
        'raw_source': binding(path), 'old_custody_receipt': binding(earlier), 'prior_player_scope': binding(binding_source),
        'event_fields_for_direct_original_uuid_mentions': {k: sorted(v) for k,v in sorted(fields.items())},
        'mentions_by_original_uuid': occurrences,
        'first_and_last_known_live_positions': references,
        'historical_actor_uuid': prior['qa_player'],
    }, sorted(coords)


def read_chunk(world, rel, coord, parser):
    path = world / rel
    if not path.is_file():
        return None
    checked(path.resolve() == path, path)
    cx, cz = coord
    index = (cx % 32) + (cz % 32) * 32
    with path.open('rb') as stream:
        stream.seek(4 * index)
        entry = stream.read(4)
        page = int.from_bytes(entry[:3], 'big')
        if not page:
            return None
        stream.seek(page * 4096)
        size = int.from_bytes(stream.read(4), 'big')
        checked(1 <= size <= entry[3] * 4096 - 4, (path, coord))
        packet = stream.read(size)
        checked(len(packet) == size and packet[0] in {1,2,3}, (path, coord))
    body = {1: gzip.decompress, 2: zlib.decompress, 3: bytes}[packet[0]](packet[1:])
    nbt = parser(body)
    checked(nbt.unpack('B') == 10, (path, coord))
    nbt.text()
    root = nbt.tag(10)
    checked(nbt.i == len(body) and (root['xPos'], root['zPos']) == coord, (path, coord))
    loc = {'region': str(path.relative_to(ROOT)), 'region_slot': index, 'chunk': coord,
           'byte_offset': page * 4096 + 4, 'bytes': len(packet),
           'compression_byte_and_data_sha256': sha256(packet).hexdigest(), 'body_sha256': sha256(body).hexdigest()}
    return root, loc


def hopper_scope(world, coords, parser):
    checked(world.resolve() == world, world)
    files = set()
    terrain, carts, missing = [], [], []
    for cx, cz in coords:
        rel = f'region/r.{cx // 32}.{cz // 32}.mca'
        opened = read_chunk(world, rel, (cx, cz), parser)
        if opened is None:
            missing.append([cx,cz])
            continue
        root, loc = opened
        files.add(world / rel)
        blocks = [{'id': b['id'], 'block_pos': [b['x'],b['y'],b['z']],
                   'stored_item_slots': [{'slot': v.get('Slot'), 'id': v.get('id'), 'count': v.get('Count')}
                                         for v in b.get('Items',())],
                   'loot_table': b.get('LootTable')} for b in root['block_entities']]
        terrain.append({**loc, 'block_entities': blocks})
    world_regions = []
    for rx, rz in sorted({(x // 32,z // 32) for x,z in coords}):
        path = world / f'entities/r.{rx}.{rz}.mca'
        if not path.is_file():
            continue
        checked(path.resolve() == path, path)
        bound, chunks = region_records(path, world, parser)
        world_regions.append(bound)
        for pos, group in chunks:
            if tuple(pos['chunk']) not in coords:
                continue
            for idx, obj in base_actors(group):
                if obj['id'] == 'minecraft:hopper_minecart':
                    carts.append({'location': pos, 'nbt_indices': idx, 'entity_uuid': uid(obj['UUID']),
                                  'stored_item_slots': obj.get('Items',())})
    return {'terrain_regions': [binding(path) for path in sorted(files)], 'terrain_chunks': terrain, 'missing_chunks': missing,
            'hopper_block_positions': [b['block_pos'] for r in terrain for b in r['block_entities'] if b['id']=='minecraft:hopper'],
            'hopper_minecarts': carts, 'entity_regions': world_regions}


def matching_nbt_fields(node, path=()):
    if isinstance(node, dict):
        for key, item in node.items():
            address = path + (key,)
            if ('contentsuuid' in key.lower() or 'curios:' in key or 'sophisticated' in key
                    or (key=='id' and isinstance(item,str) and (item==OIL or item.startswith('sophisticatedbackpacks:')))):
                yield {'path': address, 'scalar': item if isinstance(item,str) else None}
            yield from matching_nbt_fields(item,address)
    elif isinstance(node,list):
        for i,item in enumerate(node):
            yield from matching_nbt_fields(item,path+(i,))


def backpack_snapshot(world, api, actor):
    records = []
    for path in sorted((world/'playerdata').glob('*.dat*')):
        checked(path.resolve() == path, path)
        root = api.read(path)
        player = uid(root['UUID'])
        checked(path.name.split('.',1)[0] == player, path)
        records.append({'file': binding(path), 'embedded_player_uuid': player, 'is_historical_qa_player': actor==player,
                        'inventory_entries': len(root['Inventory']), 'ender_entries': len(root.get('EnderItems',())),
                        'targeted_keys_or_stacks': list(matching_nbt_fields(root))})
    data = world/'data'
    candidate = data/'sophisticatedbackpacks.dat'
    return {'saved_backpack_file': binding(candidate) if candidate.is_file() else None,
            'expected_saved_backpack_relative_name': str(candidate.relative_to(ROOT)),
            'all_overworld_saved_data_filenames': sorted(p.name for p in data.iterdir() if p.is_file()),
            'playerdata': records}


def constant_pool_utf8(raw):
    checked(raw[:4] == bytes.fromhex('cafebabe'), 'Invalid class header')
    cp_count, = unpack_from('>H', raw, 8)
    i, pos, out = 1, 10, set()
    while i < cp_count:
        tag = raw[pos]
        pos += 1
        if tag == 1:
            n, = unpack_from('>H',raw,pos)
            pos += 2
            item = raw[pos:pos+n]
            if item.isascii():
                out.add(item.decode('ascii'))
            pos += n
        else:
            pos += {3:4,4:4,5:8,6:8,7:2,8:2,9:4,10:4,11:4,12:4,15:3,16:2,17:4,18:4,19:2,20:2}[tag]
            i += tag in (5,6)
        i += 1
    return out


def backpack_keys_and_versions():
    readiness = NATIVE/'reviewed-launch-ready-runtime-04.json'
    expected = json.loads(readiness.read_bytes())['final_private_files_sha256']
    host = PRIVATE.parents[1]
    required = {
        'mods/sophisticatedbackpacks-1.20.1-3.26.3.2157.jar': {
            'backpack/BackpackStorage.class': {'sophisticatedbackpacks','backpackContents','accessLogRecords','uuid','contents'},
            'backpack/AccessLogRecord.class': {'backpackUuid','playerName'},
            'backpack/wrapper/BackpackWrapper.class': {'contentsUuid','inventory'},
        },
        'mods/sophisticatedcore-1.20.1-1.5.1.2335.jar': {
            'inventory/InventoryHandler.class': {'Slot','Items','inventory'},
        },
    }
    indexed = []
    for rel, members in required.items():
        path = host/rel
        archive = binding(path)
        checked(archive['sha256'] == expected[rel], rel)
        read = {}
        with ZipFile(path) as z:
            for suffix, keys in members.items():
                name, = [p for p in z.namelist() if p.endswith('/'+suffix)]
                raw = z.read(name)
                checked(keys <= constant_pool_utf8(raw), name)
                read[name] = {'class_sha256': sha256(raw).hexdigest(), 'observed_constant_pool_names': sorted(keys)}
        indexed.append({'archive': archive, 'members': read})
    old_log = WORK/'live-run1/logs/debug.log'
    lines = old_log.read_bytes().splitlines()
    found = [(i, line.split(b'Creating FMLModContainer instance for ',1)[1].decode())
             for i,line in enumerate(lines,1) if b'Creating FMLModContainer instance for ' in line]
    checked(found, old_log)
    return {'reviewed_private_pack_basis': binding(readiness), 'matching_private_jar_entries': indexed,
            'earlier_reported_fml_mod_containers': [{'class': cls,'range':ranges(old_log.read_bytes(),[(i,i)])[0]}
                                                    for i,cls in found],
            'earlier_server_debug': binding(old_log)}


def later_runtime_event_fields():
    obs = ROOT/'tools/cod4/ecology-native-acceptance/src/com/dynasty/ecologyqa/observer/EcologyOpportunityObserver.java'
    relevant = {'lantern_oil_drop','pickup_attempt_observed_at_lowest','native_pickup_receipt','item_expire_observed_at_lowest',
                'tracked_loot_left_level','tracked_loot_state'}
    results = {}
    for name in ('runtime-03','runtime-04'):
        p = NATIVE/name/'passive/observer.jsonl'
        kinds = Counter(json.loads(row)['kind'] for row in p.read_bytes().splitlines())
        results[name] = {'file': binding(p), 'actual_records': {key: kinds[key] for key in sorted(relevant)}}
    return {'source': binding(obs), 'explicit_event_and_inventory_fields': ranges(obs.read_bytes(),[(83,118),(214,252)]),
            'archived_runtime_logs': results}


def main():
    spec = importlib.util.spec_from_file_location('custody_nbt',NBT_READER)
    parser = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(parser)
    old,coords = old_log_scope()
    mapped = binding(MAPPED)
    checked(mapped['sha256'] == ARCHIVE_DIGESTS[MAPPED], MAPPED)
    with ZipFile(MAPPED) as z:
        native = source_ranges(z,{
            MC+'world/entity/item/ItemEntity.java': [(202,269),(298,314)],
            MC+'world/level/block/entity/HopperBlockEntity.java': [(49,63),(175,227),(331,339),(404,412)],
            MC+'world/entity/vehicle/MinecartHopper.java': [(68,93)],
            MC+'world/entity/vehicle/ContainerEntity.java': [(55,75)],
            MC+'world/ContainerHelper.java': [(19,51)],
            MC+'world/item/ItemStack.java': [(282,294)],
            MC+'world/level/storage/DimensionDataStorage.java': [(31,36)],
        })
    product = {
        'stage': 'ARCHIVED_OIL_UUID_DESTINATION_FIELD_READBACK', 'date_asia_shanghai': '2026-12-02',
        'recorded_original_uuid_scope': old,
        'recorded_observation_chunk_scope': coords,
        'hopper_archive_scopes': {label:hopper_scope(world,coords,parser.Nbt)
                                  for label,world in [('live_run1',ORIGINAL),('later_private',PRIVATE)]},
        'backpack_persistence_scopes': {label:backpack_snapshot(world,parser,old['historical_actor_uuid'])
                                        for label,world in [('live_run1',ORIGINAL),('later_private',PRIVATE)]},
        'backpack_lock_bindings': backpack_keys_and_versions(),
        'later_observer_scope': later_runtime_event_fields(),
        'native_provider': mapped, 'native_source_spans': native,
        'destination_resolutions': {
            'normal_merge': {'one_to_one': None,'missing': ['donor UUID','receiver UUID','ordered typed stack counts','actual decrement and retained destination'],
                             'reading':'Old lookup identifies one live item and position. A tracked-state or leave record carries only one item UUID. A normal merge can remove the donor and preserve a separately indexed receiver.'},
            'hopper': {'one_to_one': None,'missing': ['dimension and hopper BlockPos or minecart UUID at the actual action','actual source UUID','slot before and after'],
                       'reading':'The two final storage scopes cover only the selected observation chunks. The native serialization carries slot and stack in its inventory list; it carries no required source ItemEntity UUID. A container could have changed, moved or taken the item elsewhere during the unobserved interval.'},
            'persistent_backpack': {'one_to_one': None,'missing': ['actual held or equipped wrapper and identity','player UUID and storage contents UUID','admitted loose ItemEntity UUID','ordered real write with an attributed slot delta'],
                                    'reading':'Storage UUID identifies backpack contents; the access-log actor and stored slot describe different facts. A contact-time vanilla main-inventory snapshot, stack disappearance or upgrade outcome needs separate attribution to a confirmed backing-handler slot.'},
        },
        'preserved_counts': {'formal':'94/1000','natural_births':'24/30','same_uuid_pickup':'9/10'},
        'formal_credit_added':0,'native_credit_added':0,'game_or_java_starts':0,
    }
    print(json.dumps(product,ensure_ascii=False,indent=2))


if __name__=='__main__':
    main()
