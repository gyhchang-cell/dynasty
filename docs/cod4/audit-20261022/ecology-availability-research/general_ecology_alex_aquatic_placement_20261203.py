"""Read fixed Alex's Mobs placement branches against the saved Dynasty cold-ocean column."""

import argparse
from hashlib import sha1, sha256
import importlib.util
import json
from zipfile import ZipFile

from general_ecology_gap_audit_20261129 import AUDIT, MAPPED, ROOT, binding, checked, ranges
from general_ecology_oil_location_habitats_20261202 import Archive
from general_ecology_runtime04_six_candidate_trace_20261202 import OUTPUT as CROSSWALK
from general_ecology_saved_origin_join_20261202 import NBT_READER, PRIVATE, WORK
from general_fixed_ecology_references_20261129 import ARCHIVE_DIGESTS, BASE_DATA, MC, source_ranges
from general_oil_player_stat_continuity_20261203 import load


OUTPUT = AUDIT / 'general-ecology-alex-fixed-aquatic-placement-comparison-20261203.json'
REPO = ROOT / 'tools/cod4/legacy-migration-acceptance/.work/sources/AlexModGuy__AlexsMobs'
REVISION = '09755dade2cfbdf14839e026d3af446f9d3ff843'
SRC = 'src/main/java/com/github/alexthe666/alexsmobs/'
LEDGER = AUDIT / 'master-acceptance-ledger.json'
NATIVE_TAG = 'data/minecraft/tags/worldgen/biome/is_deep_ocean.json'
SOURCES = {
    'AlexsMobs.java': [(98, 104)],
    'world/AMMobSpawnBiomeModifier.java': [(13, 31)],
    'world/AMWorldRegistry.java': [(46, 59), (100, 102), (124, 126), (208, 210)],
    'config/BiomeConfig.java': [(29, 40), (68, 70), (111, 136)],
    'config/DefaultBiomes.java': [(191, 194), (316, 317), (594, 597)],
    'config/AMConfig.java': [(38, 39), (55, 57), (112, 113), (322, 324)],
    'config/CommonConfig.java': [(365, 366), (500, 500)],
    'entity/AMEntityRegistry.java': [(49, 49), (60, 60), (100, 100), (170, 170),
                                     (178, 178), (206, 206), (357, 363)],
    'entity/EntityBlobfish.java': [(67, 69), (79, 88), (95, 105), (135, 162),
                                  (245, 269), (290, 298), (313, 315)],
    'entity/EntityMimicOctopus.java': [(117, 124), (151, 165)],
    'entity/EntityLobster.java': [(73, 77), (85, 87), (307, 310)],
    'misc/AMTagRegistry.java': [(202, 203)],
    'client/render/RenderBlobfish.java': [(21, 34)],
}
MISSING_BLOB_PATHS = (
    'src/main/resources/data/alexsmobs/forge/biome_modifier/am_mob_spawns.json',
    'src/main/resources/data/alexsmobs/tags/blocks/mimic_octopus_spawns.json',
    'src/main/resources/data/alexsmobs/tags/blocks/lobster_spawns.json',
)


def read_alex_sources(sources=SOURCES, missing_paths=MISSING_BLOB_PATHS):
    header, tree = REPO / 'source.json', REPO / 'tree.json'
    meta = load(header)
    listing = load(tree)
    checked(meta['repo'] == 'AlexModGuy/AlexsMobs' and meta['sha'] == listing['sha'] == REVISION
            and not listing['truncated'], header)
    blobs = {entry['path']: entry['sha'] for entry in listing['tree'] if entry['type'] == 'blob'}
    found = {}
    for name, spans in sources.items():
        key = SRC + name
        path = REPO / key
        raw = path.read_bytes()
        digest = sha1(f'blob {len(raw)}\0'.encode() + raw).hexdigest()
        checked(digest == blobs[key], key)
        found[key] = {'bound_file': binding(path), 'tree_blob_sha1': digest, 'reviewed_ranges': ranges(raw, spans)}
    for key in missing_paths:
        checked(key in blobs and not (REPO / key).exists(), key)
    return {
        'revision': REVISION, 'source_index': binding(header), 'recursive_tree': binding(tree),
        'verified_source_files': found, 'dependency_blob_bytes_not_present': {
            key: blobs[key] for key in missing_paths
        },
    }


