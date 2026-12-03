"""Check which native birth categories the archived desert windows actually witnessed."""

import argparse
from collections import Counter
from hashlib import sha256
import json
import re
from zipfile import ZipFile

from general_ecology_gap_audit_20261129 import AUDIT, MAPPED, ROOT, binding, checked
from general_ecology_private_jar_birth_inputs_20261202 import JAR_RELATIVE, LAUNCH, PRIVATE
from general_ecology_ruin_and_caravan_activity_20261203 import OUTPUT as COVERAGE
from general_ecology_runtime04_join_veto_boundaries_20261202 import inspect
from general_ecology_runtime04_six_candidate_trace_20261202 import OLD, raw_rows
from general_ecology_saved_origin_join_20261202 import ACCEPTANCE
from general_fixed_ecology_references_20261129 import ARCHIVE_DIGESTS, BASE_DATA, MC, source_ranges
from general_oil_player_stat_continuity_20261203 import load


OUTPUT = AUDIT / 'general-ecology-swindler-desert-native-category-witness-20261204.json'
TARGETS = {'famished_refugee', 'swindler', 'night_watchman'}


def categories(windows):
    ids = set.union(*(set(row['by_species']) for row in windows))
    fixed = binding(MAPPED)
    checked(fixed['sha256'] == ARCHIVE_DIGESTS[MAPPED], MAPPED)
    java_type = MC + 'world/entity/EntityType.java'
    decoded = {}
    with ZipFile(MAPPED) as arc:
        lines = arc.read(java_type).decode().splitlines()
        native_entity_rows = []
        for name in sorted(ids | {'minecraft:rabbit'}):
            prefix, path = name.split(':')
            if prefix != 'minecraft':
                continue
            needle = f'register("{path}",'
            match, = ((i, row) for i, row in enumerate(lines, 1) if needle in row)
            i, row = match
            decoded[name] = re.search(r'MobCategory\.(\w+)', row)[1]
            native_entity_rows.append((i, i))
        source = source_ranges(arc, {
            java_type: sorted(native_entity_rows),
            MC + 'server/level/ServerChunkCache.java': [(329, 358)],
            MC + 'world/level/NaturalSpawner.java': [(103, 110)],
            MC + 'world/entity/MobCategory.java': [(7, 14), (25, 30), (45, 51)],
            MC + 'data/worldgen/BiomeDefaultFeatures.java': [(446, 451)],
        })
    native = binding(BASE_DATA)
    checked(native['sha256'] == ARCHIVE_DIGESTS[BASE_DATA], BASE_DATA)
    path = 'data/minecraft/worldgen/biome/desert.json'
    with ZipFile(BASE_DATA) as arc:
        raw = arc.read(path)
        base = json.loads(raw)['spawners']['creature']
    checked(base == [{'type': 'minecraft:rabbit', 'maxCount': 3, 'minCount': 2, 'weight': 4}], base)
    snapshots = []
    for name in ('normal-run1-observations.json', 'normal-run2-observations.json'):
        proof = ACCEPTANCE / name
        snapshot_rows = [(i, r) for i, r in enumerate(load(proof)['observations']) if r['kind'] == 'registered_species']
        targets = {}
        for i, row in snapshot_rows:
            id = row['id']
            if id in TARGETS:
                biome, = (r for r in row['biomes'] if r['biome'] == 'minecraft:desert')
                checked(row['category'] == 'creature' and biome['native_spawn_entries'] ==
                        [{'weight': 1, 'min': 1, 'max': 1}], row)
                targets[id] = {'row_index': i, 'category': row['category'], 'desert': biome}
            if (key := f'dynasty:{id}') in ids:
                checked(decoded.setdefault(key, row['category'].upper()) == row['category'].upper(), row)
        checked(set(targets) == TARGETS, proof)
        snapshots.append({'file': binding(proof), 'three_named_desert_creature_entries': targets})
    jar = PRIVATE / JAR_RELATIVE
    private = binding(jar)
    checked(private['sha256'] == load(LAUNCH)['final_private_files_sha256'][JAR_RELATIVE], jar)
    bindings = []
    with ZipFile(jar) as arc:
        owner = 'com/dynasty/entity/DynastyEntities'
        for suffix, pc, name in ((4, 25, 'assassin'), (5, 25, 'archer'), (6, 23, 'royal_guard')):
            bindings.append(inspect(arc, owner, f'lambda$static${suffix}', (8,), {5: 'MONSTER', pc: name}))
            decoded[f'dynasty:{name}'] = 'MONSTER'
    checked(set(decoded) == ids | {'minecraft:rabbit'}, decoded)
    return decoded, {'minecraft_source': {'archive': fixed, 'sections': source},
                     'vanilla_desert_baseline': {'archive': native, 'member': path,
                                                 'member_sha256': sha256(raw).hexdigest(), 'rows': base},
                     'separately_captured_secondary_registries': snapshots,
                     'later_private_pack_ordinary_dynasty_entity_types': {'jar': private, 'methods': bindings}}


def build():
    coverage = load(COVERAGE)['swindler_desert_history']
    old = binding(OLD)
    checked(coverage['raw_archive'] == old, OLD)
    windows = coverage['windows']
    decoded, sources = categories(windows)
    checked(decoded['minecraft:rabbit'] == 'CREATURE', decoded)
    result = []
    for window in windows:
        counts = Counter()
        for species, observed in window['by_species'].items():
            counts[decoded[species]] += observed
        start, end = (window[k] for k in ('start_inclusive', 'end_exclusive'))
        ticks = sorted(range(((start + 399) // 400) * 400, end, 400))
        checked(counts['CREATURE'] == 0, counts)
        result.append({'start': start, 'end_exclusive': end, 'vanilla_nominal_period_ticks': ticks,
                       'desert_join_counts_by_type_category': counts, 'logged_during_nominal_ticks': []})
    tick_map = {tick: row for row in result for tick in row['vanilla_nominal_period_ticks']}
    for row, raw in raw_rows(OLD, {'confirmed_natural_spawn'}):
        if window := tick_map.get(row['game_tick']):
            window['logged_during_nominal_ticks'].append({'row': row, 'raw': raw})
    checked(len(tick_map) == 26 and all(not row['logged_during_nominal_ticks'] for row in result), result)
    totals = Counter()
    for row in result:
        totals.update(row['desert_join_counts_by_type_category'])
    checked(sum(totals.values()) == 628 and totals['CREATURE'] == 0, totals)
    return {'stage': 'native_desert_control_log_has_no_creature_category_positive',
            'raw_archive': old, 'existing_window_receipt': binding(COVERAGE),
            'registry_sources': sources, 'witness_type_categories': decoded,
            'four_reconciled_windows': result, 'totals': totals,
            'interpretation': 'The desert archive demonstrates other native category activity. It '
                              'contains no witnessed CREATURE join in the four named windows, '
                              'including no rabbit. The 26 ticks are a conditional clock alignment '
                              'from fixed source, without a logged private category call. Neither an '
                              'unattempted category nor a failed named draw can be inferred.',
            'native_or_formal_credit_added': 0, 'game_or_java_started': False}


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
