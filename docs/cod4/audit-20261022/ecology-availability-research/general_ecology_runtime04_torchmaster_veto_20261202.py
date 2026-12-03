"""Bind the late spawn veto to the actual runtime-04 capability and filter configuration."""

import argparse
import importlib.util
import json
import tomllib
from zipfile import ZipFile

from general_ecology_gap_audit_20261129 import AUDIT, MAPPED, PRIVATE, binding, checked, ranges
from general_ecology_observed_phase_boundaries_20261202 import DATE, load
from general_ecology_private_jar_birth_inputs_20261202 import LAUNCH, OUTPUT as PACK
from general_ecology_runtime04_release_habitat_branches_20261202 import switch_decoder
from general_ecology_runtime04_observer_and_pool_20261202 import released_methods
from general_ecology_runtime04_registry_and_tags_20261202 import OUTPUT as REGISTRY
from general_ecology_saved_origin_join_20261202 import MAPPING, NBT_READER, SIX
from general_fixed_ecology_references_20261129 import ARCHIVE_DIGESTS, FORGE, MC, source_ranges
from general_oil_historical_field_join_20261129 import record


OUTPUT = AUDIT / 'general-ecology-runtime04-torchmaster-finalize-veto-20261202.json'
JAR = 'mods/torchmaster-20.1.9.jar'
CONFIG = 'config/torchmaster.toml'
CAP = 'data/capabilities.dat'
NAMESPACE = 'net/xalcon/torchmaster/'
LIGHT = 'common/logic/entityblocking/'
HANDLER = LIGHT + 'EntityBlockingEventHandler'
REGISTRY_CONTAINER = LIGHT + 'LightsRegistryCapability$RegistryContainer'


def debug_records():
    path = PRIVATE / 'logs/debug.log'
    tokens = {
        'subscription': b'EntityBlockingEventHandler to FORGE',
        'config_read': b'Loaded TOML config file ',
        'mega_torch_filters': b'Applying mega torch entity block list overrides',
        'dread_lamp_filters': b'Applying dread lamp entity block list overrides',
    }
    hits = {name: [] for name in tokens}
    offset = 0
    with path.open('rb') as stream:
        for number, raw in enumerate(stream, 1):
            for name, token in tokens.items():
                if token in raw and (name != 'config_read' or CONFIG.encode() in raw):
                    hits[name].append(record(number, offset, raw))
            offset += len(raw)
    checked(all(hits.values()), path)
    return {'file': binding(path), 'anchors': hits}


def inspect_jar(path):
    decode = switch_decoder()
    selection = {
        HANDLER: {
            'isNaturalSpawn': None, 'isIntentionalSpawn': (8, 88, 90),
            'onFinalizeSpawn': (85, 96, 106, 125, 135, 154, 191, 194, 198, 201, 205, 206, 210, 211),
            'shouldBlockEntity': (6, 9, 14, 22, 26),
            'lambda$shouldBlockEntity$0': (3,), 'onWorldAttachCapabilityEvent': (5, 8, 14, 21),
        },
        HANDLER + '$1': {'<clinit>': (135, 141, 143, 151, 157, 159, 167, 173, 175)},
        LIGHT + 'LightsRegistryCapability': {'serializeNBT': None, 'deserializeNBT': None},
        REGISTRY_CONTAINER: {
            'serializeNBT': None, 'deserializeNBT': None,
            'shouldBlockEntity': (1, 14, 19, 49, 54, 57, 58, 62, 63),
        },
        'Torchmaster': {'postInit': (0, 3, 6, 9, 28, 49, 68, 89)},
        'compat/VanillaCompat': {
            'registerTorchEntities': (0, 33, 38, 44, 49),
            'registerDreadLampEntities': (0, 33, 38, 44, 49),
            'lambda$registerTorchEntities$2': None, 'lambda$registerDreadLampEntities$6': None,
        },
        LIGHT + 'megatorch/MegatorchEntityBlockingLight': {'shouldBlockEntity': (0, 10, 16, 41, 53)},
        LIGHT + 'dreadlamp/DreadLampEntityBlockingLight': {'shouldBlockEntity': (0, 10, 16, 41, 53)},
    }
    with ZipFile(path) as archive:
        bodies = {name: released_methods(archive, decode, NAMESPACE + name, methods)
                  for name, methods in selection.items()}
    index = {}
    for name, body in bodies.items():
        for method in body['methods']:
            # Ignore synthetic bridge overloads. Keep their code hashes in the receipt.
            if method['descriptor'] in {'()Lnet/minecraft/nbt/Tag;', '(Lnet/minecraft/nbt/Tag;)V'}:
                continue
            index[name, method['method']] = {row['pc']: row for row in method['selected_instructions']}
    handler = index[HANDLER, 'onFinalizeSpawn']
    checked([handler[pc]['resolved']['name'] for pc in (191, 198, 201, 206, 211)] ==
            ['shouldBlockEntity', 'DENY', 'setResult', 'setSpawnCancelled', 'setCanceled']
            and handler[194]['target'] == 241
            and handler[205]['opcode'] == handler[210]['opcode'] == 'iconst_1', handler)
    attach = index[HANDLER, 'onWorldAttachCapabilityEvent']
    checked((attach[5]['resolved'], attach[8]['resolved']) == ('torchmaster', 'registry'), attach)
    switch = index[HANDLER + '$1', '<clinit>']
    checked(switch[135]['resolved']['name'] == 'NATURAL' and switch[141]['bytes'] == '1009'
            and index[HANDLER, 'isNaturalSpawn'][8]['cases']['9'] == 88
            and index[HANDLER, 'isIntentionalSpawn'][8]['cases']['9'] == 90, switch)
    deserializer = index[REGISTRY_CONTAINER, 'deserializeNBT']
    blocker = index[REGISTRY_CONTAINER, 'shouldBlockEntity']
    checked(deserializer[4]['resolved']['name'] == 'clear' and deserializer[29]['target'] == 176
            and deserializer[140]['resolved']['name'] == 'put'
            and blocker[19]['target'] == 62 and blocker[62]['opcode'] == 'iconst_0', REGISTRY_CONTAINER)
    return bodies