def compare_frozen_column():
    spec = importlib.util.spec_from_file_location('alex_aquatic_comparison_nbt', NBT_READER)
    nbt = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(nbt)
    early = Archive(WORK / 'static-handoff-20261024/world', nbt.Nbt)
    late = Archive(PRIVATE, nbt.Nbt)
    cross = load(CROSSWALK)
    prior = cross['per_species']['snail_maiden']['three_distinct_old_direct_candidate_positions']
    positions = [item['position'] for item in prior]
    checked(positions == [[488, y, 488] for y in (50, 51, 52)], positions)
    column = {}
    for i in range(49, 64):
        pos = (488, i, 488)
        p, q = (archive.readback_blocks(pos)['feet'] for archive in (early, late))
        checked(p == q, pos)
        column[i] = q['Name']
    checked(column[49] == 'minecraft:gravel' and column[63] == 'minecraft:air'
            and all(column[i] == 'minecraft:water' for i in range(50, 63)), column)
    with ZipFile(BASE_DATA) as game:
        raw = game.read(NATIVE_TAG)
        vanilla_default_deep = json.loads(raw)['values']
    checked('minecraft:cold_ocean' not in vanilla_default_deep, raw)
    return {
        'dynasty_historical_and_runtime04_column_binding': binding(CROSSWALK),
        'fixed_terrain': column, 'dynasty_biome': 'minecraft:cold_ocean',
        'pinned_vanilla_deep_ocean_tag': {'member': NATIVE_TAG, 'member_sha256': sha256(raw).hexdigest(),
                                         'values': vanilla_default_deep},
        'comparison': [
            {'xyz': [x, y, z], 'blobfish_default_vertical_threshold_passes': y <= 25,
             'blobfish_separate_ten_cell_live_pressure_check_water_satisfies_static_literal_part':
             all(column[i] == 'minecraft:water' for i in range(y, y + 10)),
             'octopus_first_nonfluid_cell': [x, 49, z], 'octopus_first_nonfluid_block': column[49],
             'octopus_tag_membership': None, 'lobster_own_placement_water_branch_literal_passes': True}
            for x, y, z in positions
        ],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--verify', action='store_true')
    args = parser.parse_args()
    assets = {path: binding(path) for path in (MAPPED, BASE_DATA)}
    checked(all(value['sha256'] == ARCHIVE_DIGESTS[path] for path, value in assets.items()), assets)
    with ZipFile(MAPPED) as src:
        forge = source_ranges(src, {
            MC + 'world/level/NaturalSpawner.java': [(208, 222), (244, 249), (298, 326)],
            MC + 'world/entity/MobCategory.java': [(6, 14)],
        })
    ledger = load(LEDGER)
    by_id = {row['id']: row['semantic_key'] for row in ledger['accepted']}
    compared = ['EA-0005', 'EA-0007', 'EA-0018', 'EA-0087', 'EA-0090', 'EA-0096']
    product = {
        'stage': 'OFFLINE_FIXED_AQUATIC_PLACEMENT_AND_SAVED_COLUMN_COMPARISON',
        'date_asia_shanghai': '2026-12-03',
        'alex_smobs_local_research': read_alex_sources(), 'fixed_forge_sources': {
            'archive': assets[MAPPED], 'ranges': forge, 'vanilla_data_archive': assets[BASE_DATA],
        },
        'stored_dynasty_column_comparison': compare_frozen_column(),
        'accepted_mechanisms_compared': {key: by_id[key] for key in compared},
        'ledger_pin': binding(LEDGER), 'reference_classification': 'STATIC_SOURCE_COMPARISONS_ONLY',
        'findings': [
            'Blobfish is WATER_AMBIENT with IN_WATER placement. Source defaults use the deep-ocean tag, '
            'weight 30, group 2, placement Y <= 25 and water at feet plus above, except the predicate '
            'returns true for SPAWNER. Instance roll <=0 is a separate pass. Its live pressure phenotype '
            'retests ten positions upward where each may be water or solid. The saved world boolean '
            'and scale have different persistence from the bucket tag, which copies slime and scale '
            'without pressure. Pressure here affects rendering and is no spawn receipt.',
            'Mimic Octopus is WATER_CREATURE with IN_WATER placement and a separate instance random roll. '
            'Its predicate descends through any nonempty fluid until the first empty cell or Y1, then '
            'tests the block tag and sea-level bound. This is a vertical substrate projection. It '
            'does not inspect a connected water volume across neighboring columns.',
            'Lobster is WATER_AMBIENT. Its own predicate allows either a tagged support or water at feet. '
            'The Forge NaturalSpawner IN_WATER placement, reached earlier, requires water at feet and '
            'a non-conducting block above. The support-tag alternative does not establish natural '
            'placement on dry land through this native path.',
            'All three old Snail Maiden heights have water at and above their feet and ten consecutive '
            'water cells upward. They fail the Blobfish default Y rule, and the first nonfluid block '
            'downward is gravel at Y49. The optional octopus/lobster substrate resource contents, '
            'packaged biome modifier resource contents and effective external configs are absent from '
            'the fixed local Java sources. There is no Alex’s Mobs runtime observation here.',
        ],
        'original_native_counts': {'species_births': '24/30', 'same_uuid_material_pickup': '9/10'},
        'new_formal_or_native_credit': 0, 'game_or_java_started': False,
    }
    rendered = json.dumps(product, ensure_ascii=False, indent=2) + '\n'
    if args.verify:
        checked(OUTPUT.read_text() == rendered, OUTPUT)
    else:
        with OUTPUT.open('x') as stream:
            stream.write(rendered)
    print('verified fixed Alex’s Mobs aquatic placement sources and saved Dynasty column')


if __name__ == '__main__':
    main()
