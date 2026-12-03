"""Read the ACTIVE registry save data and static candidate tag inputs for runtime-04."""

import argparse
from collections import defaultdict
from hashlib import sha256
import importlib.util
import io
import json
from zipfile import ZipFile

from general_ecology_gap_audit_20261129 import AUDIT, MAPPED, ROOT, binding, checked
from general_ecology_observed_phase_boundaries_20261202 import DATE, load
from general_ecology_private_jar_birth_inputs_20261202 import LAUNCH
from general_ecology_runtime04_six_candidate_trace_20261202 import OUTPUT as SIX_TRACE, RUNTIME, raw_rows
from general_ecology_saved_origin_join_20261202 import (
    ACCEPTANCE, NBT_READER, PRIVATE, SIX, WORK,
)
from general_fixed_ecology_references_20261129 import (
    ARCHIVE_DIGESTS, BASE_DATA, FORGE, FORGE_UNIVERSAL, MC, source_ranges,
)


OUTPUT = AUDIT / 'general-ecology-runtime04-saved-entity-registry-and-candidate-tags-20261202.json'
PREPARED = RUNTIME.parent / 'session-inputs.json'
BIOMES = {'minecraft:cold_ocean', 'minecraft:forest', 'minecraft:plains'}


def registry_snapshot(path, nbt):
    root = nbt.read(path)
    fml = root['fml']
    data = root['Data']
    entity = fml['Registries']['minecraft:entity_type']
    indexed = {}
    for row in entity['ids']:
        checked(row['K'] not in indexed, row)
        indexed[row['K']] = row['V']
    selected = {key: indexed[key] for key in sorted(SIX)}
    for key in selected:
        checked(sum(n == selected[key] for n in indexed.values()) == 1
                and all(not any(key in str(entry) for entry in entity[field])
                        for field in ('aliases', 'blocked', 'overrides')), key)
    mods = {row['ModId']: row['ModVersion'] for row in fml['LoadingModList']}
    return {
        'file': binding(path), 'game_tick': data['Time'], 'day_time': data['DayTime'],
        'gamerule_doMobSpawning': data['GameRules']['doMobSpawning'], 'difficulty_id': data['Difficulty'],
        'enabled_packs': data['DataPacks']['Enabled'], 'disabled_packs': data['DataPacks']['Disabled'],
        'saved_entity_id_registry_count': len(indexed), 'six_registered_entity_ids': selected,
        'saved_worldgen_biome_id_rows': len(fml['Registries']['minecraft:worldgen/biome']['ids']),
        'relevant_mod_versions': {mod: mods[mod] for mod in ('dynasty', 'forge', 'minecraft', 'dynastyecologyqa',
                                  'modernfix', 'radium') if mod in mods},
    }


def relevant_data(path):
    if not path.startswith('data/') or not path.endswith('.json'):
        return False
    return any(part in path for part in ('/tags/worldgen/biome/', '/forge/biome_modifier/', '/worldgen/biome/'))


def scan_zip(archive, source, resources, embedded):
    for name in sorted(archive.namelist()):
        if name.lower().endswith('.jar'):
            raw = archive.read(name)
            nested = {'parent': source, 'member': name, 'sha256': sha256(raw).hexdigest(), 'bytes': len(raw)}
            embedded.append(nested)
            with ZipFile(io.BytesIO(raw)) as inner:
                scan_zip(inner, nested, resources, embedded)
        elif relevant_data(name):
            raw = archive.read(name)
            resources[name].append({'source': source, 'member': name, 'sha256': sha256(raw).hexdigest(),
                                    'value': json.loads(raw)})