def mapped_filter_and_storage():
    raw = MAPPING.read_bytes()
    lines = raw.splitlines()
    identifiers = {}
    for srg, mapped in ((b'm_20674_', b'getCategory'), (b'm_21609_', b'isFriendly')):
        matches = [n for n, line in enumerate(lines, 1) if srg + b' ' in line and mapped in line]
        checked(len(matches) == 1, (srg, mapped, matches))
        identifiers[mapped.decode()] = ranges(raw, [(matches[0], matches[0])])
    pinned = binding(MAPPED)
    checked(pinned['sha256'] == ARCHIVE_DIGESTS[MAPPED], MAPPED)
    with ZipFile(MAPPED) as archive:
        source = source_ranges(archive, {
            MC + 'world/entity/MobCategory.java': [(4, 14), (26, 30), (44, 47)],
            MC + 'server/level/ServerLevel.java': [(1418, 1425)],
            FORGE + 'common/util/LevelCapabilityData.java': [(12, 40)],
        })
    return {'archive': pinned, 'source': source, 'mapping': binding(MAPPING), 'identifiers': identifiers}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--verify', action='store_true')
    args = parser.parse_args()
    launch = load(LAUNCH)
    jar, config = [binding(PRIVATE / path) for path in (JAR, CONFIG)]
    for relative, actual in ((JAR, jar), (CONFIG, config)):
        checked(actual['sha256'] == launch['final_private_files_sha256'][relative], relative)
    settings = tomllib.loads((PRIVATE / CONFIG).read_text())['General']
    requested_settings = {'blockOnlyNaturalSpawns': True, 'aggressiveSpawnChecks': False,
                          'logSpawnChecks': False, 'megaTorchRadius': 64, 'dreadLampRadius': 64,
                          'megaTorchEntityBlockListOverrides': [], 'dreadLampEntityBlockListOverrides': []}
    checked({key: settings[key] for key in requested_settings} == requested_settings, CONFIG)
    capability_file = PRIVATE / 'saves/ecology-checkpoint' / CAP
    capability = binding(capability_file)
    checked(capability['sha256'] == launch['world_files_sha256'][CAP], capability_file)
    spec = importlib.util.spec_from_file_location('torchmaster_capability_nbt', NBT_READER)
    nbt = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(nbt)
    saved = nbt.read(capability_file)
    checked(saved['data'] == {'torchmaster:registry': {}}, capability_file)
    result = {
        'stage': 'RUNTIME_04_PINNED_TORCHMASTER_FINALIZE_SPAWN_VETO_AND_CAPABILITY_BOUNDARY',
        'date_asia_shanghai': DATE,
        'launch_manifest': binding(LAUNCH), 'release_birth_registrations': binding(PACK),
        'saved_registry_and_candidate_tags': binding(REGISTRY),
        'jar': jar, 'config': config, 'rules': requested_settings,
        'capability': {'retained_final_file': capability, 'matches_prelaunch_digest': True,
                       'nbt_root': saved, 'snapshot_light_rows': 0,
                       'dimensions_claimed': ['minecraft:overworld']},
        'debug': debug_records(), 'classes': inspect_jar(PRIVATE / JAR),
        'mapped_filter_and_storage': mapped_filter_and_storage(),
        'affected_targets_if_a_matching_light_is_present': sorted(SIX),
        'result': [
            'The ordinary fresh NATURAL path is eligible for the Forge FinalizeSpawn veto after selection, '
            'geometry and placement. A matching active light sets DENY, the mob spawn-cancelled bit and the '
            'event-cancelled flag. The sealed pack really loaded the handler and its configured filters.',
            'Dread Lamp default accepts friendly non-MISC registry types, which includes the six sealed '
            'CREATURE registrations. Mega Torch default accepts non-friendly types. Both use a per-axis '
            'configured cube, and the pinned settings specify 64 blocks and empty override lists.',
            'The actual Overworld capability serializes a registry keyed by lights. Its prelaunch SHA-256 is '
            'identical to the retained final file, which has an empty torchmaster:registry. There are no '
            'persisted light entries to test against any of the six positions at those saved boundaries.',
            'The handler examines the live registry during the call. These saved boundaries cannot rule out '
            'unsaved in-memory changes, entries lacking a serializer, or changes in another handler. '
            'Per-spawn debug logging was disabled and there is no exact call/decision record for a target.',
        ],
        'scope_guard': {'native_births_observed': '24/30', 'same_uuid_pickup_observed': '9/10',
                        'reference_credit': 0, 'production_or_runtime_changes': False},
    }
    rendered = json.dumps(result, indent=2, ensure_ascii=False) + '\n'
    if args.verify:
        checked(OUTPUT.read_text() == rendered, OUTPUT)
    else:
        with OUTPUT.open('x') as stream:
            stream.write(rendered)
    print('verified Torchmaster late veto path and identical empty saved Overworld capability')


if __name__ == '__main__':
    main()
