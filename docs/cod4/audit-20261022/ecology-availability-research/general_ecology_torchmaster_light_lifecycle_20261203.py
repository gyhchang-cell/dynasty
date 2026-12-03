"""Read the fixed Torchmaster block lifecycle, locality check and saved registry policy."""

import argparse
import json
from zipfile import ZipFile

from general_ecology_gap_audit_20261129 import AUDIT, MAPPED, PRIVATE, binding, checked, ranges
from general_ecology_runtime04_join_veto_boundaries_20261202 import inspect
from general_ecology_runtime04_torchmaster_veto_20261202 import JAR, OUTPUT as RUNTIME04
from general_ecology_saved_origin_join_20261202 import MAPPING
from general_fixed_ecology_references_20261129 import ARCHIVE_DIGESTS, MC, source_ranges
from general_oil_player_stat_continuity_20261203 import load


OUTPUT = AUDIT / 'general-ecology-torchmaster-light-lifecycle-candidate-20261203.json'
LEDGER = AUDIT / 'master-acceptance-ledger.json'
SOUL_TRAP = AUDIT / 'general-divinerpg-soul-trap-chunk-placement-veto-20261202.json'
NAMESPACE = 'net/xalcon/torchmaster/'
COMMON = 'common/logic/entityblocking/'


def read_mapped_names():
    bytes_ = MAPPING.read_bytes()
    lines = bytes_.splitlines()
    snapshots = {}
    for srg, method in ((b'm_6807_', b'onPlace'), (b'm_6810_', b'onRemove'), (b'm_46749_', b'isLoaded')):
        matches = [idx for idx, raw in enumerate(lines, 1)
                   if raw.strip().startswith(srg + b' ') and raw.strip().endswith(b' ' + method)]
        checked(bool(matches), (srg, method))
        snapshots[method.decode()] = ranges(bytes_, [(matches[0], matches[0])])
    return {'file': binding(MAPPING), 'checked_names': snapshots}


