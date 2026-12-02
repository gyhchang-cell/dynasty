"""Rebuild the road clock evidence and pinned DivineRPG suppression comparison."""

import argparse
from collections import Counter
from hashlib import sha1
import json
from zipfile import ZipFile

from general_ecology_gap_audit_20261129 import AUDIT, MAPPED, ROOT, binding, checked
from general_ecology_observed_phase_boundaries_20261202 import DATE, HOOKS, load, source
from general_ecology_saved_origin_join_20261202 import ACCEPTANCE, NATIVE_LOGS
from general_fixed_ecology_references_20261129 import ARCHIVE_DIGESTS, FORGE, LEDGER, MC, source_ranges
from general_oil_historical_field_join_20261129 import record


ARCHIVE = ACCEPTANCE / 'live-run1/events.jsonl'
LIVE_QA = ROOT / 'tools/cod4/ecology-acceptance/src/EcologyLiveAcceptance.java'
COORDINATOR = ROOT / 'tools/cod4/ecology-acceptance/coordinate_live.py'
DIVINE = ROOT / 'tools/cod4/legacy-migration-acceptance/.work/sources/DivineRPG__DivineRPG'
ROAD_OUTPUT = AUDIT / 'general-ecology-post-house-night-clock-20261202.json'
SOUL_OUTPUT = AUDIT / 'general-divinerpg-soul-trap-chunk-placement-veto-20261202.json'


def road_records():
    probes = {}
    intents = {}
    teleports = {}
    night_transitions = []
    offset = 0
    with ARCHIVE.open('rb') as stream:
        for number, raw in enumerate(stream, 1):
            byte_offset = offset
            offset += len(raw)
            if b'"natural_night_reached"' in raw:
                row = json.loads(raw)
                if row['kind'] == 'natural_night_reached':
                    night_transitions.append(row['game_tick'])
                continue
            if b'post_house' not in raw:
                continue
            anchor = record(number, byte_offset, raw)
            if b'"positive_native_position"' in raw:
                row = json.loads(raw)
                if row['species'] in {'night_watchman', 'swindler'}:
                    key = (row['species'], row['game_tick'], row['pos'])
                    checked(key not in probes, key)
                    probes[key] = {**row, 'raw_line': anchor}
            elif b'"qa_control_applied"' in raw:
                row = json.loads(raw)
                requested = json.loads(row['control'])
                if requested.get('observe_zone') == 'post_house':
                    checked(row['game_tick'] not in intents, row)
                    intents[row['game_tick']] = {**requested, 'raw_line': anchor}
            elif b'"explicit_zone_post_house"' in raw:
                row = json.loads(raw)
                if row['kind'] == 'observation_teleport_fixture' and row['reason'] == 'explicit_zone_post_house':
                    checked(row['game_tick'] not in teleports, row)
                    teleports[row['game_tick']] = {**row, 'raw_line': anchor}
    checked(teleports.keys() <= intents.keys(), 'Unmatched explicit teleport')
    return probes, intents, teleports, night_transitions


