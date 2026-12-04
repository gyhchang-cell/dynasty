"""Bind Jingwei's extra coastal pools to actual historical coastal observations."""

import argparse
from collections import Counter, defaultdict
from hashlib import sha256
import json
import re
from zipfile import ZipFile

from general_ecology_desert_caravan_swindler_boundary_20261203 import packed_members
from general_ecology_desert_creature_window_witness_20261204 import OUTPUT as ORDINARY_WITNESS
from general_ecology_gap_audit_20261129 import AUDIT, MAPPED, ROOT, binding, checked, ranges
from general_ecology_runtime04_release_habitat_branches_20261202 import OUTPUT as HABITAT
from general_ecology_runtime04_six_candidate_trace_20261202 import OLD, raw_rows
from general_ecology_saved_origin_join_20261202 import ACCEPTANCE
from general_fixed_ecology_references_20261129 import ARCHIVE_DIGESTS, BASE_DATA, MC, source_ranges
from general_oil_player_stat_continuity_20261203 import load


OUTPUT = AUDIT / 'general-ecology-jingwei-bird-coastal-pool-and-raw-observer-boundary-20261204.json'
BEACHES = ('minecraft:beach', 'minecraft:snowy_beach', 'minecraft:stony_shore')
TYPE = 'jingwei_bird'


def registry():
    reads = []
    for name in ('normal-run1-observations.json', 'normal-run2-observations.json'):
        path = ACCEPTANCE / name
        rows = load(path)['observations']
        i, target = next((i, r) for i, r in enumerate(rows) if r.get('id') == TYPE)
        entries = [r for r in target['biomes'] if r['biome'] in BEACHES]
        checked(target['kind'] == 'registered_species' and target['category'] == 'creature'
                and [r['biome'] for r in entries] == list(BEACHES)
                and all(r['native_spawn_entries'] == [{'weight': 1, 'min': 1, 'max': 1}] for r in entries), target)
        scene_positions = [i for i, r in enumerate(rows)
                           if r['kind'] == 'normal_world_position' and r.get('biome') in BEACHES]
        checked(not scene_positions, scene_positions)
        reads.append({'archive': binding(path), 'registry_row_index': i, 'category': target['category'],
                      'three_coastal_entries': entries, 'coastal_direct_sample_rows': scene_positions})
    tag = f'data/dynasty/tags/worldgen/biome/secondary/{TYPE}.json'
    injection = f'data/dynasty/forge/biome_modifier/secondary_{TYPE}.json'
    jar = packed_members({tag, injection})
    checked(set(BEACHES) <= set(jar['members'][tag]['value']['values']), jar)
    fixed = binding(BASE_DATA)
    checked(fixed['sha256'] == ARCHIVE_DIGESTS[BASE_DATA], BASE_DATA)
    native = {}
    with ZipFile(BASE_DATA) as archive:
        for biome in BEACHES:
            key = 'data/minecraft/worldgen/biome/' + biome.split(':', 1)[1] + '.json'
            raw = archive.read(key)
            native[biome] = {'member': key, 'sha256': sha256(raw).hexdigest(),
                             'creature_rows': json.loads(raw)['spawners']['creature']}
    checked(native['minecraft:beach']['creature_rows'] ==
            [{'type': 'minecraft:turtle', 'maxCount': 5, 'minCount': 2, 'weight': 5}]
            and all(not native[b]['creature_rows'] for b in BEACHES[1:]), native)
    return {'released_dynasty_jar': jar, 'native_vanilla_baseline': {'archive': fixed, 'entries': native},
            'two_original_registry_diagnostics': reads, 'released_placement_consumer_analysis': binding(HABITAT)}


def observed_categories(known):
    archive = binding(MAPPED)
    checked(archive['sha256'] == ARCHIVE_DIGESTS[MAPPED], MAPPED)
    lookup = load(ORDINARY_WITNESS)['witness_type_categories']
    ids = {}
    with ZipFile(MAPPED) as sources:
        member = MC + 'world/entity/EntityType.java'
        lines = sources.read(member).decode().splitlines()
        targets = []
        for id in sorted(known):
            namespace, name = id.split(':', 1)
            if namespace == 'minecraft':
                index, = [i for i, line in enumerate(lines, 1) if f'register("{name}",' in line]
                ids[id] = re.search(r'MobCategory\.(\w+)', lines[index - 1])[1]
                targets.append((index, index))
            else:
                ids[id] = lookup[id]
        material = source_ranges(sources, {member: sorted(targets)})
    checked('CREATURE' not in ids.values(), ids)
    return {'types': ids, 'mapped_source': archive, 'vanilla_registrations': material,
            'earlier_pinned_dynasty_registration_receipt': binding(ORDINARY_WITNESS)}