def class_rows(path):
    with ZipFile(path) as archive:
        def member(cl, method, offsets, exact):
            return inspect(archive, NAMESPACE + cl, method, offsets, exact)

        blocks = 'common/blocks/EntityBlockingLightBlock'
        config = 'common/ModBlocks'
        lights = COMMON + 'LightsRegistryCapability$RegistryContainer'
        distance = 'common/logic/DistanceLogics'
        handler = COMMON + 'EntityBlockingEventHandler'
        entries = [
            member(blocks, 'm_6807_', (20, 25), {8: 'm_6807_', 12: 'TEB_REGISTRY', 15: 'getCapability'}),
            member(blocks, 'm_6810_', (9, 14, 25), {1: 'TEB_REGISTRY', 4: 'getCapability'}),
            member(blocks, 'lambda$onPlace$1', (6, 19), {2: 'keyFactory', 15: 'lightFactory', 27: 'registerLight'}),
            member(blocks, 'lambda$onRemove$2', (6,), {2: 'keyFactory', 14: 'unregisterLight'}),
            member(config, '<clinit>', (47, 80), {39: 'megatorch', 50: 'blockMegaTorch',
                                                  72: 'dreadlamp', 83: 'blockDreadLamp'}),
            member(config, 'lambda$static$1', (1, 5, 9, 12), {}),
            member(config, 'lambda$static$4', (1, 5, 9, 12), {}),
            member(lights, 'registerLight', (1, 15, 34), {29: 'lights', 34: 'put'}),
            member(lights, 'unregisterLight', (), {1: 'lights', 5: 'remove'}),
            member(lights, 'onGlobalTick', (2, 5, 6, 7, 8, 11, 14, 19, 20, 31), {36: 'removeIf'}),
            member(lights, 'lambda$onGlobalTick$0', (), {10: 'cleanupCheck'}),
            member(handler, 'onGlobalTick', (7, 18, 24, 31, 84, 93), {4: 'CLIENT', 15: 'END'}),
            member(handler, 'onFinalizeSpawn', (171, 176, 181, 185), {174: 'd2i', 179: 'd2i', 184: 'd2i',
                                                                     206: 'setSpawnCancelled'}),
            member(distance, '<clinit>', (0, 8), {5: 'Cubic', 13: 'Cylinder'}),
            member(distance, 'lambda$static$0', (2, 13, 24, 35, 48, 61, 116, 120, 121),
                   {76: 120, 83: 120, 90: 120, 97: 120, 105: 120, 113: 120}),
        ]
        for source, block in (('dreadlamp/DreadLampEntityBlockingLight', 'blockDreadLamp'),
                              ('megatorch/MegatorchEntityBlockingLight', 'blockMegaTorch')):
            entries.append(member(COMMON + source, 'cleanupCheck', (8, 16, 19, 28, 35),
                                  {5: 'm_46749_', 22: block}))
    indexed = {(method['class_member'], method['method']): {
        row['pc']: row for row in method['instructions']} for method in entries}
    for factory, prefix in (('lambda$static$1', 'MT'), ('lambda$static$4', 'DL')):
        rows = indexed[(NAMESPACE + config + '.class', factory)]
        checked(rows[12]['resolved']['bootstrap_args'] == [f'{prefix}_\u0001_\u0001_\u0001'], factory)
    clock = indexed[(NAMESPACE + lights + '.class', 'onGlobalTick')]
    checked(clock[5]['opcode'] == 'dup_x1' and clock[7]['opcode'] == 'iadd' and clock[11]['bytes'] == '1100c8'
            and clock[14]['opcode'] == 'if_icmpge' and clock[19]['opcode'] == 'iconst_0', clock)
    cube = indexed[(NAMESPACE + distance + '.class', 'lambda$static$0')]
    checked([cube[pc]['opcode'] for pc in (76, 83, 90, 97, 105, 113, 116, 120)] ==
            ['ifgt', 'iflt', 'ifgt', 'iflt', 'ifgt', 'iflt', 'iconst_1', 'iconst_0'], cube)
    return entries


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--verify', action='store_true')
    args = parser.parse_args()
    original = load(RUNTIME04)
    path = PRIVATE / JAR
    checked(binding(path) == original['jar'] and original['capability']['snapshot_light_rows'] == 0, path)
    ledger = load(LEDGER)
    reviewed = {row['id']: row['semantic_key'] for row in ledger['accepted']}
    compared = ['EA-0007', 'EA-0039', 'EA-0090', 'EA-0096']
    forge = binding(MAPPED)
    checked(forge['sha256'] == ARCHIVE_DIGESTS[MAPPED], MAPPED)
    with ZipFile(MAPPED) as source:
        native = source_ranges(source, {
            MC + 'world/level/NaturalSpawner.java': [(168, 181)],
            MC + 'world/level/Level.java': [(576, 585)],
            MC + 'server/level/ServerLevel.java': [(1418, 1425)],
        })
    output = {
        'stage': 'FIXED_PACK_REFERENCE_CANDIDATE_WITHOUT_INDEPENDENT_ACCEPTANCE',
        'date_asia_shanghai': '2026-12-03', 'source_package': original['jar'],
        'previous_exact_runtime_subscription_and_config': binding(RUNTIME04),
        'compiled_lifecycle_methods': class_rows(path), 'mapping_witness': read_mapped_names(),
        'fixed_forge_before_admission': {'archive': forge, 'ranges': native},
        'related_earlier_chunk_placement_candidate': binding(SOUL_TRAP),
        'formal_ledger': binding(LEDGER), 'accepted_nearest_comparators': {key: reviewed[key] for key in compared},
        'review_points': [
            'Placement and removal retrieve a level capability and register/unregister the matching '
            'type-prefixed X/Y/Z key. The receiver keeps a HashMap of light objects. Normal removal and '
            'periodic cleanup serve separate boundaries. Server END ticks visit loaded levels and '
            'the registry checks stale entries when the old counter reaches 200.',
            'For the two normal block types, cleanup removes an entry only when the source chunk is '
            'present and the block no longer has the expected registered type. The deserializer has '
            'its own per-light restoration path, independently observed empty in both QA snapshots.',
            'The configured cube compares all six inclusive bounds. FinalizeSpawn truncates its three '
            'double coordinates to Java ints before creating the position, so a negative fractional '
            'position at a boundary is not automatically equivalent to a mathematical floor.',
            'The main comparison is one behavior family across Mega Torch and Dread Lamp. Their entity '
            'filter differs. This spatial registry veto follows the spawn-position gates and precedes '
            'the world join. A stored DivineRPG counter acts on an earlier placement event. The '
            'accepted global population-budget and guardian placement rules use other state and phases.',
            'With no saved light entries, this comparison adds no causal claim about the six targets. '
            'Individual block types, config keys, serializers and the Forge cancellation method are '
            'parts of one family. There is no new formal or native acceptance credit.',
        ],
        'candidate_records_suggested_maximum': 1, 'formal_reference_count_observed': len(reviewed),
        'official_id_allocated': False, 'formal_or_native_credit_added': 0, 'game_or_java_started': False,
    }
    rendered = json.dumps(output, indent=2, ensure_ascii=False) + '\n'
    if args.verify:
        checked(OUTPUT.read_text() == rendered, OUTPUT)
    else:
        with OUTPUT.open('x') as stream:
            stream.write(rendered)
    print('verified pinned local block-backed spawn veto, deferred stale cleanup and cuboid edges')


if __name__ == '__main__':
    main()
