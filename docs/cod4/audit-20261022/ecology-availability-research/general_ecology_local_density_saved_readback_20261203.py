"""Compare the compiled post-habitat density guard with retained entity data around the six sites."""

import argparse
import importlib.util
import json
from math import floor
import re
from zipfile import ZipFile

from general_ecology_gap_audit_20261129 import AUDIT, MAPPED, ROOT, binding, checked, ranges
from general_ecology_private_jar_birth_inputs_20261202 import OUTPUT as RELEASE
from general_ecology_runtime04_release_habitat_branches_20261202 import HOOKS, switch_decoder
from general_ecology_runtime04_observer_and_pool_20261202 import released_methods
from general_ecology_runtime04_six_candidate_trace_20261202 import OUTPUT as CROSSWALK
from general_ecology_saved_origin_join_20261202 import NBT_READER, PRIVATE, WORK, base_actors, region_records, uid
from general_fixed_ecology_references_20261129 import ARCHIVE_DIGESTS, FORGE, MC, source_ranges
from general_oil_player_stat_continuity_20261203 import MANIFEST, load


OUTPUT = AUDIT / 'general-ecology-local-density-guard-saved-readback-20261203.json'
ORIGIN = WORK / 'static-handoff-20261024/world'
SPEC = 'src/main/java/com/dynasty/expansion/SecondaryMobs.java'
FROZEN = MANIFEST.parent / 'frozen-source-sha256.json'
BOUNDS = 32


def fixed_inputs():
    jar_pin = load(RELEASE)['exact_private_jar']
    jar = ROOT / jar_pin['path']
    checked(binding(jar) == jar_pin, jar)
    decode = switch_decoder()
    path = ROOT / SPEC
    raw = path.read_bytes()
    pin = binding(path)
    checked(pin['sha256'] == load(FROZEN)[SPEC], path)
    shape = {}
    for name, w, h in re.findall(r'new Spec\("([a-z_]+)","[a-z]+",[^,]+,[^,]+,[^,]+,[^,]+,'
                                 r'([0-9.]+)F,([0-9.]+)F,', raw.decode()):
        shape[f'dynasty:{name}'] = (float(w), float(h))
    checked(len(shape) == 31 and 'dynasty:shrimp_soldier' in shape, shape)
    with ZipFile(jar) as zip_:
        methods = released_methods(zip_, decode, HOOKS, {
            'eligible': (1060, 1063, 1068, 1071, 1074, 1077, 1082, 1089, 1094, 1096, 1107,
                         1112, 1117, 1122, 1126, 1129, 1133),
            'lambda$eligible$2': None, 'lambda$eligible$3': None,
        })
        compiled_ids = decode(zip_.read('com/dynasty/expansion/SecondaryMobs.class'), {'<clinit>'})
    literal_values = {v['resolved'] for row in compiled_ids['selected_methods'] for v in row['instructions']
                      if v['opcode'].startswith('ldc') and isinstance(v.get('resolved'), str)}
    checked(all(key.split(':')[1] in literal_values for key in shape), literal_values)
    compiled_check = {row['pc']: row for method in methods['methods'] if method['method'] == 'eligible'
                      for row in method['selected_instructions']}
    checked(compiled_check[1071]['resolved'] == '4040000000000000'
            and compiled_check[1094]['bytes'] == '1014' and compiled_check[1096]['opcode'] == 'if_icmpge'
            and compiled_check[1122]['resolved'] == '0000000000000003'
            and compiled_check[1126]['opcode'] == 'ifge', compiled_check)
    return shape, {'exact_jar': jar_pin, 'guard_methods': methods, 'type_source': pin,
                   'type_ranges': ranges(raw, [(16, 62)])}


def query_boxes(points, active_actors, sizes):
    result = {}
    for species, cases in points.items():
        records = []
        for case in cases:
            x, y, z = case['position']
            lower = [i - BOUNDS for i in (x, y, z)]
            upper = [i + 1 + BOUNDS for i in (x, y, z)]
            candidates = []
            for entry in active_actors:
                w, h = sizes[entry['id']]
                fx, fy, fz = entry['pos']
                small = fx - w / 2, fy, fz - w / 2
                big = fx + w / 2, fy + h, fz + w / 2
                normal = all(lo < top and hi > bottom for lo, hi, bottom, top
                             in zip(lower, upper, small, big, strict=True))
                loose = all(lo - 3 <= center <= hi + 3
                            for lo, hi, center in zip(lower, upper, entry['pos'], strict=True))
                if normal or loose:
                    candidates.append({**entry, 'aabb_using_registered_dimensions_intersects': normal})
            counts = [row for row in candidates if row['saved_live_health'] and not row['summoned_uuid_present']]
            exact = [row for row in counts if row['aabb_using_registered_dimensions_intersects']]
            same = [row for row in exact if row['id'] == 'dynasty:' + species]
            records.append({
                'position': case['position'], 'offline_query_box': lower + upper,
                'qualifying_saved_actors_with_registered_box': len(exact),
                'nearby_qualifying_saved_actors_even_with_extra_three_blocks': len(counts),
                'same_target_species_saved_actor_count': len(same),
                'recorded_entities': candidates,
            })
        result[species] = records
    return result


