"""Review native spawn-group row identity against the saved post-house biome boundary."""

import argparse
from hashlib import sha256
import importlib.util
import json
from zipfile import ZipFile

from general_ecology_gap_audit_20261129 import AUDIT, MAPPED, binding, checked
from general_ecology_post_house_live_history_20261203 import OUTPUT as ROAD, OLD_TABLE
from general_ecology_refugee_plains_selection_20261203 import OUTPUT as REBUILT_POOL
from general_ecology_runtime04_observer_and_pool_20261202 import OUTPUT as MIXINS
from general_ecology_runtime04_six_candidate_trace_20261202 import Archive
from general_ecology_saved_origin_join_20261202 import NBT_READER, PRIVATE, WORK
from general_fixed_ecology_references_20261129 import ARCHIVE_DIGESTS, BASE_DATA, FORGE, LEDGER, MC, source_ranges
from general_oil_player_stat_continuity_20261203 import load


OUTPUT = AUDIT / 'general-ecology-native-group-row-continuity-candidate-20261203.json'
BIOMES = ('minecraft:plains', 'minecraft:sunflower_plains', 'minecraft:forest')
TARGETS = {'night_watchman', 'swindler', 'famished_refugee', 'herb_picker', 'jingwei_bird', 'snail_maiden'}
OBSERVED_TARGETS = ('night_watchman', 'swindler', 'famished_refugee')
ROAD_PAIR = ((728, 109, -660), (731, 109, -657))
COMPARATORS = {
    'EA-0003': 'Structure-specific search selects a pool by index and structure state. This check depends on the '
               'concrete object inside the pool and can reject a value-equivalent row.',
    'EA-0008': 'Functional registered spawn data preserve native placement failures and test offset habitat. '
               'The selected SpawnerData object is checked before the placement rule is invoked.',
    'EA-0039': 'Global/local population caps, biome costs and post-request accounting concern entry and debit. '
               'The comparison here happens after the category is entered and before the species rule.',
    'EA-0087': 'Tropical fish transmits initial phenotype through SpawnGroupData at finalization. SpawnerData '
               'identity is already required before creating each candidate entity.',
    'EA-0096': 'Initial decoration groups use a chunk-seeded category loop on the generation path. This membership '
               'check is specific to the live NaturalSpawner path and its repeated potential event.',
}


def fixed_source():
    archives = [binding(path) for path in (MAPPED, BASE_DATA)]
    checked(all(record['sha256'] == ARCHIVE_DIGESTS[path]
                for record, path in zip(archives, (MAPPED, BASE_DATA))), archives)
    with ZipFile(MAPPED) as archive:
        chain = source_ranges(archive, {
            MC + 'world/level/NaturalSpawner.java': [(130, 196), (208, 225), (252, 264)],
            MC + 'world/level/biome/MobSpawnSettings.java': [(32, 56), (75, 103), (116, 148)],
            MC + 'world/level/biome/Biome.java': [(91, 94)],
            MC + 'util/random/WeightedEntry.java': [(13, 27)],
            MC + 'util/random/WeightedRandomList.java': [(9, 50)],
            FORGE + 'common/ForgeMod.java': [(210, 218)],
            FORGE + 'server/ServerLifecycleHooks.java': [(221, 241)],
            FORGE + 'common/world/ModifiableBiomeInfo.java': [(80, 95), (117, 125), (139, 144)],
            FORGE + 'common/world/ForgeBiomeModifiers.java': [(150, 175)],
            FORGE + 'common/world/MobSpawnSettingsBuilder.java': [(17, 40)],
            FORGE + 'event/level/LevelEvent.java': [(123, 159), (177, 205)],
            FORGE + 'event/ForgeEventFactory.java': [(978, 984)],
        })
    with ZipFile(BASE_DATA) as archive:
        sheep = {}
        for name in BIOMES:
            path = f'data/minecraft/worldgen/biome/{name.partition(":")[2]}.json'
            data = archive.read(path)
            entry, = [x for x in json.loads(data)['spawners']['creature'] if x['type'] == 'minecraft:sheep']
            checked(entry == {'type': 'minecraft:sheep', 'minCount': 4, 'maxCount': 4, 'weight': 12}, entry)
            sheep[name] = {'member': path, 'member_sha256': sha256(data).hexdigest(), 'row': entry}
    return {'archives': archives, 'source_members': chain, 'same_valued_vanilla_rows_in_separate_biome_members': sheep}