def road_receipt(mapped):
    probes, intents, teleports, night_transitions = road_records()
    counts = Counter((row['species'], row['night']) for row in probes.values())
    checked(counts == {('night_watchman', True): 15, ('swindler', False): 12, ('swindler', True): 12}, counts)
    paired = []
    for (name, tick, pos), watchman in sorted(probes.items()):
        swindler = probes.get(('swindler', tick, pos))
        if name == 'night_watchman' and swindler:
            checked(watchman['night'] and swindler['night'] and watchman['biome'] == swindler['biome'], (tick, pos))
            paired.append({'tick': tick, 'position': pos, 'watchman': watchman['raw_line'],
                           'swindler': swindler['raw_line'], 'brightness': watchman['brightness']})
    checked(len(paired) == 12 and len({p['position'] for p in paired}) == 3, paired)
    first_teleport = min(teleports)
    last_probe = max(row['game_tick'] for row in probes.values())
    checked(last_probe < first_teleport and len(intents) == 61 and len(teleports) == 26, first_teleport)
    checked(all(row['native_night'] is False for row in intents.values()), 'Unexpected poll value')
    overlapping_transitions = [tick for tick in night_transitions if
                               any(start <= tick < start + intents[start]['hold_ticks'] for start in teleports)]
    cases = NATIVE_LOGS / 'runtime-04/native-driver.jsonl'
    native_scenes = []
    offset = 0
    with cases.open('rb') as stream:
        for number, raw in enumerate(stream, 1):
            if b'"scene_window_started"' in raw:
                native_scenes.append({**json.loads(raw), 'raw_line': record(number, offset, raw)})
            offset += len(raw)
    checked([(row['scene'], row['actual_night']) for row in native_scenes] == [('battlefield', True)], native_scenes)
    dungeon_tags = ROOT / 'src/main/resources/data/dynasty/tags/worldgen'
    watchman = dungeon_tags / 'biome/secondary/night_watchman.json'
    swindler = dungeon_tags / 'biome/secondary/swindler.json'
    checked(load(watchman) == load(swindler), 'Road biome tags no longer equal')
    return {
        'stage': 'ARCHIVED_ROAD_CLOCK_AND_GEOMETRY_PAIRING',
        'date_asia_shanghai': DATE,
        'historical_samples': binding(ARCHIVE),
        'older_direct_road_predicate': {
            'record_counts': [{'species': n, 'night_at_direct_callback': t, 'positive_records': count}
                              for (n, t), count in sorted(counts.items())],
            'paired_exact_tick_and_block_pos': paired,
            'last_positive_road_probe_tick': last_probe,
            'limit': 'This log retains only up to three distinct positive positions per species per QA process. '
                     'Repeats across restarts are retained as observations, not independent habitats or population draws.',
        },
        'older_explicit_observation_readbacks': {
            'control_intents': len(intents),
            'intent_records_with_same_tick_server_teleport': len(teleports),
            'requested_night_from_coordinator_poll_true': sum(row['native_night'] for row in intents.values()),
            'first_retained_same_tick_teleport_and_intent': {'teleport': teleports[first_teleport],
                                                           'intent': intents[first_teleport]},
            'night_transition_markers_within_requested_hold_interval': overlapping_transitions,
            'limit': 'Coordinator state may be older than control application. A requested hold duration and '
                     'server teleport do not record subsequent player position, category opening, weighted draw '
                     'or clock for every tick. The sparse night markers record a first transition per process, '
                     'so no marker inside a hold is not proof of daylight throughout.',
        },
        'later_actual_observed_scene': {
            'source': binding(cases), 'runtime_04_windows': native_scenes,
            'limit': 'The actual clock flag in the later trace belongs to the battlefield. It does not cover post house.',
        },
        'same_current_biome_tags': [binding(watchman), binding(swindler)],
        'installed_structure_tag_inputs': [binding(dungeon_tags / 'structure' / name)
                                           for name in ('ecology/roads.json', 'blueprint/military_sites.json')],
        'source': [source(ROOT / HOOKS, [(18, 29), (32, 52)]),
                   source(LIVE_QA, [(62, 74), (80, 87)]), source(COORDINATOR, [(25, 27), (33, 56)])],
        'fixed_minecraft_forge_source': {'archive': binding(MAPPED), 'members': source_ranges(mapped, {
            MC + 'world/level/Level.java': [(369, 375), (595, 600), (758, 775)],
            MC + 'world/level/dimension/DimensionType.java': [(95, 99)],
            MC + 'server/level/ServerLevel.java': [(286, 293)],
        })},
        'clock_conclusion': 'The production gate calls isDay. It uses skyDarken in the ordinary Overworld, '
                            'including rain and rain-scaled thunder. Raw getDayTime modulo 24000 is insufficient. '
                            'At maximum sun term the source gives skyDarken 0 in clear weather and 5 at fully '
                            'developed rain and thunder. This is a source calculation, not a newly observed storm.',
        'missing_join': 'A future qualified post-house window needs same-tick Level.isDay or skyDarken, '
                        'native category opportunity and actual species selection/result at a matching block. '
                        'Separate the observed non-disk join from later same-object and saved UUID evidence.',
        'formal_credit_added': 0, 'native_credit_added': 0, 'game_or_java_starts': 0,
    }


