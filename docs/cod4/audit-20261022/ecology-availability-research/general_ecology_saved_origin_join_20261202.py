"""Read saved QA entity records and join them to earlier raw native observations."""

from collections import Counter, defaultdict
import gzip
from hashlib import sha256
import importlib.util
import json
import re
from uuid import UUID
from zipfile import ZipFile
import zlib

from general_ecology_gap_audit_20261129 import AUDIT, ROOT, MAPPED, binding, checked, ranges
from general_fixed_ecology_references_20261129 import ARCHIVE_DIGESTS, MC, source_ranges
from general_oil_historical_field_join_20261129 import record


WORK = ROOT / 'tools/cod4/ecology-acceptance/.work'
PRIVATE = ROOT / 'build/cod4-ecology-native-20261028/inputs-01/host/saves/ecology-checkpoint'
ACCEPTANCE = AUDIT.parent / 'ecology-acceptance'
NATIVE_LOGS = AUDIT.parent / 'ecology-native-acceptance/inputs-01'
NBT_READER = ROOT / 'tools/cod4/armor-network-acceptance/read-playerdata.py'
SECTOR = 4096
SIX = {f'dynasty:{name}' for name in ('famished_refugee', 'herb_picker', 'jingwei_bird',
                                      'night_watchman', 'snail_maiden', 'swindler')}
OIL = 'dynasty:lantern_oil'
MAPPING = WORK / ('gradle-home/caches/forge_gradle/minecraft_user_repo/de/oceanlabs/mcp/mcp_config/'
                  '1.20.1-20230612.114412/srg_to_official_1.20.1.tsrg')


def uid(words):
    checked(isinstance(words, list) and len(words) == 4, 'Invalid entity UUID words')
    return str(UUID(bytes=b''.join((word & 0xffffffff).to_bytes(4, 'big') for word in words)))


def get_dimension(relative):
    parent = relative.parts[:-2]
    if not parent:
        return 'minecraft:overworld'
    if parent == ('DIM-1',):
        return 'minecraft:the_nether'
    if parent == ('DIM1',):
        return 'minecraft:the_end'
    checked(parent[0] == 'dimensions' and len(parent) >= 3, relative)
    return parent[1] + ':' + '/'.join(parent[2:])


def base_actors(entities, parent=()):
    for i, actor in enumerate(entities):
        location = parent + (i,)
        yield location, actor
        yield from base_actors(actor.get('Passengers', ()), location)