def declarations(manifest):
    resources = defaultdict(list)
    embedded = []
    outer = []
    for name, digest in sorted(manifest['final_private_files_sha256'].items()):
        if name.startswith('mods/') and name.lower().endswith('.jar'):
            path = PRIVATE.parent.parent / name
            checked(path.resolve() == path, path)
            bound = binding(path)
            checked(bound['sha256'] == digest, path)
            outer.append(bound)
            with ZipFile(path) as archive:
                scan_zip(archive, bound, resources, embedded)
    for path in (BASE_DATA, FORGE_UNIVERSAL):
        bound = binding(path)
        checked(bound['sha256'] == ARCHIVE_DIGESTS[path], path)
        with ZipFile(path) as archive:
            scan_zip(archive, bound, resources, embedded)
    return resources, outer, embedded


def tag_sources(resources, root, verified, ancestry=()):
    checked(root not in ancestry and root.startswith('#'), (root, ancestry))
    namespace, key = root[1:].split(':', 1)
    path = f'data/{namespace}/tags/worldgen/biome/{key}.json'
    values = resources[path]
    # For the three candidate biomes and these tag trees each file had one physical source.
    checked(len(values) == 1, ('Multiple declarations or absent tag', root, values))
    verified[path] = values[0]
    entries = set()
    for member in values[0]['value']['values']:
        checked(isinstance(member, str), (root, member))
        if member.startswith('#'):
            entries.update(tag_sources(resources, member, verified, (*ancestry, root)))
        else:
            entries.add(member)
    return entries


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--verify', action='store_true')
    args = parser.parse_args()
    spec = importlib.util.spec_from_file_location('ecology_runtime_registry_nbt', NBT_READER)
    nbt = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(nbt)
    main_before = WORK / 'static-handoff-20261024/world/level.dat'
    start_copy = PRIVATE / 'level.dat_old'
    end_copy = PRIVATE / 'level.dat'
    snapshots = {label: registry_snapshot(p, nbt) for label, p in (
        ('original_checkpoint', main_before), ('runtime04_initial_saved_copy', start_copy), ('runtime04_final_saved_copy', end_copy),
    )}
    obs = RUNTIME / 'passive/observer.jsonl'
    started, start_anchor = next(raw_rows(obs, {'observer_started'}))
    outcome = RUNTIME / 'outcome.json'
    checked(snapshots['original_checkpoint']['file']['sha256'] == load(PREPARED)['world_files_sha256']['level.dat']
            and snapshots['runtime04_initial_saved_copy']['game_tick'] == started['overworld_game_tick']
            and snapshots['runtime04_final_saved_copy']['game_tick'] > started['overworld_game_tick']
            and load(outcome)['native_save_all_dimensions_log_observed'], snapshots)
    checked(all(row['gamerule_doMobSpawning'] == 'true' and row['difficulty_id'] == 2 for row in snapshots.values()),
            snapshots)
    checked(snapshots['runtime04_initial_saved_copy']['six_registered_entity_ids']
            == snapshots['runtime04_final_saved_copy']['six_registered_entity_ids']
            == snapshots['original_checkpoint']['six_registered_entity_ids'], snapshots)
    launch = load(LAUNCH)
    checked(not any(key.startswith('datapacks/') for key in launch['world_files_sha256']),
            'Additional world-side datapack requires separate analysis')
    resources, outer, embedded = declarations(launch)
    trace = load(SIX_TRACE)
    observed_biomes = {r['old_direct_callback']['biome'] for sp in trace['per_species'].values()
                      for r in sp['three_distinct_old_direct_candidate_positions']}
    checked(observed_biomes == BIOMES, observed_biomes)
    used_sources = {}
    original_reg = ACCEPTANCE / 'normal-run2-observations.json'
    registries = {row['id']: {b['biome']: b['native_spawn_entries'] for b in row['biomes']}
                  for row in load(original_reg)['observations'] if row['kind'] == 'registered_species'}
    species_result = {}
    for target in sorted(SIX):
        name = target.partition(':')[2]
        path = f'data/dynasty/forge/biome_modifier/secondary_{name}.json'
        checked(len(resources[path]) == 1, path)
        declaration = resources[path][0]
        used_sources[path] = declaration
        payload = declaration['value']
        checked(payload['type'] == 'forge:add_spawns' and payload['biomes'] == f'#dynasty:secondary/{name}'
                and payload['spawners'] == {'type': target, 'weight': 1, 'minCount': 1, 'maxCount': 1},
                path)
        only_static = tag_sources(resources, payload['biomes'], used_sources)
        for biome in observed_biomes:
            old_membership = registries[name].get(biome, ()) == [{'weight': 1, 'min': 1, 'max': 1}]
            checked((biome in only_static) == old_membership, (name, biome))
        anchor_biomes = {r['old_direct_callback']['biome']
                         for r in trace['per_species'][name]['three_distinct_old_direct_candidate_positions']}
        checked(anchor_biomes <= only_static, name)
        species_result[target] = {'registry_id': snapshots['runtime04_final_saved_copy']['six_registered_entity_ids'][target],
                                  'registered_modifier_source': path, 'source_supported_candidate_biomes':
                                      sorted(only_static & observed_biomes), 'direct_anchor_biomes': sorted(anchor_biomes)}
    base_rows = {}
    for biome in sorted(observed_biomes):
        path = f'data/minecraft/worldgen/biome/{biome.partition(":")[2]}.json'
        checked(len(resources[path]) == 1, (biome, resources[path]))
        item = resources[path][0]
        base_rows[biome] = {'source': {k: v for k, v in item.items() if k != 'value'},
                            'vanilla_creature_rows': item['value']['spawners'].get('creature', [])}
    other_modifiers = {}
    for path, values in sorted(resources.items()):
        if '/forge/biome_modifier/' in path and not path.startswith('data/dynasty/'):
            other_modifiers[path] = values
    native = binding(MAPPED)
    checked(native['sha256'] == ARCHIVE_DIGESTS[MAPPED], MAPPED)
    with ZipFile(MAPPED) as archive:
        input_sources = source_ranges(archive, {
            FORGE + 'common/ForgeHooks.java': [(1257, 1280)],
            FORGE + 'registries/RegistryManager.java': [(181, 187)],
            FORGE + 'registries/ForgeRegistry.java': [(853, 867)],
            FORGE + 'common/world/ForgeBiomeModifiers.java': [(164, 175)],
            MC + 'world/level/storage/LevelStorageSource.java': [(464, 475)],
        })
    receipt = {
        'stage': 'RUNTIME04_SAVED_ACTIVE_REGISTRATION_AND_MATCHED_STATIC_BIOME_CANDIDATES',
        'date_asia_shanghai': DATE,
        'launch_manifest': binding(LAUNCH), 'birth_terrain_crosswalk': binding(SIX_TRACE),
        'runtime_outcome': binding(outcome), 'observer_start': {'file': binding(obs), 'raw': start_anchor},
        'active_entity_registry_snapshots': snapshots,
        'exact_outer_private_jars': outer, 'nested_jar_payloads': embedded,
        'world_datapacks_in_launch_manifest': 0,
        'original_direct_harness_biome_table': binding(original_reg),
        'six_species_static_membership': species_result,
        'tag_and_modifier_resources': used_sources, 'base_creature_rows': base_rows,
        'other_mod_biome_modifier_slots': other_modifiers,
        'forge_source_archive': native, 'registered_save_and_modifier_source': input_sources,
        'bounds': [
            'Forge serializes a snapshot of its ACTIVE persisted registry. Both runtime-04 saves retain '
            'all six names with the same actual numeric IDs. This independently proves registration.',
            'All six anchor biomes are admitted by the matching private pack biome modifier and unique '
            'inspected resource tag chain. Those declarative memberships agree with the older observed table '
            'at these three biomes. That older table belongs to a separate harness run.',
            'The private save does not serialize the dynamic worldgen biome spawn table. Other mods have '
            'biome modifier entry points, and Forge allows candidate interception or replacement. This source '
            'screen cannot supply an effective per-attempt probability, chosen row or rejection for runtime-04.',
        ],
        'births': [24, 30], 'same_uuid_pickups': [9, 10],
        'formal_credit_added': 0, 'new_births': 0, 'game_or_java_starts': 0,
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
