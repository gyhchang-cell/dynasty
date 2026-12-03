"""Read saved blocks touched by named pickup fixture positions, plus the accepted control."""

import argparse
from collections import Counter, defaultdict
import importlib.util
import json
from math import floor
from zipfile import ZipFile

from general_ecology_gap_audit_20261129 import AUDIT, MAPPED, ROOT, binding, checked
from general_ecology_oil_fixture_pickup_controls_20261203 import OUTPUT as CONTROLS
from general_ecology_oil_location_habitats_20261202 import Archive
from general_ecology_oil_lookup_and_chunk_clocks_20261203 import OUTPUT as LOOKUPS, PREFIX
from general_ecology_runtime04_six_candidate_trace_20261202 import OLD, raw_rows
from general_ecology_saved_origin_join_20261202 import NBT_READER, PRIVATE, WORK
from general_fixed_ecology_references_20261129 import ARCHIVE_DIGESTS, MC, source_ranges
from general_oil_player_stat_continuity_20261203 import load


OUTPUT = AUDIT / 'general-lantern-oil-named-fixture-saved-clearance-20261203.json'
NO_COLLISION = {'minecraft:air', 'minecraft:water', 'minecraft:grass', 'minecraft:vine'}


def touched_blocks(point, half_width, height):
    extents = ((point[0] - half_width, point[0] + half_width), (point[1], point[1] + height),
               (point[2] - half_width, point[2] + half_width))
    xs, ys, zs = [range(floor(low), floor(high) + 1) for low, high in extents]
    return ((x, y, z) for x in xs for y in ys for z in zs)


def pair_clearance():
    prior = load(LOOKUPS)
    positive = load(CONTROLS)['real_positive_using_same_named_recovery_fixture']
    python_uuid = positive['same_original_uuid_native_pickup']['pickup_item_entity_uuid']
    ids = {row['original_item_uuid']: row['server_lookup_count'] for row in prior['lookups']}
    ids[python_uuid] = 1
    spec = importlib.util.spec_from_file_location('pickup_clearance_nbt', NBT_READER)
    nbt = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(nbt)
    old, private = [Archive(world, nbt.Nbt) for world in (WORK / 'live-run1/world', PRIVATE)]
    states, player, items = [defaultdict(Counter) for _ in range(3)]
    position_anchors = {}
    for row, anchor in raw_rows(OLD, {'observation_teleport_fixture'}):
        reason = row['reason']
        if not reason.startswith(PREFIX) or (uuid := reason.removeprefix(PREFIX)) not in ids:
            continue
        cur = tuple(map(float, row['pos'].strip('()').split(', ')))
        base = tuple(floor(v) for v in cur)
        block_groups = old.readback_blocks(base)
        checked(block_groups == private.readback_blocks(base) and all(block_groups.values()), (uuid, base))
        states[uuid][tuple(block['Name'] for block in block_groups.values())] += 1
        for counter, width, height in ((player, .30000002, 1.8000001), (items, .125, .25)):
            names = set()
            for point in touched_blocks(cur, width, height):
                block = old.readback_block(point)
                checked(block is not None and block == private.readback_block(point), point)
                names.add(block['Name'])
            checked(names <= NO_COLLISION, names)
            counter[uuid][tuple(sorted(names))] += 1
        position_anchors.setdefault(uuid, anchor)
    checked({uuid: sum(groups.values()) for uuid, groups in player.items()} == ids, player)
    wet = {uuid: sum(n for names, n in items[uuid].items() if 'minecraft:water' in names) for uuid in ids}
    checked(sorted(n for n in wet.values() if n) == [148, 150] and wet[python_uuid] == 0, wet)
    cells = []
    for key in sorted(old.decoded):
        a, b = [archive.open(key)[1] for archive in (old, private)]
        cells.append({'chunk': key, 'fixed_original_checkpoint': a, 'fixed_private_checkpoint': b})
    checked(old.decoded.keys() == private.decoded.keys() and len(cells) == 9, cells)
    known_oil_chunks = {tuple(v) for v in prior['unique_horizontal_envelope_chunks']}
    checked({tuple(c['chunk']) for c in cells} - known_oil_chunks == {(47, -128)}, cells)
    return cells, [{
        'original_item_uuid': uuid, 'historical_accepted_control': uuid == python_uuid,
        'first_retained_lookup': position_anchors[uuid], 'lookups': ids[uuid],
        'stored_support_feet_head_type_counts': [[names, count] for names, count in sorted(states[uuid].items())],
        'stored_nominal_player_box_block_type_counts': [[names, count] for names, count in sorted(player[uuid].items())],
        'stored_nominal_item_box_block_type_counts': [[names, count] for names, count in sorted(items[uuid].items())],
        'lookups_whose_saved_item_box_touched_water_blocks': wet[uuid],
    } for uuid in ids]


def build():
    cells, by_uuid = pair_clearance()
    fixed = binding(MAPPED)
    checked(fixed['sha256'] == ARCHIVE_DIGESTS[MAPPED], MAPPED)
    with ZipFile(MAPPED) as archive:
        source = source_ranges(archive, {
            MC + 'world/entity/EntityType.java': [(222, 222), (290, 290)],
            MC + 'world/entity/item/ItemEntity.java': [(103, 151), (190, 199), (343, 364)],
            MC + 'world/entity/player/Player.java': [(507, 533)],
            MC + 'world/level/block/Blocks.java': [(45, 45), (77, 77), (170, 170), (398, 398)],
        })
    return {
        'stage': 'saved_terrain_nominal_contact_boxes_for_original_oil_lookups_and_one_pickup_control',
        'date_asia_shanghai': '2026-12-03', 'lookup_record': binding(LOOKUPS),
        'same_fixture_pickup_control': binding(CONTROLS), 'packs': cells,
        'native_source': {'archive': fixed, 'members': source},
        'per_uuid': by_uuid,
        'findings': [
            'Two retained terrain copies agree at all named fixture destinations. Seven original '
            'oils had only dry nominal item boxes and two crossed saved water cells for all recorded '
            'lookups. The dry oil destinations and the accepted dry gall had no solid collision '
            'block in either nominal body box in these later saves.',
            'The position is the lookup snapshot and the intended teleport destination. End-tick '
            'writeback provides no observation of next-tick player pose, item displacement, '
            'pickup delay, owner, effective fluid height or collision. This comparison does not '
            'attribute the lost pickups to water, geometry or any other terminal route.',
        ],
        'native_counts_retained': {'birth': '24/30', 'same_original_uuid_pickup': '9/10'},
        'formal_or_native_credit_added': 0, 'game_or_java_started': False,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--verify', action='store_true')
    args = parser.parse_args()
    rendered = json.dumps(build(), indent=2, ensure_ascii=False) + '\n'
    if args.verify:
        checked(OUTPUT.read_text() == rendered, OUTPUT)
    else:
        with OUTPUT.open('x', encoding='utf-8') as stream:
            stream.write(rendered)
    print(OUTPUT.relative_to(ROOT))


if __name__ == '__main__':
    main()
