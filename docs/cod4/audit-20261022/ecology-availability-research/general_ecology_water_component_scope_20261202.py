"""Search the bounded, retained terrain for a disconnected qualifying water component."""

import argparse
from collections import Counter
import importlib.util
from itertools import product
import json

from general_ecology_gap_audit_20261129 import AUDIT, ROOT, binding, checked
from general_ecology_observed_phase_boundaries_20261202 import DATE, HOOKS, load, source
from general_ecology_oil_location_habitats_20261202 import Archive
from general_ecology_river_water_scope_20261202 import wet_components
from general_ecology_saved_origin_join_20261202 import ACCEPTANCE, NBT_READER, PRIVATE, WORK


OUTPUT = AUDIT / 'general-ecology-water-component-bounded-counterexample-search-20261202.json'
RIVER = AUDIT / 'general-ecology-river-water-scope-20261202.json'
NORMAL = ACCEPTANCE / 'normal-run2-observations.json'


def scan(world, points, horizontal, vertical, nbt):
    checked(world.resolve() == world, world)
    archive = Archive(world, nbt.Nbt)
    offsets = list(product(range(-horizontal, horizontal + 1), range(-vertical, vertical + 1),
                           range(-horizontal, horizontal + 1)))
    search = {(x + dx, y + dy, z + dz) for x, y, z in points for dx, dy, dz in offsets}
    counts = Counter()
    matches = []
    low_water_controls = []
    for x, y, z in sorted(search):
        point = (x, y, z)
        feet = archive.readback_block(point)
        if not feet:
            counts['no_readable_saved_feet_state'] += 1
            continue
        if feet['Name'] != 'minecraft:water':
            continue
        counts['literal_water_at_feet'] += 1
        head = archive.readback_block((x, y + 1, z))
        if not head or head['Name'] not in {'minecraft:water', 'minecraft:air', 'minecraft:cave_air'}:
            continue
        counts['literal_water_feet_with_air_or_water_above'] += 1
        water = wet_components(archive, point)
        if water['unknown_saved_cells']:
            counts['body_candidates_with_missing_water_grid_cells'] += 1
            continue
        if water['center_component_reaches_threshold']:
            counts['feet_component_meets_threshold'] += 1
            continue
        counts['feet_component_below_threshold'] += 1
        witness = {'block_pos': point, 'literal_water': water,
                   'saved_biome': archive.readback_biome(point, 20261023)}
        if any(not row['center_cell_in_component'] and row['count'] >= 12 and row['distinct_xz_columns'] >= 9
               for row in water['water_only_six_face_components']):
            matches.append(witness)
        else:
            low_water_controls.append(witness)
    level_dat = world / 'level.dat'
    checked(nbt.read(level_dat)['Data']['WorldGenSettings']['seed'] == 20261023, level_dat)
    return {
        'saved_world': binding(level_dat), 'saved_regions_read': [binding(p) for p in sorted(archive.paths)],
        'anchor_count': len(points), 'horizontal_radius': horizontal, 'vertical_radius': vertical,
        'distinct_positions_screened': len(search), 'reachability_counts': dict(sorted(counts.items())),
        'reference_matches_where_only_a_disconnected_component_qualifies': matches,
        'literal_water_controls_where_no_component_qualifies': low_water_controls,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--verify', action='store_true')
    args = parser.parse_args()
    spec = importlib.util.spec_from_file_location('ecology_component_nbt', NBT_READER)
    nbt = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(nbt)
    fixed_points = [tuple(map(int, row['pos'].split(', '))) for row in load(NORMAL)['observations']
                    if 'snail_maiden' in row.get('biome_tag_members', ())
                    and 'WaterFluid$Source@' in row['fluid']]
    river_points = [row['pos'] for row in load(RIVER)['historical_river_imp_control']['origins']]
    fixed = scan(WORK / 'normal-run2/world', fixed_points, 4, 2, nbt)
    later = scan(PRIVATE, river_points, 7, 4, nbt)
    checked(len(fixed_points) == 21 and fixed['distinct_positions_screened'] == 3655
            and len(river_points) == 28 and later['distinct_positions_screened'] == 33142,
            'Changed historical comparison neighborhoods')
    for row in (fixed, later):
        checked(not row['reference_matches_where_only_a_disconnected_component_qualifies'],
                'Found an actual saved counterexample to review')
    receipt = {
        'stage': 'BOUNDED_SAVED_AQUATIC_NEIGHBORHOOD_SCREEN',
        'date_asia_shanghai': DATE, 'original_direct_sample_file': binding(NORMAL),
        'prior_natural_river_location_index': binding(RIVER), 'retained_NBT_decoder': binding(NBT_READER),
        'source': [source(ROOT / 'src/main/java/com/dynasty/blueprint/EcologyManager.java', [(46, 61)]),
                   source(ROOT / HOOKS, [(53, 67)])],
        'normal_run2_around_tagged_water_probes': fixed,
        'later_private_around_previous_river_birth_anchors': later,
        'conclusion': [
            'Production requires a WATER-tagged feet block and any six-face connected component in a 7 by 7 by 3 '
            'neighborhood to reach 12 cells and 9 columns. It does not require that component to contain the feet.',
            'The earlier saved anchors demonstrated feet-connected literal water and are still valid as positive '
            'controls. The expanded independent lower-bound screen found no retained example where an unrelated '
            'component alone meets both thresholds, within the listed two neighborhoods.',
            'This scans literal water blocks in saved terrain. Waterlogged and other modded fluid states, '
            'in-memory availability, moving actors, and later population gates are beyond this screen. '
            'It supplies no native actual rejection or selection result and makes no broader equivalence claim.',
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
