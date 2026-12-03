"""Check compiler-level references to candidate-spawn events in the sealed private pack."""

import argparse
from collections import Counter
from hashlib import sha256
import io
import json
from zipfile import ZipFile

from general_ecology_gap_audit_20261129 import AUDIT, ROOT, binding, checked
from general_ecology_observed_phase_boundaries_20261202 import DATE, load
from general_ecology_runtime04_observer_and_pool_20261202 import OUTPUT as TRANSFORMS, released_methods
from general_ecology_runtime04_registry_and_tags_20261202 import OUTPUT as REGISTRY
from general_ecology_runtime04_release_habitat_branches_20261202 import switch_decoder


OUTPUT = AUDIT / 'general-ecology-runtime04-candidate-event-adapter-screen-20261202.json'
SPAWN_EVENT = b'net/minecraftforge/event/level/LevelEvent$PotentialSpawns'
PLACEMENT_EVENT = b'net/minecraftforge/event/entity/living/MobSpawnEvent$SpawnPlacementCheck'
PLACEMENT_REGISTER = b'net/minecraftforge/event/entity/SpawnPlacementRegisterEvent'
PUZZLES_API = b'fuzs/puzzleslib/api/event/v1/level/GatherPotentialSpawnsCallback'
ARCHITECTURY_API = b'dev/architectury/registry/level/biome/BiomeModifications'
BALM_API = b'net/blay09/mods/balm/api/world/BalmWorldGen'
TOKENS = {
    'forge_candidate_event': SPAWN_EVENT, 'forge_placement_return_event': PLACEMENT_EVENT,
    'forge_placement_registration_event': PLACEMENT_REGISTER,
    'puzzles_candidate_adapter': PUZZLES_API, 'architectury_biome_bridge': ARCHITECTURY_API,
    'balm_worldgen_bridge': BALM_API,
}
ADAPTERS = {
    'balm-forge-1.20.1-7.3.43.jar': (61, {
        'net/blay09/mods/balm/forge/world/BalmBiomeModifier': {'modify': None},
        'net/blay09/mods/balm/forge/world/ForgeBalmWorldGen': {'modifyBiome': None, 'lambda$modifyBiome$1': None},
    }),
    'architectury-9.2.14-forge.jar': (60, {
        'dev/architectury/registry/level/biome/forge/BiomeModificationsImpl$BiomeModifierImpl': {'modify': None},
        'dev/architectury/registry/level/biome/forge/BiomeModificationsImpl$MutableSpawnSettingsBuilderWrapped': {
            'addSpawn': None, 'removeSpawns': None,
        },
    }),
    'PuzzlesLib-v8.1.33-1.20.1-Forge.jar': (61, {
        'fuzs/puzzleslib/impl/event/ForgeEventInvokerRegistryImpl': {
            'lambda$registerEventHandlers$93': None, 'lambda$registerEventHandlers$92': None,
        },
        'fuzs/puzzleslib/impl/event/PotentialSpawnsList': {'add': None, 'remove': None},
    }),
}


def walk(archive, lineage, stats, references, tokens=TOKENS):
    for member in sorted(archive.namelist()):
        if member.lower().endswith('.jar'):
            stats['nested_jars'] += 1
            with ZipFile(io.BytesIO(archive.read(member))) as jar:
                walk(jar, (*lineage, member), stats, references, tokens)
        if not member.endswith('.class'):
            continue
        stats['class_members'] += 1
        raw = archive.read(member)
        matches = [name for name, token in tokens.items() if token in raw]
        if matches:
            references.append({'jar_and_nested_path': lineage, 'class_member': member,
                               'member_sha256': sha256(raw).hexdigest(), 'symbol_names': matches})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--verify', action='store_true')
    args = parser.parse_args()
    registry = load(REGISTRY)
    exact = registry['exact_outer_private_jars']
    offsets = []
    stats = Counter()
    references = []
    for pin in exact:
        f = ROOT / pin['path']
        checked(f.resolve() == f and binding(f) == pin, pin)
        with ZipFile(f) as archive:
            walk(archive, (f.name,), stats, references)
            if f.name in ADAPTERS:
                version, classes = ADAPTERS[f.name]
                decoder = switch_decoder(version)
                entries = [released_methods(archive, decoder, name, methods) for name, methods in classes.items()]
                offsets.append({'jar': pin, 'compiled_adapter_methods': entries})
    checked(len(exact) == 86 and stats['nested_jars'] == 54 and len(offsets) == len(ADAPTERS), (stats, exact))
    counts = Counter((name, m['jar_and_nested_path'][0]) for m in references for name in m['symbol_names'])
    placement = {jar for (name, jar), count in counts.items() if name == 'forge_placement_return_event'}
    potential = {jar for (name, jar), count in counts.items() if name == 'forge_candidate_event'}
    checked(placement == {'dynasty-ecology-native-acceptance-1.4.0.jar'}
            and potential == {
                'PuzzlesLib-v8.1.33-1.20.1-Forge.jar',
                'modernfix-forge-5.27.83+mc1.20.1.jar',
                'radium-mc1.20.1-0.12.4+git.26c9d8e.jar',
            }, (placement, potential))
    receipt = {
        'stage': 'RUNTIME04_PACK_DIRECT_CANDIDATE_AND_PLACEMENT_SYMBOL_SCREEN',
        'date_asia_shanghai': DATE,
        'input_inventory': binding(REGISTRY), 'loaded_mixin_witnesses': binding(TRANSFORMS),
        'outer_private_jar_count': len(exact), 'scanned': dict(stats),
        'references_by_outer_class_archive': [
            {'symbol': name, 'jar': jar, 'classes': n} for (name, jar), n in sorted(counts.items())
        ],
        'matching_class_members': references, 'adapter_class_methods': offsets,
        'observations': [
            'Only the private QA helper directly references the Forge SpawnPlacementCheck return event '
            'type in the scanned mod jars. In the scanned jars the PotentialSpawns type is referenced by '
            'PuzzlesLib, ModernFix and Radium. The fixed native Forge libraries are the event producers '
            'and were handled separately.',
            'PuzzlesLib adapts Forge PotentialSpawns into a callback with a list backed by add/remove logic. '
            'Finding the bridge does not prove an actual client callback is registered for these species.',
            'Balm biome modification runs in ADD and delegates to feature generation settings in the '
            'inspected modifier path. Architectury serializes an entry with a codec name containing none, '
            'but its modifier executes phase-specific registered consumers and can wrap spawn add/remove.',
            'This is a bounded class-byte reference screen. It cannot exclude reflection, indirect event '
            'registration or runtime transformation interactions. The packed adapter capabilities do not '
            'provide a logged final list, species draw or placement response for any of the six.',
        ],
        'births': [24, 30], 'same_uuid_pickups': [9, 10],
        'new_births': 0, 'formal_credit_added': 0, 'game_or_java_starts': 0,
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