def pinned_release_rows():
    biomes = load(REBUILT_POOL)['complete_literal_data_creature_inputs']['biome_data_and_literal_rows']
    checks = {name: {} for name in OBSERVED_TARGETS}
    for name, rows in biomes.items():
        for row in rows['literal_dynasty_creature_rows']:
            key = row['type'].partition(':')[2]
            if key in checks:
                checks[key][name] = row
    for name, rows in checks.items():
        checked(tuple(rows) == BIOMES and all(row['weight'] == row['minCount'] == row['maxCount'] == 1
                                             for row in rows.values()), rows)
        checked(len({r['declaration'] for r in rows.values()}) == 1, (name, rows))
    natives = load(OLD_TABLE)['observations']
    old_rows = {row['id']: [b for b in row['biomes'] if b['native_spawn_entries']]
                for row in natives if row['kind'] == 'registered_species' and row['id'] in TARGETS}
    checked(old_rows.keys() == TARGETS and all(rows and all(row['native_spawn_entries'] ==
            [{'weight': 1, 'min': 1, 'max': 1}] for row in rows) for rows in old_rows.values()), old_rows)
    return {'sealed_pool_readback': binding(REBUILT_POOL), 'shared_modifiers_in_three_biomes': checks,
            'earlier_observed_base_table': binding(OLD_TABLE),
            'six_old_registered_singleton_entry_counts': {name: len(rows) for name, rows in sorted(old_rows.items())}}


def saved_boundary():
    spec = importlib.util.spec_from_file_location('spawn_row_boundary_nbt', NBT_READER)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    older = WORK / 'static-handoff-20261024/world'
    selected = {}
    for label, world in (('prior_static_handoff', older), ('runtime04_saved_copy', PRIVATE)):
        reader = Archive(world, module.Nbt)
        found = [reader.readback_biome(pos, 20261023) for pos in ROAD_PAIR]
        checked(tuple(p['saved_block_biome'] for p in found) == BIOMES[:2], found)
        selected[label] = {
            'regions': [binding(p) for p in sorted(reader.paths)], 'biome_samples': found,
        }
    paired = load(ROAD)['older_real_start_and_night_direct_callbacks']['night_paired_old_callbacks']
    matching = [row for row in paired if row['pos'] == ', '.join(map(str, ROAD_PAIR[0]))]
    checked(matching and all(row['night'] and row['biome'] == BIOMES[0] for row in matching), matching)
    return {'positions': ROAD_PAIR, 'saved_biome_reads': selected, 'older_positive_references': binding(ROAD),
            'night_direct_callback_pairs_at_first_point': matching,
            'nearby_boundary_reach': 'A +3 X/+3 Z inner drift lies within the next candidate offset interval. '
                                     'Geometry and actual native motion across the boundary are unobserved.'}


def formal_comparison():
    ledger = load(LEDGER)
    selected = {r['id']: {'semantic_key': r['semantic_key'], 'overlap_review': COMPARATORS[r['id']]}
                for r in ledger['accepted'] if r['id'] in COMPARATORS}
    checked(selected.keys() == COMPARATORS.keys(), selected)
    return {'ledger_binding': binding(LEDGER), 'formal_count': ledger['independently_accepted'],
            'per_entry_semantic_comparison': selected}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--verify', action='store_true')
    args = parser.parse_args()
    receipt = {
        'stage': 'AUTHOR_CANDIDATE_NATIVE_SPAWN_GROUP_ROW_IDENTITY_RECHECK', 'date_asia_shanghai': '2026-12-03',
        'fixed_native_and_forge_source': fixed_source(), 'private_data_bindings': pinned_release_rows(),
        'saved_post_house_counterpart': saved_boundary(), 'loaded_mixin_inventory_reused': binding(MIXINS),
        'dedup': formal_comparison(),
        'mechanism': 'The live loop binds a single SpawnerData for this group. At every attempted position '
                     'it obtains the current event-adjusted pool and requires the very same entry in it. '
                     'Changing the list container is harmless if the element persists. Separate, value-identical '
                     'objects or a canceled pool fail before placement. Forge explicitly documents entry reuse.',
        'forest_and_road_application': 'Separated vanilla biome JSON rows for sheep decode independently. '
                                       'A single Forge add-spawns modifier instead inserts one shared '
                                       'entry under the matching category in all of its tagged biomes. '
                                       'That route covers both saved post-house biome cells for the Dynasty rows. '
                                       'It does not depend on both sides simply naming the same species.',
        'runtime_limit': 'All six bound target rows are singleton groups. After their draw there is no second inner '
                         'position under that row, so a later same-group terrain crossing cannot explain their '
                         'recorded gaps. Selection and immediate membership still query again at the same '
                         'position. No retained trace records pool element identity or whether any subscriber '
                         'introduced, removed, canceled or replaced a matching row for an actual target attempt.',
        'proposal_boundary': 'At most one candidate for per-position identity continuity of a chosen row, '
                             'pending independent review. Biome copying, group loops and event cancellation '
                             'are the links of that mechanism.',
        'native_births': '24/30', 'same_uuid_pickups': '9/10',
        'formal_credit_added': 0, 'native_credit_added': 0, 'game_or_java_starts': 0,
    }
    encoded = json.dumps(receipt, ensure_ascii=False, indent=2) + '\n'
    if args.verify:
        checked(OUTPUT.read_text() == encoded, OUTPUT)
    else:
        with OUTPUT.open('x', encoding='utf-8') as handle:
            handle.write(encoded)
    print('verified fixed native group entry identity and archived plains/sunflower boundary')


if __name__ == '__main__':
    main()
