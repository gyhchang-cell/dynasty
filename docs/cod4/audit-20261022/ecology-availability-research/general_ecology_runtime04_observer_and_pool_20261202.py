"""Determine what the loaded runtime-04 helper and potential-spawn mixins could record."""

import argparse
from hashlib import sha256
import json
from zipfile import ZipFile

from general_ecology_gap_audit_20261129 import AUDIT, MAPPED, PRIVATE, ROOT, binding, checked
from general_ecology_native_callsite_map_20261202 import load_decoder
from general_ecology_observed_phase_boundaries_20261202 import DATE, load
from general_ecology_private_jar_birth_inputs_20261202 import LAUNCH
from general_ecology_runtime04_six_candidate_trace_20261202 import OUTPUT as SIX_TRACE, RUNTIME
from general_fixed_ecology_references_20261129 import ARCHIVE_DIGESTS, FORGE, MC, source_ranges
from general_oil_historical_field_join_20261129 import record


OUTPUT = AUDIT / 'general-ecology-runtime04-loaded-observer-and-potential-pool-20261202.json'
HELPER = 'mods/dynasty-ecology-native-acceptance-1.4.0.jar'
MODERNFIX = 'mods/modernfix-forge-5.27.83+mc1.20.1.jar'
RADIUM = 'mods/radium-mc1.20.1-0.12.4+git.26c9d8e.jar'
MFX = 'org/embeddedt/modernfix/common/mixin/perf/potential_spawns_alloc/'
LITHIUM = 'me/jellysquid/mods/lithium/mixin/collections/mob_spawning/'
HELPER_NS = 'com/dynasty/ecologyqa/'


def released_methods(archive, decoder, path, selection):
    payload = archive.read(path + '.class')
    candidates = decoder(payload, set(selection))['selected_methods']
    result = []
    for method in candidates:
        offsets = selection[method['name']]
        instructions = [row for row in method['instructions'] if offsets is None or row['pc'] in offsets]
        checked(offsets is None or set(offsets) == {ins['pc'] for ins in instructions}, (path, method['name']))
        result.append({'method': method['name'], 'descriptor': method['descriptor'],
                       'code_sha256': method['Code_attribute_sha256'], 'selected_instructions': instructions})
    return {'class_member': path + '.class', 'member_sha256': sha256(payload).hexdigest(), 'methods': result}


def read_mixins(archive, decoder, name):
    if name == MODERNFIX:
        classes = {
            MFX + 'ForgeEventFactoryMixin': {'reuseOldList': None},
            MFX + 'PotentialSpawnsMixin': {
                'avoidListAlloc2': None, 'avoidListAlloc3': None, 'initializeSmartLists': None,
                'mfix$populateList': None,
            },
        }
    elif name == RADIUM:
        classes = {
            LITHIUM + 'ForgeEventFactoryMixin': {'reusePoolIfPossible': None},
            LITHIUM + 'PoolMixin': {'init': None, 'm_146338_': None},
            LITHIUM + 'PotentialSpawnsEventMixin': {'onAdd': None, 'onRemove': None, 'radium$wasListModified': None},
            LITHIUM + 'SpawnSettingsMixin': {'reinit': None},
        }
    else:
        classes = {
            HELPER_NS + 'NativeSceneDriver': {
                'finalized': (7, 10, 17, 20, 26, 31, 36, 39, 46, 49),
                'lambda$finalized$3': None,
                'joined': (17, 20, 24, 27, 30, 37, 40, 45, 50, 76, 79, 83),
                'tick': (109, 139, 155, 192, 298),
            },
            HELPER_NS + 'observer/EcologyOpportunityObserver': {
                'placementCheck': (19, 22, 25, 29, 32, 35, 38, 42, 45, 56, 66, 76, 87),
                'lambda$placementCheck$0': None,
                'finalizeSpawn': (13, 16, 19, 22, 26, 29, 32, 48, 51, 72, 82, 90),
                'lambda$finalizeSpawn$2': None,
                'join': (23, 26, 31, 34, 38, 42, 47, 51, 54, 57, 61, 86, 89),
                'tick': (95,),
            },
        }
    return [released_methods(archive, decoder, p, methods) for p, methods in classes.items()]


