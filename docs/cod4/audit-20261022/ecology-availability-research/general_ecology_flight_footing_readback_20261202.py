"""Compare archived flying and standing placement results in shared biome samples."""

import argparse
from collections import Counter
from hashlib import sha1, sha256
import importlib.util
import json
from zipfile import ZipFile

from general_ecology_gap_audit_20261129 import AUDIT, MAPPED, ROOT, binding, checked
from general_ecology_observed_phase_boundaries_20261202 import DATE, HOOKS, load, source
from general_ecology_oil_location_habitats_20261202 import Archive
from general_ecology_saved_origin_join_20261202 import ACCEPTANCE, NBT_READER, WORK
from general_fixed_ecology_references_20261129 import ARCHIVE_DIGESTS, BASE_DATA, MC, source_ranges


OUTPUT = AUDIT / 'general-ecology-jingwei-herb-picker-flight-and-footing-20261202.json'
AETHER = ROOT / 'tools/cod4/legacy-migration-acceptance/.work/sources/The-Aether-Team__The-Aether'
PAIR = ('herb_picker', 'jingwei_bird')


def saved_height(packed, local_x, local_z, min_y, height):
    bits = height.bit_length()
    entries_per_word = 64 // bits
    index = local_x + 16 * local_z
    word, slot = divmod(index, entries_per_word)
    checked(len(packed) == (255 // entries_per_word) + 1, 'Bad heightmap array length')
    return min_y + (packed[word] >> (slot * bits) & ((1 << bits) - 1))


def check_positions(case, nbt, min_y, height):
    observations = ACCEPTANCE / f'{case}-observations.json'
    world = WORK / case / 'world'
    checked(world.resolve() == world, world)
    level = world / 'level.dat'
    recorded = load(observations)
    seed = nbt.read(level)['Data']['WorldGenSettings']['seed']
    checked(seed == recorded['seed'] == 20261023, level)
    archive = Archive(world, nbt.Nbt)
    counts = Counter()
    changes = []
    for i, row in enumerate(recorded['observations']):
        if row['kind'] != 'normal_world_position' or not set(PAIR) <= set(row['biome_tag_members']):
            continue
        ground, flight = (name in row['native_placement_callback_pass'] for name in PAIR)
        counts[ground, flight] += 1
        if ground == flight:
            continue
        x, y, z = pos = tuple(map(int, row['pos'].split(', ')))
        biome = archive.readback_biome(pos, seed)
        chunk, chunk_record = archive.open((x // 16, z // 16))
        states = archive.readback_blocks(pos)
        checked(flight and states['support']['Name'] in {'minecraft:air', 'minecraft:water'}
                and states['feet']['Name'] == states['head']['Name'] == 'minecraft:air'
                and biome['saved_block_biome'] == row['biome'] == 'minecraft:forest', (case, pos))
        heightmaps = chunk['Heightmaps']
        sx, sz = x & 15, z & 15
        upper_y = saved_height(heightmaps['WORLD_SURFACE'], sx, sz, min_y, height)
        no_leaves = saved_height(heightmaps['MOTION_BLOCKING_NO_LEAVES'], sx, sz, min_y, height)
        checked(min_y + 1 <= y <= upper_y, (case, pos, upper_y))
        changes.append({
            'position': pos, 'row_index_zero_based': i, 'ground_callback': ground, 'flight_callback': flight,
            'observed_sky_visible': row['sky_visible'], 'observed_brightness': row['raw_brightness'],
            'archived_biome': biome, 'saved_blocks': states, 'heightmap_chunk': chunk_record,
            'observed_callback_harness_surface_y': row['surface_y'],
            'saved_motion_blocking_no_leaves_first_available': no_leaves,
            'native_initial_y_bounds_after_spawn_for_chunk_guard_if_this_column_selected': [min_y + 1, upper_y],
        })
    checked(counts == {(False, False): 68, (True, True): 16, (False, True): 6}, (case, counts))
    return {'observations': binding(observations), 'save_level': binding(level),
            'region_inputs': [binding(path) for path in sorted(archive.paths)],
            'paired_return_counts': [{'herb_picker': g, 'jingwei_bird': f, 'count': n}
                                     for (g, f), n in sorted(counts.items())],
            'stand_vs_flight_differences': changes}


def aether_comparison():
    source_index = AETHER / 'source.json'
    tree_path = AETHER / 'tree.json'
    revision = 'e07d30e16fbd0f09cc067b39594035e395dcf996'
    metadata, tree = load(source_index), load(tree_path)
    checked(metadata['repo'] == 'The-Aether-Team/The-Aether' and metadata['sha'] == tree['sha'] == revision
            and tree['truncated'] is False, 'Aether source metadata changed')
    blobs = {entry['path']: entry for entry in tree['tree']}
    found = {}
    for name, spans in {
        'Aether.java': [(195, 200)],
        'data/resources/AetherMobCategory.java': [(5, 10)],
        'data/resources/builders/AetherBiomeBuilders.java': [(52, 75)],
        'entity/AetherEntityTypes.java': [(61, 62), (83, 84), (174, 174), (181, 183)],
        'entity/EntityUtil.java': [(104, 112)],
        'entity/passive/Aerwhale.java': [(78, 84)],
        'entity/monster/Zephyr.java': [(75, 90), (163, 171)],
    }.items():
        path = 'src/main/java/com/aetherteam/aether/' + name
        raw = (AETHER / path).read_bytes()
        digest = sha1(f'blob {len(raw)}\0'.encode() + raw).hexdigest()
        checked(digest == blobs[path]['sha'], path)
        found[path] = {**source(AETHER / path, spans), 'git_blob_sha1': digest}
    enum_file = 'src/main/resources/META-INF/enumextensions.json'
    checked(enum_file in blobs and not (AETHER / enum_file).exists(), enum_file)
    return {
        'repository': metadata['repo'], 'revision': revision,
        'source_index': binding(source_index), 'git_tree': binding(tree_path), 'members': found,
        'missing_category_initializer': {'path': enum_file, 'git_blob_sha1': blobs[enum_file]['sha']},
        'disposition': 'Retain as a placement-only contrast to EA-0007. Exact category limit values and their '
                       'effective runtime behavior remain unverified. No credit requested for the species rows, '
                       'ground registration, random checks or distinct source files.',
        'comparison': 'The fixed source registers ON_GROUND for both flying actors. Their additional predicates '
                      'test all positions in a radius-one or radius-two square for sky visibility and apply a '
                      'species-specific random roll only for NATURAL. The category and lighting policies cannot '
                      'serve as a proxy for a Dynasty Jingwei result.',
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--verify', action='store_true')
    args = parser.parse_args()
    for path in (MAPPED, BASE_DATA):
        checked(binding(path)['sha256'] == ARCHIVE_DIGESTS[path], path)
    dimension = 'data/minecraft/dimension_type/overworld.json'
    with ZipFile(BASE_DATA) as data:
        data_bytes = data.read(dimension)
    values = json.loads(data_bytes)
    min_y, height = values['min_y'], values['height']
    checked((min_y, height) == (-64, 384), dimension)
    spec = importlib.util.spec_from_file_location('ecology_body_nbt', NBT_READER)
    nbt = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(nbt)
    runs = {case: check_positions(case, nbt, min_y, height) for case in ('normal-run1', 'normal-run2')}
    pattern = [[(r['position'], r['saved_blocks']) for r in run['stand_vs_flight_differences']] for run in runs.values()]
    checked(pattern[0] == pattern[1], 'Archive outcomes diverged')
    ranges = {
        HOOKS: [(21, 29), (32, 36), (53, 70)],
        'src/main/java/com/dynasty/entity/DynastySpawnPlacement.java': [(38, 47)],
        'src/main/java/com/dynasty/expansion/SecondaryMobs.java': [(19, 22), (35, 38), (54, 58)],
    }
    locked = ACCEPTANCE / 'frozen-source-sha256.json'
    manifest = load(locked)
    frozen = [source(WORK / 'frozen' / path, span) for path, span in ranges.items()]
    checked(all(row['sha256'] == manifest[path] == binding(ROOT / path)['sha256']
                for row, path in zip(frozen, ranges, strict=True)), 'Archived spawn source differs')
    with ZipFile(MAPPED) as mapped:
        native_spans = source_ranges(mapped, {
            MC + 'world/level/NaturalSpawner.java': [(115, 119), (130, 140), (208, 225), (275, 282), (298, 328)],
            MC + 'world/level/chunk/ChunkAccess.java': [(177, 189)],
            MC + 'world/level/levelgen/Heightmap.java': [(25, 37), (106, 119), (136, 143)],
            MC + 'util/SimpleBitStorage.java': [(54, 58), (101, 108)],
        })
    receipt = {
        'stage': 'TWO_ARCHIVED_PLACEMENT_SCANS_FLIGHT_VS_GROUND',
        'date_asia_shanghai': DATE,
        'runs': runs, 'frozen_manifest': binding(locked), 'frozen_sources': frozen,
        'native_source': {'archive': binding(MAPPED), 'members': native_spans},
        'base_dimension': {'archive': binding(BASE_DATA), 'member': dimension,
                           'member_sha256': sha256(data_bytes).hexdigest(), 'min_y': min_y, 'height': height},
        'aether_fixed_comparison': aether_comparison(),
        'finding': [
            'At the same six tagged forest positions, Jingwei returned true and Herb Picker returned false in both '
            'fixed scans. Five positions have air underneath, and one has a water block underneath. All six cross-check '
            'as air at feet and head, and none has the solid upward face required by the standing branch.',
            'The six Y values are in the allowed initial WORLD_SURFACE sample range for their own columns. '
            'This reconstructs reachable initial Y values from saved terrain, without evidence any was rolled. '
            'The harness surface_y came from MOTION_BLOCKING_NO_LEAVES and cannot be used as the native RNG range.',
            'The paired rows support a material geometry explanation under the frozen default. The source allows '
            'Jingwei unsupported dry space. The logs did not expose the first failed branch for Herb Picker, '
            'a native weighted draw, a later attempted add, or a saved actor of either species.',
        ],
        'formal_credit_added': 0, 'native_credit_added': 0, 'game_or_java_starts': 0,
    }
    payload = json.dumps(receipt, indent=2, ensure_ascii=False) + '\n'
    if args.verify:
        checked(OUTPUT.read_text() == payload, OUTPUT)
        print('Verified', OUTPUT.relative_to(ROOT))
    else:
        with OUTPUT.open('x', encoding='utf-8') as stream:
            stream.write(payload)
        print('Wrote', OUTPUT.relative_to(ROOT))


if __name__ == '__main__':
    main()
