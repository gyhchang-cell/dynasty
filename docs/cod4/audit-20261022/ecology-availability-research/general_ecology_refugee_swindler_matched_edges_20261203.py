"""Find adjacent dry, same-biome controls that differ at a deployed structure box face."""

import argparse
import importlib.util
import json
from zipfile import ZipFile

from general_ecology_desert_caravan_swindler_boundary_20261203 import OUTPUT as CARAVANS, deployment
from general_ecology_flight_footing_readback_20261202 import saved_height
from general_ecology_gap_audit_20261129 import AUDIT, MAPPED, ROOT, binding, checked, ranges
from general_ecology_oil_location_habitats_20261202 import Archive, scan_tags
from general_ecology_refugee_music_ruin_archive_20261203 import EXPANDED, ORIGIN, OUTPUT as MUSIC, STRUCTURE
from general_ecology_runtime04_release_habitat_branches_20261202 import OUTPUT as DEPLOYED
from general_ecology_saved_origin_join_20261202 import NBT_READER, PRIVATE, WORK
from general_fixed_ecology_references_20261129 import ARCHIVE_DIGESTS, MC, source_ranges
from general_oil_player_stat_continuity_20261203 import load


OUTPUT = AUDIT / 'general-ecology-refugee-and-swindler-matched-structure-box-edges-20261203.json'


def pairs(box):
    x0, _, z0, x1, _, z1 = box
    for z in range(z0, z1 + 1):
        yield (x0, z), (x0 - 1, z)
        yield (x1, z), (x1 + 1, z)
    for x in range(x0, x1 + 1):
        yield (x, z0), (x, z0 - 1)
        yield (x, z1), (x, z1 + 1)