def from_snapshot(world, reader, points, sizes, manifest):
    records, entities = [], []
    touched_sections = set()
    for path in sorted((world / 'entities').glob('r.*.*.mca')):
        checked(path.resolve() == path, path)
        pinned, chunks = region_records(path, world, reader)
        if manifest is not None:
            checked(pinned['sha256'] == manifest[str(path.relative_to(world))], path)
        records.append(pinned)
        for section, content in chunks:
            touched_sections.add(tuple(section['chunk']))
            for address, entity in base_actors(content):
                if entity['id'] not in sizes:
                    continue
                stored = entity.get('ForgeData', {}).get('cod4Summoner')
                is_summoned = isinstance(stored, list) and len(stored) == 4
                entities.append({
                    'id': entity['id'], 'uuid': uid(entity['UUID']), 'pos': entity['Pos'],
                    'stored_forge_spawn_reason': entity.get('forge:spawn_type'),
                    'saved_health': entity['Health'], 'saved_live_health': entity['Health'] > 0,
                    'summoned_uuid_present': is_summoned, 'actor_indices': address, 'entity_packet': section,
                })
    rows = query_boxes(points, entities, sizes)
    for species, observations in rows.items():
        for row in observations:
            pos = row['position']
            bounds = row['offline_query_box']
            wanted = {(x, z) for x in range(floor((bounds[0] - 3) / 16), floor((bounds[3] + 3) / 16) + 1)
                      for z in range(floor((bounds[2] - 3) / 16), floor((bounds[5] + 3) / 16) + 1)}
            expected = 4 if species == 'snail_maiden' else 0
            checked(row['qualifying_saved_actors_with_registered_box']
                    == row['nearby_qualifying_saved_actors_even_with_extra_three_blocks'] == expected
                    and not row['same_target_species_saved_actor_count'], (world.name, species, pos, row))
            row['nearby_entity_chunk_headers_present'] = len(wanted & touched_sections)
            row['nearby_entity_chunk_headers_in_search_grid'] = len(wanted)
    return {'scope': str(world.relative_to(ROOT)),
            'entities_read_from_overworld_regions': len(entities), 'region_records': records, 'by_species': rows}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--verify', action='store_true')
    args = parser.parse_args()
    size, source = fixed_inputs()
    snapshot = load(CROSSWALK)
    points = {name: p['three_distinct_old_direct_candidate_positions']
              for name, p in snapshot['per_species'].items()}
    spec = importlib.util.spec_from_file_location('six_sites_local_density', NBT_READER)
    nbt = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(nbt)
    reads = {
        'older_frozen_terrain_and_entities':
            from_snapshot(ORIGIN, nbt.Nbt, points, size, load(MANIFEST)['files']),
        'later_retained_private_world': from_snapshot(PRIVATE, nbt.Nbt, points, size, None),
    }
    pins = binding(MAPPED)
    checked(pins['sha256'] == ARCHIVE_DIGESTS[MAPPED], MAPPED)
    with ZipFile(MAPPED) as zip_:
        native = source_ranges(zip_, {
            MC + 'world/phys/AABB.java': [(28, 36), (178, 191), (224, 230)],
            MC + 'world/entity/EntityDimensions.java': [(21, 25)],
            MC + 'world/entity/LivingEntity.java': [(1506, 1508)],
            FORGE + 'common/extensions/IForgeEntity.java': [(116, 128)],
        })
    report = {
        'stage': 'POST_HABITAT_DYNASTY_LOCAL_DENSITY_GUARD_AT_SAVED_ENDPOINTS',
        'date_asia_shanghai': '2026-12-03', 'old_and_private_candidate_crosswalk': binding(CROSSWALK),
        'older_frozen_source_and_world': [binding(FROZEN), binding(MANIFEST)], 'compiled_source': source,
        'native_archive': pins, 'native_ranges': native, 'archived_saved_snapshot_reads': reads,
        'findings': [
            'After the shared terrain and collision gates, the compiled predicate queries an inflated '
            'unit block AABB for alive SecondaryMob entities excluding actors with a cod4Summoner UUID. '
            'It rejects if the overall count reaches 20 or the same-spec count reaches three. This is '
            'independent of the persistent CREATURE budget and counts hostile SecondaryMob too.',
            'At both saved endpoints all three road samples have zero qualifying secondary actors even '
            'with the conservative three-block extension. The snail column has four at all heights, '
            'two carp spirits and two crab soldiers, and no snail maiden. Those counts are below '
            'the cutoff if the saved actors were loaded exactly as stored at evaluation.',
            'This is a stored-actor comparison using pinned registered dimensions. No unsaved or '
            'currently loaded entities are reconstructed. Missing entity-chunk packet slots remain '
            'explicitly counted. No historical live callback was assigned a density result from these files.',
        ],
        'births': '24/30', 'same_uuid_pickup': '9/10', 'formal_or_native_credit_added': 0,
        'game_or_java_started': False,
    }
    rendered = json.dumps(report, ensure_ascii=False, indent=2) + '\n'
    if args.verify:
        checked(OUTPUT.read_text() == rendered, OUTPUT)
    else:
        with OUTPUT.open('x') as stream:
            stream.write(rendered)
    print('verified exact local guard and 18 stored candidate-point density readbacks')


if __name__ == '__main__':
    main()
