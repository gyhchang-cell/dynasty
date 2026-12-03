"""Check whether the saved structures at the six candidate habitats replace the CREATURE table."""

import argparse
from collections import Counter
from hashlib import sha256
import importlib.util
import io
import json
from zipfile import ZipFile

from general_ecology_gap_audit_20261129 import AUDIT, MAPPED, ROOT, binding, checked
from general_ecology_runtime04_registry_and_tags_20261202 import OUTPUT as REGISTRY
from general_ecology_runtime04_six_candidate_trace_20261202 import Archive, OUTPUT as CROSSWALK
from general_ecology_saved_origin_join_20261202 import NBT_READER, PRIVATE, WORK
from general_fixed_ecology_references_20261129 import ARCHIVE_DIGESTS, BASE_DATA, FORGE_UNIVERSAL, FORGE, MC, source_ranges
from general_oil_player_stat_continuity_20261203 import load


OUTPUT = AUDIT / 'general-ecology-runtime04-structure-spawn-table-at-six-habitats-20261203.json'
ORIGINAL = WORK / 'static-handoff-20261024/world'
EXPECTED = {'dynasty:post_house', 'dynasty:ruined_battlefield', 'minecraft:mineshaft'}


def structure_member(structure):
    ns, path = structure.split(':', 1)
    return f'data/{ns}/worldgen/structure/{path}.json'


def at_candidate_chunks():
    parser = importlib.util.spec_from_file_location('structure_table_nbt', NBT_READER)
    nbt = importlib.util.module_from_spec(parser)
    parser.loader.exec_module(nbt)
    before = Archive(ORIGINAL, nbt.Nbt)
    after = Archive(PRIVATE, nbt.Nbt)
    checked(ORIGINAL.resolve() == ORIGINAL and PRIVATE.resolve() == PRIVATE, 'archive path changed')
    data = load(CROSSWALK)
    chunks, points = {}, {}
    for name, group in sorted(data['per_species'].items()):
        checked(group['category'] == 'CREATURE', name)
        points[name] = []
        for witness in group['three_distinct_old_direct_candidate_positions']:
            x, y, z = witness['position']
            key = x // 16, z // 16
            address = f'{key[0]},{key[1]}'
            if address not in chunks:
                original, origin_packet = before.open(key)
                later, final_packet = after.open(key)
                checked(original['structures'] == later['structures'], key)
                saved = data['terrain_chunks'][address]
                checked(origin_packet['body_sha256'] == saved['before_packet']['body_sha256']
                        and final_packet['body_sha256'] == saved['after_packet']['body_sha256'], key)
                refs = later['structures']['References']
                chunks[address] = {'original_chunk': origin_packet, 'later_chunk': final_packet,
                                   'reference_arrays': refs, 'structure_ids': sorted(refs)}
            points[name].append({'point_xyz': [x, y, z], 'chunk': address,
                                 'referenced_structures': chunks[address]['structure_ids']})
    by_id = {value for chunk in chunks.values() for value in chunk['structure_ids']}
    checked(by_id == EXPECTED and len(chunks) == 5 and sum(map(len, points.values())) == 18, by_id)
    return {'bound_crosswalk': binding(CROSSWALK), 'exact_saved_chunks': chunks, 'positions_by_species': points}