def terrain(archive, point):
    x, z = point
    opened = archive.open((x // 16, z // 16))
    if not opened or opened[0]['Status'] != 'minecraft:full':
        return None
    chunk, packet = opened
    heights = chunk['Heightmaps']
    ys = {key: saved_height(heights[key], x % 16, z % 16, -64, 384)
          for key in ('MOTION_BLOCKING_NO_LEAVES', 'WORLD_SURFACE')}
    return (x, ys['MOTION_BLOCKING_NO_LEAVES'], z), ys, packet


def run_case(reader, world, tags, adaptations, box, expected_kind, origin, primary, expected_biome, support):
    archive = Archive(world, reader.Nbt)
    result, missing = [], 0
    for pair in pairs(box):
        sides = [terrain(archive, point) for point in pair]
        if None in sides:
            missing += 1
            continue
        (inside, heights_in, packet_in), (outside, heights_out, packet_out) = sides
        if (inside[1] != outside[1] or not box[1] <= inside[1] <= box[4] or heights_in != heights_out
                or packet_in['chunk'] != packet_out['chunk']):
            continue
        states = [archive.readback_blocks(point) for point in (inside, outside)]
        required = {'support': support, 'feet': 'minecraft:air', 'head': 'minecraft:air'}
        if states[0] != states[1] or {slot: state['Name'] for slot, state in states[0].items()} != required:
            continue
        biomes = [archive.readback_biome(point, 20261023) for point in (inside, outside)]
        if any(info['saved_block_biome'] != expected_biome for info in biomes):
            continue
        scans = [scan_tags(archive, point, tags, adaptations) for point in (inside, outside)]
        a, b = (read['tags'][primary] for read in scans)
        matches = [[r for r in row['matching_saved_starts'] if r['id'] == expected_kind
                    and tuple(r['origin_chunk']) == origin] for row in (a, b)]
        if any(len(row) != 1 for row in matches):
            continue
        yes, no = (row[0] for row in matches)
        checked(yes['inclusive_query_box'] == no['inclusive_query_box'] == list(box), (yes, no))
        if (not yes['point_inside'] or no['point_inside']
                or yes['referenced_from_saved_chunks'] != no['referenced_from_saved_chunks']
                or yes['is_direct_at_a_neighbor'] != no['is_direct_at_a_neighbor']
                or any(row['dedup_or_budget_can_depend_on_live_iteration'] for row in (a, b))
                or any(v['any_materialized_saved_box_contains_point'] for v in scans[1]['tags'].values())):
            continue
        result.append({
            'inside_xyz': inside, 'one_block_outside_xyz': outside, 'saved_heights_both': heights_in,
            'saved_block_states_both': states[0], 'archived_biomes': biomes,
            'target_chunk': packet_in, 'body_and_height_chunk_is_same': True,
            'three_by_three_full_saved_neighbor_count': len(scans[0]['full_saved_neighbors']),
            'start_direct_scan_at_both_positions': yes['is_direct_at_a_neighbor'],
            'both_have_same_typed_reference_holders': yes['referenced_from_saved_chunks'],
            'common_saved_start': yes['origin_raw_chunk'],
        })
    result.sort(key=lambda row: (-row['three_by_three_full_saved_neighbor_count'], row['inside_xyz']))
    level = world / 'level.dat'
    state = reader.read(level)['Data']
    checked(state['WorldGenSettings']['seed'] == 20261023, level)
    return (
        {'saved_world': binding(level), 'saved_doMobSpawning': state['GameRules']['doMobSpawning'],
         'site': expected_kind, 'start_chunk': origin, 'callback_box': box,
         'total_edge_moves': sum(1 for _ in pairs(box)), 'unavailable_edge_moves': missing,
         'statically_matched_moves': len(result)},
        {pair['inside_xyz']: pair for pair in result},
    )


def summarize(result_a, result_b, label):
    a, matches_a = result_a
    b, matches_b = result_b
    for axis in ('callback_box', 'saved_doMobSpawning'):
        checked(a[axis] == b[axis], (label, axis))
    fields = ('one_block_outside_xyz', 'both_have_same_typed_reference_holders',
              'saved_heights_both', 'saved_block_states_both')
    shared = [xyz for xyz, row in matches_a.items() if xyz in matches_b
              and all(matches_b[xyz][field] == row[field] for field in fields)]
    shared.sort(key=lambda xyz: (-min(matches_a[xyz]['three_by_three_full_saved_neighbor_count'],
                                      matches_b[xyz]['three_by_three_full_saved_neighbor_count']), xyz))
    checked(len(shared) >= 3, (label, a, b, shared))
    return {'matches_in_both_archives': len(shared),
            'worlds': [dict(a, best_three_shared_checkpoint_pairs=[matches_a[p] for p in shared[:3]]),
                       dict(b, best_three_shared_checkpoint_pairs=[matches_b[p] for p in shared[:3]])]}


def build():
    packed, tags, adapt = deployment()
    caravans = load(CARAVANS)
    spec = importlib.util.spec_from_file_location('archived_boundary_nbt', NBT_READER)
    reader = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(reader)
    results = {}
    for i, site in enumerate(caravans['site_genealogies']):
        observations = []
        for archive in caravans['two_archived_non_ecology_worlds'].values():
            world = (ROOT / archive['level']['path']).parent
            hit, = archive['sites'][i]['saved_tag_and_structure_details']['tags']['ecology/roads']['matching_saved_starts']
            observations.append(run_case(reader, world, {'ecology/roads': tags['ecology/roads']}, adapt,
                                         hit['inclusive_query_box'], 'dynasty:desert_caravan', tuple(site['origin']),
                                         'ecology/roads', 'minecraft:desert', 'minecraft:sand'))
        results[f'caravan_{i + 1}'] = summarize(*observations, i + 1)
    ruin_tags = {tag: tags[tag] for tag in ('secondary/ruins', 'blueprint/ghost_sites')}
    old, late = [run_case(reader, w, ruin_tags, adapt, EXPANDED, STRUCTURE, ORIGIN,
                          'secondary/ruins', 'minecraft:plains', 'minecraft:grass_block')
                 for w in (WORK / 'live-run1/world', PRIVATE)]
    results['music_ruin'] = summarize(old, late, 'music_ruin')
    checked(all(row['saved_doMobSpawning'] == 'false' for k, pair in results.items() if k != 'music_ruin'
                for row in pair['worlds']) and old[0]['saved_doMobSpawning'] == 'true', results.keys())
    fixed = binding(MAPPED)
    checked(fixed['sha256'] == ARCHIVE_DIGESTS[MAPPED], MAPPED)
    with ZipFile(MAPPED) as archive:
        native = source_ranges(archive, {
            MC + 'world/level/NaturalSpawner.java': [(148, 168), (178, 205), (236, 250)],
            MC + 'world/entity/SpawnPlacements.java': [(110, 128)],
        })
    loaded = ROOT / 'src/main/java/com/dynasty/blueprint/LoadedStructureRegions.java'
    return {
        'stage': 'offline_paired_habitat_only_controls_for_two_missing_species',
        'predecessors': [binding(CARAVANS), binding(MUSIC), binding(DEPLOYED)],
        'physical_pairs': results, 'sealed_private_mod_tag_jar': packed['jar'],
        'fixed_native_source': {'archive': fixed, 'members': native},
        'dynasty_loaded_structure_query': {'file': binding(loaded), 'range': ranges(loaded.read_bytes(), [(13, 37)])},
        'required_future_raw_fields': [
            'Current deployment hash and effective overworld biome type list at candidate XYZ.',
            'Live FULL candidate, exact typed reference holder and referenced origin at the same tick.',
            'Actual outer tick and CREATURE evaluation, the selected entry at final XYZ and reason NATURAL.',
            'Live standing/collision/fluid and local SecondaryMob counts where sampled; configured dry '
            'surfaces in a saved packet are a control only.',
            'A placement result followed by finalization, successful same-world fresh join, '
            'then a later world-tick read by the same entity UUID.',
        ],
        'boundary': 'The two controls share a saved packet, same biome, surface Y, support, air and '
                    'typed structure-reference holders. Moving one block across the inclusive box '
                    'is the modeled change. No test environment or admissions were created.',
        'native_or_formal_credit_added': 0, 'game_or_java_started': False,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--verify', action='store_true')
    args = parser.parse_args()
    content = json.dumps(build(), ensure_ascii=False, indent=2) + '\n'
    if args.verify:
        checked(OUTPUT.read_text() == content, OUTPUT)
    else:
        with OUTPUT.open('x', encoding='utf-8') as stream:
            stream.write(content)
    print(OUTPUT.relative_to(ROOT))


if __name__ == '__main__':
    main()