def build():
    tag_counts, by_species, slices = defaultdict(Counter), defaultdict(Counter), []
    first, last = {}, {}
    zone, raw_zone = None, None
    for row, anchor in raw_rows(OLD, {'start', 'positive_native_position', 'observation_teleport_fixture',
                                     'confirmed_natural_spawn', 'native_biome_locate'}):
        kind = row['kind']
        if kind == 'start':
            slices.append({'process_start': row['game_tick'], 'raw': anchor, 'forest_direct_pos': []})
            zone, raw_zone = None, None
        elif kind == 'native_biome_locate':
            checked(row['biome'] not in ('beach', 'snowy_beach', 'stony_shore'), row)
        elif kind == 'observation_teleport_fixture':
            reason = row['reason']
            for prefix in ('natural_spawn_observation_zone_', 'explicit_zone_'):
                if reason.startswith(prefix):
                    zone = reason.removeprefix(prefix)
                    checked(zone not in ('beach', 'snowy_beach', 'stony_shore'), row)
                    raw_zone = {'row': row, 'raw': anchor}
        elif kind == 'positive_native_position' and row['species'] == TYPE:
            checked(row['zone'] == 'forest' and row['biome'] == 'minecraft:forest', row)
            slices[-1]['forest_direct_pos'].append({'row': row, 'raw': anchor})
        elif kind == 'confirmed_natural_spawn':
            checked(row['species'] != f'dynasty:{TYPE}', row)
            if row['biome'] in BEACHES:
                checked(row['loaded_from_disk'] is False and zone is not None, row)
                biome = row['biome']
                tag_counts[biome][zone] += 1
                by_species[biome][row['species']] += 1
                witness = {'row': row, 'raw': anchor, 'preceding_named_observer_zone': raw_zone}
                first.setdefault(biome, witness)
                last[biome] = witness
    checked(len(slices) == 8 and all(len(s['forest_direct_pos']) == 3 for s in slices), slices)
    checked([sum(by_species[b].values()) for b in BEACHES] == [683, 0, 105], by_species)
    classification = observed_categories(set.union(*(set(row) for row in by_species.values())))
    per_coast = {}
    for biome in BEACHES:
        category = Counter()
        for id, n in by_species[biome].items():
            category[classification['types'][id]] += n
        per_coast[biome] = {'after_most_recent_zone_teleport_marker': tag_counts[biome],
                            'joined_categories': category, 'joined_species': by_species[biome],
                            'first_raw_join': first.get(biome), 'final_raw_join': last.get(biome)}
    observer = ROOT / 'tools/cod4/ecology-acceptance/src/EcologyLiveAcceptance.java'
    manifest = OLD.with_name('phase8-inputs-before.json')
    obs = binding(observer)
    checked(load(manifest)[obs['path']] == obs['sha256'], observer)
    return {
        'stage': 'jingwei_alternate_coastal_registry_vs_incidental_native_coverage',
        'registry_check': registry(), 'archive': binding(OLD),
        'old_process_forest_positive_direct_probes': slices,
        'coastal_native_join_scope': per_coast, 'entity_registration_checks': classification,
        'observer_reference': {'file': obs, 'manifest': binding(manifest),
                               'spans': ranges(observer.read_bytes(), [(51, 61), (63, 76), (79, 93)])},
        'findings': [
            'The archived native registries and the pinned release tag both include three coastal '
            'biomes as weight-one CREATURE entries for Jingwei. The vanilla beach has a turtle '
            'competitor in its base table, and the vanilla snowy beach and stony shore have empty '
            'base CREATURE lists. An empty base slot does not mean the actual modded pool is empty.',
            'There were 683 beach, 105 stony-shore and zero snowy-beach raw joins. These are distinct '
            'non-CREATURE activities without a named coastal target route. The last named marker '
            'is source context only and may precede later unlogged player movement.',
            'All 24 direct positives belong to the forest. Neither registry diagnostic recorded '
            'a coastal direct position. The old coast provides no direct Jingwei admission, '
            'draw or rejection and does not close the missing birth.',
        ],
        'formal_or_native_credit_added': 0, 'game_or_java_started': False,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--verify', action='store_true')
    args = parser.parse_args()
    content = json.dumps(build(), indent=2, ensure_ascii=False) + '\n'
    if args.verify:
        checked(OUTPUT.read_text() == content, OUTPUT)
    else:
        with OUTPUT.open('x', encoding='utf-8') as stream:
            stream.write(content)
    print(OUTPUT.relative_to(ROOT))


if __name__ == '__main__':
    main()