def scan(archive, lineage, targets, matches, state):
    for member in sorted(archive.namelist()):
        if member.lower().endswith('.jar'):
            state['nested_archives'] += 1
            with ZipFile(io.BytesIO(archive.read(member))) as nested:
                scan(nested, (*lineage, member), targets, matches, state)
        elif member in targets or (member.startswith('data/') and '/forge/structure_modifier/' in member
                                   and member.endswith('.json')):
            raw = archive.read(member)
            value = json.loads(raw)
            matches.setdefault(member, []).append({
                'lineage': lineage, 'member': member, 'member_sha256': sha256(raw).hexdigest(),
                'value': value,
            })


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--verify', action='store_true')
    args = parser.parse_args()
    registry = load(REGISTRY)
    pins = registry['exact_outer_private_jars']
    checked(registry['world_datapacks_in_launch_manifest'] == 0 and len(pins) == 86, REGISTRY)
    mapped_inputs = {file: binding(file) for file in (MAPPED, BASE_DATA, FORGE_UNIVERSAL)}
    checked(all(bound['sha256'] == ARCHIVE_DIGESTS[file] for file, bound in mapped_inputs.items()), mapped_inputs)
    target = {structure_member(id_) for id_ in EXPECTED}
    matches, state = {}, Counter()
    for pin in [*pins, mapped_inputs[BASE_DATA], mapped_inputs[FORGE_UNIVERSAL]]:
        path = ROOT / pin['path']
        checked(path.resolve() == path and binding(path) == pin, path)
        with ZipFile(path) as archive:
            scan(archive, (path.name,), target, matches, state)
    checked(set(matches) == target and state['nested_archives'] == 54, matches)
    checked(all(len(found) == 1 and found[0]['value']['spawn_overrides'] == {}
                for found in matches.values()), matches)
    with ZipFile(MAPPED) as archive:
        native = source_ranges(archive, {
            MC + 'world/level/StructureManager.java': [(151, 154)],
            MC + 'world/level/chunk/ChunkGenerator.java': [(392, 418)],
            MC + 'world/level/levelgen/structure/Structure.java': [(45, 70)],
            MC + 'world/level/NaturalSpawner.java': [(252, 272)],
            FORGE + 'common/world/StructureModifier.java': [(8, 45)],
        })
    result = {
        'stage': 'RUNTIME04_EXACT_STORED_STRUCTURE_REFERENCE_NO_CREATURE_TABLE_OVERRIDE_IN_PINNED_DATA',
        'date_asia_shanghai': '2026-12-03', 'pack_inventory': binding(REGISTRY),
        'outer_mod_archives_checked': len(pins), 'nested_archive_entries_checked': state['nested_archives'],
        'base_vanilla': mapped_inputs[BASE_DATA], 'forge_universal': mapped_inputs[FORGE_UNIVERSAL],
        'saved_reference_map': at_candidate_chunks(), 'structure_resource_payloads': matches,
        'structure_modifier_json_slots_in_scanned_archives': 0,
        'native_source': {'archive': mapped_inputs[MAPPED], 'ranges': native},
        'findings': [
            'Native ChunkGenerator consults structure references from the exact candidate chunk. A matching '
            'category and valid saved structure or piece bounds can replace the biome table even when the '
            'biome accepts a species. Native Forge then applies the separate PotentialSpawns event. The '
            'Nether fortress fast path requires MONSTER and cannot serve as the six-species CREATURE selector.',
            'The 18 points span five distinct saved chunks. Their pre-copy and later reference fields agree. '
            'All declarations found for the three referenced structures have an empty spawn_overrides map. '
            'The scanned exact outer and nested jar sources do not contain a structure modifier JSON entry '
            'and the private manifest has no world datapacks.',
            'These stored reference and data checks give no static structure-table replacement at the '
            '18 locations, including the post house and ruined battlefield whose encounter predicates '
            'do inspect structure proximity. Runtime modifications, other coordinates and actual '
            'weighted draws remain outside this offline evidence.',
        ],
        'births': '24/30', 'same_uuid_material_pickup': '9/10', 'credits_added': 0, 'game_or_java_started': False,
    }
    rendered = json.dumps(result, ensure_ascii=False, indent=2) + '\n'
    if args.verify:
        checked(OUTPUT.read_text() == rendered, OUTPUT)
    else:
        with OUTPUT.open('x') as stream:
            stream.write(rendered)
    print('verified stored candidate structure references and three exact structure resource definitions')


if __name__ == '__main__':
    main()
