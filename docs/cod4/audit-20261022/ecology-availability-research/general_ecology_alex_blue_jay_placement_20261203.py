"""Check the fixed Blue Jay leaf rule against the three saved Jingwei positions."""

import argparse
from hashlib import sha256
import json
from zipfile import ZipFile

from general_ecology_alex_aquatic_placement_20261203 import read_alex_sources
from general_ecology_gap_audit_20261129 import AUDIT, MAPPED, binding, checked
from general_ecology_runtime04_six_candidate_trace_20261202 import OUTPUT as CROSSWALK
from general_fixed_ecology_references_20261129 import ARCHIVE_DIGESTS, BASE_DATA, MC, source_ranges
from general_oil_player_stat_continuity_20261203 import load


OUTPUT = AUDIT / 'general-ecology-alex-blue-jay-leaf-placement-comparison-20261203.json'
EXISTING = AUDIT / 'coordinator-sugar-glider-whole-preack-review-20261111.json'
SOURCES = {
    'entity/AMEntityRegistry.java': [(145, 145), (155, 155), (172, 172), (233, 233), (240, 240), (357, 376)],
    'entity/EntityBlueJay.java': [(121, 136)],
    'config/BiomeConfig.java': [(104, 104)],
    'config/DefaultBiomes.java': [(10, 19)],
    'config/AMConfig.java': [(184, 185), (451, 452)],
    'config/CommonConfig.java': [(491, 492)],
    'world/AMWorldRegistry.java': [(313, 315)],
}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--verify', action='store_true')
    args = parser.parse_args()
    files = {path: binding(path) for path in (MAPPED, BASE_DATA)}
    checked(all(value['sha256'] == ARCHIVE_DIGESTS[path] for path, value in files.items()), files)
    archived = load(CROSSWALK)['per_species']['jingwei_bird']
    points = archived['three_distinct_old_direct_candidate_positions']
    checked(archived['placement_type'] == 'NO_RESTRICTIONS' and len(points) == 3, CROSSWALK)
    rows = [{'position': p['position'], 'historical_callback': p['old_direct_callback']['raw'],
             'blocks': p['fixed_old_and_later_block_states'],
             'separate_historical_max_local_brightness': p['old_direct_callback']['brightness']} for p in points]
    checked([r['blocks']['support']['Name'] for r in rows] == ['minecraft:stone', 'minecraft:air', 'minecraft:air']
            and all(r['blocks']['head']['Name'] == r['blocks']['feet']['Name'] == 'minecraft:air' for r in rows), rows)
    with ZipFile(MAPPED) as archive:
        native = source_ranges(archive, {
            MC + 'world/entity/animal/Animal.java': [(103, 109)],
            MC + 'world/entity/SpawnPlacements.java': [(161, 184)],
            MC + 'world/level/NaturalSpawner.java': [(208, 222), (244, 249), (284, 304)],
        })
    with ZipFile(BASE_DATA) as vanilla:
        tags = {}
        for name in ('leaves', 'logs'):
            check = f'data/minecraft/tags/blocks/{name}.json'
            raw = vanilla.read(check)
            tags[name] = {'member': check, 'sha256': sha256(raw).hexdigest(), 'raw_data': json.loads(raw)}
    result = {
        'stage': 'STATIC_FOREST_BIRD_PLACEMENT_COMPARISON_NO_NEW_REFERENCE_CREDIT',
        'date_asia_shanghai': '2026-12-03',
        'fixed_alex_sources': read_alex_sources(SOURCES, ()),
        'fixed_native_sources': {'archive': files[MAPPED], 'ranges': native},
        'fixed_vanilla_tag_inputs': {'archive': files[BASE_DATA], 'root_tags': tags},
        'dynasty_crosswalk': binding(CROSSWALK), 'same_three_forest_column_points': rows,
        'overlap_with_existing_shared_leaf_placement_review': binding(EXISTING),
        'findings': [
            'Blue Jay registers CREATURE and uses shared am_leaves placement. The helper permits either '
            'native ground support or a leaves tag, with both foot and head cells passing the native '
            'empty-space checks. The separate type predicate reads raw brightness >8, and the configured '
            'entity instance rolls after type selection. Its obstruction gate additionally requires '
            'no collision, no liquid and leaves, logs or grass immediately below.',
            'The two free-air Jingwei points fail the reference requirement for support in a standard '
            'tag configuration. The lower stored point has stone rather than the ordinary leaves, logs '
            'or grass required by the Blue Jay instance. The old brightness field records a different '
            'call and is not a direct Blue Jay predicate result. The comparison leaves actual '
            'native category gates and entity draws unobserved.',
            'The shared placement helper also backs capuchin and sugar glider. Count it as supporting '
            'context once with the existing review. These source checks do not resolve the six missing '
            'Dynasty native births.',
        ],
        'births': '24/30', 'same_uuid_material_pickup': '9/10', 'credits_added': 0, 'game_or_java_started': False,
    }
    rendered = json.dumps(result, ensure_ascii=False, indent=2) + '\n'
    if args.verify:
        checked(OUTPUT.read_text() == rendered, OUTPUT)
    else:
        with OUTPUT.open('x') as stream:
            stream.write(rendered)
    print('verified fixed forest-bird placement gates and the three saved Jingwei positions')


if __name__ == '__main__':
    main()
