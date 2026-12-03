"""Bind the existing Ocelot pool candidate to an event UUID and preserved NATURAL NBT."""

import argparse
from hashlib import sha256
import importlib.util
import json
from math import floor
from zipfile import ZipFile

from general_ecology_gap_audit_20261129 import AUDIT, MAPPED, binding, checked
from general_ecology_post_house_live_history_20261203 import vector
from general_ecology_private_jar_birth_inputs_20261202 import LAUNCH
from general_ecology_runtime04_six_candidate_trace_20261202 import OLD, raw_rows
from general_ecology_saved_origin_join_20261202 import (
    ACCEPTANCE, NBT_READER, PRIVATE, WORK, base_actors, region_records, uid,
)
from general_fixed_ecology_references_20261129 import ARCHIVE_DIGESTS, BASE_DATA, LEDGER, MC, source_ranges
from general_oil_player_stat_continuity_20261203 import load


CANDIDATE = AUDIT / 'general-native-ocelot-polar-bear-glow-squid-habitat-20261126.json'
OUTPUT = AUDIT / 'general-ecology-ocelot-category-selection-save-control-20261203.json'
TYPE = 'minecraft:ocelot'


def archived_join():
    row, anchor = next((row, anchor) for row, anchor in raw_rows(OLD, {'confirmed_natural_spawn'})
                       if row['species'] == TYPE)
    checked(row['biome'] == 'minecraft:jungle' and row['loaded_from_disk'] is False
            and 'native_spawn_stack' not in row, row)
    search = row['uuid'].encode()
    with OLD.open('rb') as stream:
        checked([i for i, raw in enumerate(stream, 1) if search in raw] == [anchor['line']], anchor)
    return {'file': binding(OLD), 'raw_line': anchor, 'record': row,
            'same_uuid_occurrences_in_full_event_stream': 1}


def saved_control(join):
    module = importlib.util.spec_from_file_location('ocelot_nbt_reader', NBT_READER)
    reader = importlib.util.module_from_spec(module)
    module.loader.exec_module(reader)
    old = WORK / 'live-run1/world'
    handoff = WORK / 'static-handoff-20261024/world'
    row = join['record']
    x, y, z = vector(row['pos'])
    chunk = [floor(x) // 16, floor(z) // 16]
    region_rel = f'entities/r.{chunk[0] // 32}.{chunk[1] // 32}.mca'
    manifest = ACCEPTANCE / 'saved-world-checkpoint-manifest.json'
    paths = [old / region_rel, handoff / region_rel, PRIVATE / region_rel]
    bindings = [binding(path) for path in paths]
    expected_sha = load(manifest)['files'][region_rel]
    checked(expected_sha == load(LAUNCH)['world_files_sha256'][region_rel]
            and {item['sha256'] for item in bindings} == {expected_sha}, bindings)
    _, chunks = region_records(paths[0], old, reader.Nbt)
    loc, entities = next((loc, data) for loc, data in chunks if loc['chunk'] == chunk)
    address, actor = next((address, actor) for address, actor in base_actors(entities)
                          if uid(actor['UUID']) == row['uuid'])
    checked(len(address) == 1 and actor['id'] == row['species'] and actor['Pos'] == [x, y, z]
            and actor['forge:spawn_type'] == 'NATURAL', (address, actor))
    return {'bound_identical_regions': bindings, 'handoff_manifest': binding(manifest),
            'later_launch_manifest': binding(LAUNCH), 'archived_chunk_packet': loc, 'nbt_actor_path': list(address),
            'nbt_same_uuid': uid(actor['UUID']), 'entity_id': actor['id'], 'position': actor['Pos'],
            'spawn_type': actor['forge:spawn_type'], 'age_at_save': actor.get('Age'),
            'persistence_required_at_save': actor.get('PersistenceRequired'),
            'nbt_reader': binding(NBT_READER)}


def fixed_pool(candidate):
    pins = [binding(p) for p in (MAPPED, BASE_DATA)]
    checked(all(p['sha256'] == ARCHIVE_DIGESTS[path] for path, p in zip((MAPPED, BASE_DATA), pins)), pins)
    biome_rows = {}
    with ZipFile(BASE_DATA) as z:
        for biome in ('jungle', 'bamboo_jungle', 'sparse_jungle'):
            member = f'data/minecraft/worldgen/biome/{biome}.json'
            raw = z.read(member)
            spawners = json.loads(raw)['spawners']
            rows = [{'pool': key, **entry} for key, values in spawners.items()
                    for entry in values if entry['type'] == TYPE]
            checked(rows == candidate['biome_rows'].get(biome, []), rows)
            biome_rows[biome] = {'member': member, 'member_sha256': sha256(raw).hexdigest(), 'rows': rows}
    with ZipFile(MAPPED) as z:
        chain = source_ranges(z, {
            MC + 'data/worldgen/biome/OverworldBiomes.java': [(100, 112)],
            MC + 'world/entity/EntityType.java': [(235, 235)],
            MC + 'world/level/NaturalSpawner.java': [(103, 109), (152, 180), (208, 225), (252, 264), (470, 489)],
        })
    return {'pinned_mapped_and_data_archives': pins, 'base_data_groups': biome_rows, 'call_sites': chain}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--verify', action='store_true')
    args = parser.parse_args()
    candidate = load(CANDIDATE)['mechanisms'][0]
    checked(candidate['name'] == 'Ocelot selection pool differs from entity accounting category', CANDIDATE)
    join = archived_join()
    ledger = load(LEDGER)
    document = {
        'stage': 'EXISTING_OCELOT_POOL_CANDIDATE_WITH_ARCHIVED_EVENT_TO_DISK_CONTROL',
        'date_asia_shanghai': '2026-12-03',
        'prior_candidate_binding': binding(CANDIDATE),
        'current_acceptance_ledger': binding(LEDGER), 'formal_count_read': ledger['independently_accepted'],
        'archive_event': join, 'archive_save': saved_control(join), 'fixed_source_comparison': fixed_pool(candidate),
        'findings': [
            'Pinned Minecraft declares a MONSTER weighted row for the Ocelot in jungle and bamboo_jungle. '
            'Its entity type is CREATURE. Selection, per-position pool membership and category admission '
            'use the attempted category. The normal afterSpawn callback charges the actual type category.',
            'One recorded non-disk NATURAL event in minecraft:jungle joins by UUID, type and exact position '
            'to the NATURAL actor in the archived entity-region packet. All three retained copies are '
            'byte-identical and two contemporaneous manifests pin the same region. Count one saved actor.',
            'The old helper did not retain a native stack for this actor and no event records the caller '
            'category, weighted row, gap inside the live pool or intervening same-object readback. The '
            'record is compatible with the default MONSTER route and cannot show the CREATURE gate opened.',
            'This adds a reproducible saved actor comparator to the existing 2026-11-26 Ocelot candidate. '
            'It adds zero new distinct mechanisms and closes none of the six Dynasty births.',
        ],
        'native_counts': {'births': '24/30', 'same_uuid_pickups': '9/10'},
        'formal_credit_added': 0, 'dynasty_birth_credit_added': 0, 'game_or_java_starts': 0,
    }
    encoded = json.dumps(document, ensure_ascii=False, indent=2) + '\n'
    if args.verify:
        checked(OUTPUT.read_text() == encoded, OUTPUT)
    else:
        with OUTPUT.open('x', encoding='utf-8') as handle:
            handle.write(encoded)
    print('verified one Ocelot NATURAL event against its identical saved UUID in three retained copies')


if __name__ == '__main__':
    main()