def capture_debug_witnesses(directory):
    path = directory / 'logs/debug.log'
    signatures = {
        'qa_coremod_class_transformation': 'Transforming net/minecraft/world/level/NaturalSpawner',
        'qa_native_loop_injection': 'Mixing NativeSpawnLoopMixin from ecology-native-qa.mixins.json',
        'qa_category_injection': 'Mixing NativeCategoryGateMixin from ecology-native-qa.mixins.json',
        'qa_local_injection': 'Mixing NativeLocalGateMixin from ecology-native-qa.mixins.json',
        'modernfix_event_factory': 'Mixing perf.potential_spawns_alloc.ForgeEventFactoryMixin from modernfix',
        'modernfix_potential_spawns': 'Mixing perf.potential_spawns_alloc.PotentialSpawnsMixin from modernfix',
        'radium_event_factory': 'Mixing collections.mob_spawning.ForgeEventFactoryMixin from lithium',
        'radium_potential_spawns': 'Mixing collections.mob_spawning.PotentialSpawnsEventMixin from lithium',
        'radium_weighted_list': 'Mixing collections.mob_spawning.PoolMixin from lithium',
        'radium_spawn_settings': 'Mixing collections.mob_spawning.SpawnSettingsMixin from lithium',
    }
    anchors = {k: [] for k in signatures}
    offset = 0
    with path.open('rb') as stream:
        for line, raw in enumerate(stream, 1):
            for key, token in signatures.items():
                if token.encode() in raw:
                    anchors[key].append({'raw': record(line, offset, raw), 'display': raw.decode().rstrip()})
            offset += len(raw)
    checked(all(anchors.values()), path)
    return {'file': binding(path), 'matched_raw_debug_lines': anchors}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--verify', action='store_true')
    args = parser.parse_args()
    host = PRIVATE
    launch = load(LAUNCH)
    outcome = RUNTIME / 'outcome.json'
    checked(launch['final_private_files_sha256'][HELPER] == load(outcome)['helper_sha256'], outcome)
    decoder = load_decoder()
    classes = {}
    for jar in (HELPER, MODERNFIX, RADIUM):
        path = host / jar
        checked(path.resolve() == path, path)
        bound = binding(path)
        checked(bound['sha256'] == launch['final_private_files_sha256'][jar], path)
        with ZipFile(path) as archive:
            classes[jar] = {'jar': bound, 'inspected_classes': read_mixins(archive, decoder, jar)}
    forge_pin = binding(MAPPED)
    checked(forge_pin['sha256'] == ARCHIVE_DIGESTS[MAPPED], MAPPED)
    with ZipFile(MAPPED) as archive:
        forge = source_ranges(archive, {
            FORGE + 'event/ForgeEventFactory.java': [(978, 984)],
            FORGE + 'event/level/LevelEvent.java': [(140, 158), (180, 205)],
            MC + 'world/level/NaturalSpawner.java': [(152, 180), (252, 264)],
        })
    receipt = {
        'stage': 'RUNTIME_04_MATCHED_PACK_TRANSFORM_AND_OBSERVER_COMPILATION_BOUNDARY',
        'date_asia_shanghai': DATE,
        'runtime_outcome': binding(outcome), 'private_launch_pin': binding(LAUNCH),
        'target_crosswalk': binding(SIX_TRACE),
        'retained_runtime_debug': capture_debug_witnesses(host),
        'sealed_private_artifact_members': classes,
        'native_source_before_pack_transform': {'archive': forge_pin, 'members': forge},
        'observer_scope': [
            'The compile20 driver queues a NATURAL finalization only with an exact NaturalSpawner class '
            'in its stack. The passive observer uses a substring filter. The crosswalk applies the stronger '
            'verified m_47038_ method test to the raw frame, which both observed zombie records satisfy.',
            'The actual compile20 driver refuses canceled, disk-restored or unpaired joins and separately '
            'reads the same object out of ServerLevel by UUID later. The passive count is downstream of '
            'selection, after distance, membership and placement-type checks. It cannot see draws or '
            'refusals that happen before the Forge placement callback.',
            'There is no per-attempt weighted-table capture in the six target records. No listed event '
            'proves that later entity or world writes occurred for those targets.',
        ],
        'pool_scope': [
            'Raw class-load debug statements name both ModernFix and Radium on ForgeEventFactory and '
            'PotentialSpawns. Radium also mixes into the weighted list and biome spawn settings.',
            'ModernFix lazily initializes list copies, then can reuse the original weighted list if its '
            'selection path sees the same backing list. Radium records add/remove changes and can '
            'return the original pool when its modification flag is false.',
            'Those paths concern candidate list handling. Their packaged bodies and observed class-load '
            'markers do not expose actual candidate weights, event cancellation or returned rows for '
            'the six in runtime-04. No cause is attributed to either mod. The logged CREATURE gate '
            'closures occur before the target weighted draw.',
        ],
        'formal_credit_added': 0, 'new_births': 0, 'game_or_java_starts': 0,
    }
    text = json.dumps(receipt, indent=2, ensure_ascii=False) + '\n'
    if args.verify:
        checked(OUTPUT.read_text() == text, OUTPUT)
        print('Verified', OUTPUT.relative_to(ROOT))
    else:
        with OUTPUT.open('x', encoding='utf-8') as stream:
            stream.write(text)
        print('Wrote', OUTPUT.relative_to(ROOT))


if __name__ == '__main__':
    main()