def soul_trap_receipt(mapped):
    meta = DIVINE / 'source.json'
    tree_path = DIVINE / 'tree.json'
    metadata, tree = load(meta), load(tree_path)
    revision = '3cebbbe867d743c456106971430665ee8e1a1de2'
    checked(metadata['repo'] == 'DivineRPG/DivineRPG' and metadata['sha'] == tree['sha'] == revision
            and tree['truncated'] is False, 'Unexpected DivineRPG snapshot')
    entries = {row['path']: row for row in tree['tree']}
    references = {}
    for filename, spans in {
        'DivineRPG.java': [(19, 28), (44, 57)],
        'registries/AttachmentRegistry.java': [(20, 25)],
        'registries/BlockRegistry.java': [(945, 949)],
        'blocks/base/BlockModSoulTrap.java': [(11, 20)],
        'events/SpawnEvents.java': [(18, 23), (60, 68)],
    }.items():
        p = 'src/main/java/divinerpg/' + filename
        absolute = DIVINE / p
        raw = absolute.read_bytes()
        blob = sha1(f'blob {len(raw)}\0'.encode() + raw).hexdigest()
        checked(blob == entries[p]['sha'] and len(raw) == entries[p]['size'], p)
        references[p] = {**source(absolute, spans), 'git_blob_sha1': blob}
    arbitration = ROOT / 'build/cod4-ecology-forge-spawn-placement-arbitration-20261120/source-candidate.json'
    old_dedup = load(arbitration)
    ledger = {row['id']: row['semantic_key'] for row in load(LEDGER)['accepted']}
    return {
        'stage': 'FIXED_EXTERNAL_SOURCE_CANDIDATE_NO_RUNTIME_RECEIPT',
        'date_asia_shanghai': DATE,
        'repository': metadata['repo'], 'revision': revision,
        'source_metadata': binding(meta), 'commit_tree': binding(tree_path), 'source': references,
        'behavior': [
            'DivineRPG registers a block called soul_trap, an integer attachment with Codec.INT serialization '
            'and an explicit game-bus placement listener.',
            'Block onPlace increments the containing LevelChunk attachment. onRemove decrements it. '
            'The shown methods have no explicit reconciliation scan, state-equality guard or lower bound.',
            'The listener needs a real ServerLevel, one of NATURAL, STRUCTURE, PATROL, and a strictly positive '
            'attachment in the chunk containing the effective attempt position. It requests Result.FAIL '
            'without filtering species or category.',
            'A candidate in an adjacent chunk reads that chunk attachment. Already admitted entities '
            'are outside these callbacks. Default zero and serialization intent are shown by the pinned code.',
        ],
        'loader_boundary': 'This archived code imports NeoForge and is not a dependency of Dynasty Forge 1.20.1. '
                           'The matching NeoForge runtime and properties are absent in this source snapshot. '
                           'The source establishes the listener request, not whether every named spawn route '
                           'fires that loader event, whether another listener overrides FAIL, or an observed save/reload.',
        'dynasty_related_call_site': {'archive': binding(MAPPED), 'members': source_ranges(mapped, {
            MC + 'world/level/NaturalSpawner.java': [(208, 225)],
            MC + 'world/entity/SpawnPlacements.java': [(63, 67)],
            FORGE + 'event/ForgeEventFactory.java': [(202, 207)],
        })},
        'semantic_dedup_review_entry_points': {
            'forge_arbitration_only': {'receipt': binding(arbitration), 'semantic_key': old_dedup['semantic_key'],
                                       'difference': 'The old receipt describes event arbitration. The proposed '
                                                     'policy is a block-lifecycle-maintained chunk inhibition '
                                                     'counter used as the input to that event.'},
            'accepted': {key: ledger[key] for key in ('EA-0007', 'EA-0031', 'EA-0039', 'EA-0059', 'EA-0071')},
            'difference': 'Those accepted implementations use configured habitats, actor counts and '
                          'replenishment, runtime spawn budgets, participant warning state or material-related '
                          'block storage. This candidate uses a serialized count of installed blockers in '
                          'the selected candidate chunk as the final placement policy.',
        },
        'applicability': 'Record the low-priority default and result-at-observation independently when a target '
                         'placement callback is reached. A chunk-level external veto would be downstream of '
                         'weighted selection. No DivineRPG veto has been attributed to a Dynasty archived attempt.',
        'formal_credit_added': 0, 'native_credit_added': 0, 'game_or_java_starts': 0,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--verify', action='store_true')
    args = parser.parse_args()
    checked(binding(MAPPED)['sha256'] == ARCHIVE_DIGESTS[MAPPED], MAPPED)
    with ZipFile(MAPPED) as mapped:
        receipts = ((ROAD_OUTPUT, road_receipt(mapped)), (SOUL_OUTPUT, soul_trap_receipt(mapped)))
    for path, receipt in receipts:
        body = json.dumps(receipt, indent=2, ensure_ascii=False) + '\n'
        if args.verify:
            checked(path.read_text() == body, path)
            print('Verified', path.relative_to(ROOT))
        else:
            with path.open('x', encoding='utf-8') as stream:
                stream.write(body)
            print('Wrote', path.relative_to(ROOT))


if __name__ == '__main__':
    main()
