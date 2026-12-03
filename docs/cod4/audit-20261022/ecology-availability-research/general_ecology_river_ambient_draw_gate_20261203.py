"""Review the native river-only WATER_AMBIENT gate before candidate selection."""

import argparse
import json
from zipfile import ZipFile

from general_ecology_cold_ocean_creature_selection_20261203 import OUTPUT as OCEAN
from general_ecology_gap_audit_20261129 import AUDIT, MAPPED, binding, checked
from general_ecology_private_jar_birth_inputs_20261202 import LAUNCH
from general_ecology_runtime04_registry_and_tags_20261202 import OUTPUT as REGISTRY, declarations, tag_sources
from general_ecology_runtime04_surface_water_controls_20261202 import OUTPUT as WATER_CONTROL
from general_fixed_ecology_references_20261129 import ARCHIVE_DIGESTS, BASE_DATA, LEDGER, MC, source_ranges
from general_oil_player_stat_continuity_20261203 import load


OUTPUT = AUDIT / 'general-ecology-river-ambient-predraw-gate-candidate-20261203.json'
ROOT_TAG = '#minecraft:reduce_water_ambient_spawns'
RIVERS = {'minecraft:river', 'minecraft:frozen_river'}
BIOMES = ('river', 'frozen_river', 'cold_ocean', 'deep_cold_ocean', 'warm_ocean')
COMPARATORS = {
    'EA-0007': 'The accepted mechanism binds a named type to biome, dimension, substrate and structure. '
               'The river branch returns empty before it resolves any weighted type.',
    'EA-0039': 'The accepted scope is rebuilt category budgets, point charges and post-request accounting. '
               'The same full NaturalSpawner source carries this line, but the bounded semantic credit '
               'concerns a different trigger and no population count is required by the river branch.',
    'EA-0087': 'School phenotype is carried by the first instantiated tropical fish. This branch can end '
               'an inner group before any attempt selects a type or creates an entity.',
    'EA-0090': 'Guardian exposure/roll is checked after a Guardian entry has been selected and geometry has '
               'admitted the attempt. River suppression acts at the requested category before selection.',
    'EA-0096': 'Initial passive creature generation draws inside a chunk-seeded decoration loop. This '
               'short circuit acts on live WATER_AMBIENT rolls and is not creature_spawn_probability.',
}


def fixed_inputs():
    launch = load(LAUNCH)
    packs = load(REGISTRY)
    checked(packs['world_datapacks_in_launch_manifest'] == 0, REGISTRY)
    data, outer, embedded = declarations(launch)
    checked(outer == packs['exact_outer_private_jars'] and len(embedded) == 54, REGISTRY)
    tags = {}
    checked(tag_sources(data, ROOT_TAG, tags) == RIVERS, tags)
    checked({r['source']['sha256'] for r in tags.values()} == {ARCHIVE_DIGESTS[BASE_DATA]}, tags)
    rows = {}
    for name in BIOMES:
        member = f'data/minecraft/worldgen/biome/{name}.json'
        declared, = data[member]
        relevant = {key: declared['value']['spawners'][key] for key in ('water_ambient', 'water_creature', 'creature')}
        checked(relevant['water_ambient'] and not relevant['creature'], relevant)
        rows['minecraft:' + name] = {'member': member, 'member_sha256': declared['sha256'], 'category_rows': relevant}
    for biome in RIVERS:
        river = rows[biome]['category_rows']
        checked(river['water_ambient'] == [{'type': 'minecraft:salmon', 'weight': 5, 'minCount': 1, 'maxCount': 5}]
                and river['water_creature'] == [{'type': 'minecraft:squid', 'weight': 2, 'minCount': 1,
                                                 'maxCount': 4}], river)
    archive = binding(MAPPED)
    checked(archive['sha256'] == ARCHIVE_DIGESTS[MAPPED], archive)
    with ZipFile(MAPPED) as source:
        native = source_ranges(source, {
            MC + 'world/level/NaturalSpawner.java': [(139, 168), (208, 225), (252, 264)],
            MC + 'tags/BiomeTags.java': [(70, 72)],
            MC + 'data/tags/BiomeTagsProvider.java': [(82, 88)],
            MC + 'world/entity/EntityType.java': [(184, 184), (249, 249), (264, 264)],
            MC + 'world/entity/MobCategory.java': [(8, 15)],
        })
    return {'pack_inventory': binding(REGISTRY), 'pinned_source_archive': archive, 'sources': native,
            'resolved_tag_resources': tags, 'resolved_gate_biome_ids': sorted(RIVERS), 'vanilla_tables': rows}