def region_records(path, world, parser):
    blob = path.read_bytes()
    relative = path.relative_to(world)
    dimension = get_dimension(relative)
    archive = {'file': str(path.relative_to(ROOT)), 'sha256': sha256(blob).hexdigest(),
               'bytes': len(blob), 'dimension': dimension}
    if not blob:
        return ({**archive, 'chunks': 0, 'empty_region_file': True}, [])
    checked(len(blob) >= 2 * SECTOR and len(blob) % SECTOR == 0, relative)
    rname, rx, rz, ext = path.name.split('.')
    checked(rname == 'r' and ext == 'mca', relative)
    rx, rz = int(rx), int(rz)
    results = []
    sectors = {0, 1}
    for region_slot in range(1024):
        address_word = blob[4 * region_slot:4 * (region_slot + 1)]
        page = int.from_bytes(address_word[:3], 'big')
        if page == 0:
            checked(address_word[3] == 0, (relative, region_slot))
            continue
        count = address_word[3]
        used = set(range(page, page + count))
        checked(count and not sectors & used, (relative, region_slot, page))
        sectors.update(used)
        start = page * SECTOR
        size = int.from_bytes(blob[start:start + 4], 'big')
        end = start + 4 + size
        checked(0 < size and end <= min(len(blob), (page + count) * SECTOR), (relative, region_slot))
        packet = blob[start + 4:end]
        fmt, compressed = packet[0], packet[1:]
        # Modern external .mcc streams and types outside these retained Forge archives need a separate reader.
        checked(fmt in {1, 2, 3}, (relative, region_slot, fmt))
        raw = {1: gzip.decompress, 2: zlib.decompress, 3: bytes}[fmt](compressed)
        reader = parser(raw)
        checked(reader.unpack('B') == 10, (relative, region_slot, 'unnamed compound'))
        reader.text()
        root = reader.tag(10)
        chunk = [rx * 32 + region_slot % 32, rz * 32 + region_slot // 32]
        checked(root['Position'] == chunk and reader.i == len(raw), (relative, region_slot, chunk))
        timestamp = int.from_bytes(blob[SECTOR + region_slot * 4:SECTOR + (region_slot + 1) * 4], 'big')
        results.append(({'region': str(path.relative_to(ROOT)), 'chunk': chunk, 'dimension': dimension,
                         'region_slot': region_slot, 'byte_offset': start + 4, 'bytes': len(packet),
                         'compression': fmt, 'archive_header_unix_timestamp': timestamp,
                         'compression_byte_and_data_sha256': sha256(packet).hexdigest(),
                         'inflated_nbt_sha256': sha256(raw).hexdigest(), 'data_version': root['DataVersion']},
                        root['Entities']))
    return ({**archive, 'chunks': len(results)}, results)


def snapshot(world, parser, origins):
    checked(world.is_dir() and world.resolve() == world, world)
    counts = Counter()
    natural = {}
    types = Counter()
    reasons = Counter()
    oil = []
    missing_six = []
    files = []
    paths = sorted(world.glob('**/entities/r.*.*.mca'))
    checked(paths, world)
    for path in paths:
        checked(path.resolve() == path, path)
        archive, chunks = region_records(path, world, parser)
        files.append(archive)
        counts['chunks'] += len(chunks)
        for loc, entities in chunks:
            for address, actor in base_actors(entities):
                counts['entities'] += 1
                kind = actor['id']
                reason = actor.get('forge:spawn_type')
                counts['all_natural_tokens'] += reason == 'NATURAL'
                if kind.startswith('dynasty:'):
                    counts['dynasty_entities'] += 1
                    reasons[reason or '(absent)'] += 1
                item = actor.get('Item', {})
                if not (kind in SIX or reason == 'NATURAL' and kind.startswith('dynasty:')
                        or kind == 'minecraft:item' and item.get('id') == OIL):
                    continue
                entity_uuid = uid(actor['UUID'])
                row = {'uuid': entity_uuid, 'id': kind, 'stored_reason': reason, 'position': actor.get('Pos'),
                       'root_index_and_passenger_indices': address, **loc}
                if kind in SIX:
                    missing_six.append(row)
                if kind == 'minecraft:item':
                    oil.append({**row, 'stack': item, 'is_known_original_oil': entity_uuid in origins})
                else:
                    if reason == 'NATURAL':
                        checked(entity_uuid not in natural, (world, entity_uuid))
                        natural[entity_uuid] = row
                        types[kind] += 1
    return {'path': str(world.relative_to(ROOT)), 'regions': files, 'counts': dict(counts),
            'dynasty_mob_saved_reasons': dict(reasons), 'dynasty_natural_species': dict(types),
            'six_target_actors': missing_six, 'saved_oil_item_entities': oil}, natural


def matched_rows(path, ids, kinds):
    rows = defaultdict(list)
    offset = 0
    marks = tuple(kind.encode() for kind in kinds)
    with path.open('rb') as stream:
        for n, raw in enumerate(stream, 1):
            if any(mark in raw for mark in marks):
                row = json.loads(raw)
                if row.get('uuid') in ids and row['kind'] in kinds:
                    rows[row['uuid']].append((row, record(n, offset, raw)))
            offset += len(raw)
    return rows


def natural_frame_binding():
    exact = b'm_47038_ (Lnet/minecraft/world/entity/MobCategory;Lnet/minecraft/server/level/ServerLevel;' \
        b'Lnet/minecraft/world/level/chunk/ChunkAccess;Lnet/minecraft/core/BlockPos;' \
        b'Lnet/minecraft/world/level/NaturalSpawner$SpawnPredicate;' \
        b'Lnet/minecraft/world/level/NaturalSpawner$AfterSpawnCallback;)V spawnCategoryForPosition'
    src = MAPPING.read_bytes()
    cls = b'net/minecraft/world/level/NaturalSpawner net/minecraft/world/level/NaturalSpawner'
    lines = src.splitlines()
    header = lines.index(cls) + 1
    method = lines.index(b'\t' + exact, header) + 1
    checked(all(row.startswith(b'\t') for row in lines[header:method]), 'Mapping owner drift')
    installed = ACCEPTANCE / 'native-gate-preparation-20261028/installed-native-method-descriptors.txt'
    checked('m_47038_(net.minecraft.world.entity.MobCategory' in installed.read_text(), installed)
    return {'source': binding(MAPPING), 'exact_class_and_method': ranges(src, [(header, header), (method, method)]),
            'saved_installed_method_descriptor': binding(installed),
            'recognized_frames': ['NaturalSpawner.spawnCategoryForPosition', 'NaturalSpawner.m_47038_']}


def actual_spawner_stack(frames):
    pattern = r'(?:^|/)net\.minecraft\.world\.level\.NaturalSpawner\.(?:spawnCategoryForPosition|m_47038_)\('
    return any(re.search(pattern, frame) for frame in frames or ())


def observed_lineage(natural):
    path = ACCEPTANCE / 'live-run1/events.jsonl'
    prior = AUDIT / 'general-ecology-historical-uuid-recheck-20261122.json'
    actual = json.loads(prior.read_bytes())
    checked(binding(path) == actual['historical_source'], path)
    original = natural['live_run1']
    rows = matched_rows(path, original, {'confirmed_natural_spawn'})
    proven = []
    unstamped = []
    for entity_uuid, saved in original.items():
        hits = [r for r in rows[entity_uuid] if r[0].get('loaded_from_disk') is False
                and r[0]['species'] == saved['id']]
        with_stack = [r for r in hits if actual_spawner_stack(r[0].get('native_spawn_stack'))]
        if with_stack:
            checked(len(with_stack) == 1, entity_uuid)
            value, line = with_stack[0]
            proven.append({'saved_actor': saved, 'native_observation': line, 'birth_game_tick': value['game_tick'],
                           'also_saved_in_later_host': entity_uuid in natural['later_native_host']})
        elif hits:
            unstamped.append(entity_uuid)
    return {'source': binding(path), 'earlier_scope': binding(prior), 'saved_actors_with_natural_stack': proven,
            'same_species_uuid_join_missing_stack_count': len(unstamped), 'same_species_uuid_join_missing_stack': unstamped}


def later_runtime_lineage(natural):
    origin = natural['static_handoff_copy']
    host = natural['later_native_host']
    new_disk = set(host) - set(origin)
    found = {}
    for folder in ('runtime-03', 'runtime-04'):
        passive = NATIVE_LOGS / folder / 'passive/observer.jsonl'
        driver = NATIVE_LOGS / folder / 'native-driver.jsonl'
        first = matched_rows(passive, new_disk, {'fresh_declared_natural_join'})
        next_readback = matched_rows(driver, new_disk, {'driver_fresh_native_join_candidate', 'post_join_native_world_presence'})
        accepted = []
        for entity_uuid in sorted(new_disk):
            saved = host[entity_uuid]
            for birth, bmeta in first[entity_uuid]:
                if not (birth['species'] == saved['id'] and birth['dimension'] == saved['dimension']
                        and birth['native_spawner_stack_observed'] is True
                        and actual_spawner_stack(birth['native_spawner_stack'])):
                    continue
                joins = [meta for join, meta in next_readback[entity_uuid]
                         if join['kind'] == 'driver_fresh_native_join_candidate' and join['loaded_from_disk'] is False
                         and join['species'] == birth['species'] and join['dimension'] == birth['dimension']
                         and join['game_time'] == birth['game_tick']]
                live = [meta for readback, meta in next_readback[entity_uuid]
                        if readback['kind'] == 'post_join_native_world_presence' and readback['species'] == birth['species']
                        and readback['dimension'] == birth['dimension'] and readback['actual_entity_present_after_later_world_tick']
                        and readback['observed_join_game_time'] == birth['game_tick']
                        and readback['observed_join_game_time'] < readback['presence_game_time']]
                if joins and live and joins[0]['line'] < live[0]['line']:
                    accepted.append({'saved_actor': saved, 'observer_natural_stack': bmeta,
                                     'driver_fresh_join': joins[0], 'later_same_object_presence': live[0],
                                     'native_birth_game_tick': birth['game_tick']})
        confirmed = {r['saved_actor']['uuid'] for r in accepted}
        checked(len(confirmed) == len(accepted), folder)
        found[folder] = {'source': [binding(passive), binding(driver)], 'same_uuid_saved_with_native_chain': accepted,
                         'candidate_matching_observer_uuid_count': len([k for k,v in first.items() if v]),
                         'candidate_matching_driver_uuid_count': len([k for k,v in next_readback.items() if v])}
    return {'new_to_later_save': [host[key] for key in sorted(new_disk)], 'native_cases': found}


def main():
    spec = importlib.util.spec_from_file_location('read_archived_nbt', NBT_READER)
    code = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(code)
    proof = AUDIT / 'general-oil-historical-player-slot-join-20261129.json'
    oil_origins = {r['original_loot']['entity_uuid'] for r in json.loads(proof.read_bytes())['events']['origin_rows']}
    archive = {'live_run1': WORK / 'live-run1/world', 'static_handoff_copy': WORK / 'static-handoff-20261024/world',
               'later_native_host': PRIVATE, 'normal_run1': WORK / 'normal-run1/world',
               'normal_run2': WORK / 'normal-run2/world'}
    cross = WORK / 'cross-build'
    for i in range(1, 8):
        archive[f'cross_dimension_run{i}'] = cross / f'cross-dimension-run{i}/world'
    results, natural = {}, {}
    for name, world in archive.items():
        results[name], natural[name] = snapshot(world, code.Nbt, oil_origins)
    manifest_path = ACCEPTANCE / 'saved-world-checkpoint-manifest.json'
    manifest = json.loads(manifest_path.read_bytes())['files']
    checked(all(manifest[str((ROOT / row['file']).relative_to(archive['static_handoff_copy']))] == row['sha256']
                for row in results['static_handoff_copy']['regions']), manifest_path)
    checked(natural['live_run1'].keys() == natural['static_handoff_copy'].keys(), 'Static clone UUID set changed')
    prepare = ROOT / 'tools/cod4/ecology-native-acceptance/prepare_inputs.py'
    observer = ROOT / 'tools/cod4/ecology-native-acceptance/src/com/dynasty/ecologyqa/observer/EcologyOpportunityObserver.java'
    driver = ROOT / 'tools/cod4/ecology-native-acceptance/src/com/dynasty/ecologyqa/NativeSceneDriver.java'
    pinned = binding(MAPPED)
    checked(pinned['sha256'] == ARCHIVE_DIGESTS[MAPPED], MAPPED)
    with ZipFile(MAPPED) as z:
        native_boundaries = source_ranges(z, {
            MC + 'world/entity/Mob.java': [(432, 438), (492, 500), (1065, 1074)],
            MC + 'world/level/chunk/storage/EntityStorage.java': [(45, 66), (81, 109)],
            MC + 'world/level/entity/PersistentEntitySectionManager.java': [(61, 105), (256, 264)],
            MC + 'world/level/chunk/storage/RegionFile.java': [(25, 33), (54, 74), (104, 148)],
        })
    product = {
        'stage': 'READ_ONLY_SAVED_ENTITY_AND_NATIVE_UUID_CORRELATION',
        'date_asia_shanghai': '2026-12-02',
        'resource_scope': 'Only the listed own QA entity-region archives were read. Save chunks are evidence of storage. '
                          'A NATURAL token can be deserialized and does not by itself show a new runtime attempt.',
        'six_open_species': sorted(SIX), 'empty_array_means_no_matching_record_in_this_archived_scope': True,
        'archival_raw_oil_evidence': binding(proof),
        'parsed_archives': results, 'original_live_lineage': observed_lineage(natural),
        'detached_later_host_lineage': later_runtime_lineage(natural),
        'copy_scope': {'manifest': binding(manifest_path), 'prepare_source': binding(prepare),
                       'prepare_ranges': ranges(prepare.read_bytes(), [(10, 14), (53, 56)]),
                       'prior_dynasty_natural_uuids_repeated_in_later_host': len(set(natural['live_run1']) & set(natural['later_native_host']))},
        'observer_source': {'file': binding(observer), 'ranges': ranges(observer.read_bytes(), [(190, 211)])},
        'driver_source': {'file': binding(driver), 'ranges': ranges(driver.read_bytes(), [(132, 139), (219, 241)])},
        'source_archive': pinned, 'fixed_native_source': native_boundaries, 'runtime_frame_mapping': natural_frame_binding(),
        'nbt_reader': binding(NBT_READER),
        'counts_preserved': {'formal': '93/1000', 'native_births': '24/30', 'same_uuid_material_pickup': '9/10'},
        'formal_credit_added': 0, 'native_credit_added': 0, 'game_or_java_starts': 0,
    }
    print(json.dumps(product, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