def actual_context():
    water = load(WATER_CONTROL)
    counts = water['native_verified_other_category_controls']
    checked(counts == {'minecraft:squid': 14, 'minecraft:salmon': 12}, WATER_CONTROL)
    first = {}
    for entry in water['same_private_runtime_control_records']:
        first.setdefault(entry['species'], entry)
    checked({entry['fixed_native_category'] for entry in first.values()} == {'WATER_CREATURE', 'WATER_AMBIENT'}, first)
    checked('snail_maiden' in load(OCEAN)['sealed_type_and_modifier_bindings']['secondary_spec_initializers'], OCEAN)
    return {'bound_river_positive_controls': binding(WATER_CONTROL), 'counts_reused': counts,
            'sample_raw_anchors_per_species': first, 'bound_cold_ocean_comparison': binding(OCEAN)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--verify', action='store_true')
    args = parser.parse_args()
    ledger = load(LEDGER)
    formal = {row['id']: {'semantic_key': row['semantic_key'], 'scope_read': COMPARATORS[row['id']]}
              for row in ledger['accepted'] if row['id'] in COMPARATORS}
    checked(formal.keys() == COMPARATORS.keys(), formal)
    receipt = {
        'stage': 'AUTHOR_CANDIDATE_RIVER_WATER_AMBIENT_GATE_BEFORE_DRAW', 'date_asia_shanghai': '2026-12-03',
        'fixed_tag_category_selection': fixed_inputs(), 'archived_river_and_ocean_scope': actual_context(),
        'dedup': {'ledger': binding(LEDGER), 'formal_count': ledger['independently_accepted'],
                  'accepted_semantic_boundaries': formal},
        'mechanism': 'An eligible WATER_AMBIENT attempt at a tagged river coordinate reads a random float '
                     'before retrieving any potential list. Values below 0.98F return an empty option; '
                     'the caller ends the current inner cohort. With an entry already chosen, later positions '
                     'for that cohort recheck current list membership without invoking this draw gate again. '
                     'The outer loop can independently enter another cohort.',
        'fit_to_six': 'The private pack inputs declare only river and frozen river for the tag. Fixed cold '
                      'ocean data lack that tag. Salmon is WATER_AMBIENT and squid is WATER_CREATURE. '
                      'The missing Snail Maiden uses CREATURE at both its river and cold ocean habitats. '
                      'The archived river positives establish surface-water native admission in those '
                      'other categories; no raw gate random value, no failed roll count or live pack '
                      'candidate table is retained. Do not assign missing cold ocean births to this path.',
        'proposal_boundary': 'At most one category-by-biome draw short-circuit candidate. The base tag, '
                             'positive examples and distinct caller stages are supporting parts.',
        'native_births': '24/30', 'same_uuid_pickups': '9/10', 'formal_credit_added': 0,
        'native_credit_added': 0, 'game_or_java_starts': 0,
    }
    rendered = json.dumps(receipt, ensure_ascii=False, indent=2) + '\n'
    if args.verify:
        checked(OUTPUT.read_text() == rendered, OUTPUT)
    else:
        with OUTPUT.open('x', encoding='utf-8') as handle:
            handle.write(rendered)
    print('verified the two tagged river biomes and the WATER_AMBIENT-only pre-draw branch')


if __name__ == '__main__':
    main()
