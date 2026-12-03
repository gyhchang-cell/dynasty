"""Check exact fresh-entity join boundaries downstream of the six-species spawn predicate."""

import argparse
from collections import Counter
from hashlib import sha256
import json
from zipfile import ZipFile

from general_ecology_gap_audit_20261129 import AUDIT, MAPPED, ROOT, binding, checked
from general_ecology_observed_phase_boundaries_20261202 import DATE, load
from general_ecology_runtime04_candidate_event_adapters_20261202 import walk
from general_ecology_runtime04_position_finalize_listeners_20261202 import OUTPUT as LISTENERS
from general_ecology_runtime04_registry_and_tags_20261202 import OUTPUT as REGISTRY
from general_ecology_runtime04_release_habitat_branches_20261202 import switch_decoder
from general_ecology_runtime04_same_uuid_saved_controls_20261202 import OUTPUT as LIVE_SAVED
from general_fixed_ecology_references_20261129 import ARCHIVE_DIGESTS, FORGE, MC, source_ranges


OUTPUT = AUDIT / 'general-ecology-runtime04-join-veto-boundaries-20261202.json'
ARCHITECTURY = 'architectury-9.2.14-forge.jar'
BALM = 'balm-forge-1.20.1-7.3.43.jar'
PUZZLES = 'PuzzlesLib-v8.1.33-1.20.1-Forge.jar'
FTB = 'ftb-ultimine-forge-2001.1.8.jar'
DYNASTY = 'dynasty-1.4.0.jar'
LOOTR = 'lootr-forge-1.20-0.7.35.94.jar'
TORCH = 'torchmaster-20.1.9.jar'
TOKENS = {
    'architectury_entity_add': b'dev/architectury/event/events/common/EntityEvent$Add',
    'balm_entity_added': b'net/blay09/mods/balm/api/event/EntityAddedEvent',
    'puzzles_server_entity_load_v2': b'fuzs/puzzleslib/api/event/v1/entity/ServerEntityLevelEvents$LoadV2',
}
JOIN_DESC = '(Lnet/minecraftforge/event/entity/EntityJoinLevelEvent;)V'


def inspect(archive, class_name, name, offsets, tests, descriptor=None):
    path = class_name + '.class'
    raw = archive.read(path)
    decode = switch_decoder(int.from_bytes(raw[6:8], 'big'))
    exact, = (method for method in decode(raw, {name})['selected_methods']
              if descriptor is None or method['descriptor'] == descriptor)
    rows = {row['pc']: row for row in exact['instructions']}
    for pc, want in tests.items():
        row = rows[pc]
        found = row.get('resolved', row.get('target', row['opcode']))
        checked((found.get('name') if isinstance(found, dict) else found) == want, (path, row))
    return {
        'class_member': path, 'member_sha256': sha256(raw).hexdigest(), 'method': name,
        'descriptor': exact['descriptor'], 'code_sha256': exact['Code_attribute_sha256'],
        'instructions': [rows[pc] for pc in sorted(set(offsets) | tests.keys())],
    }


def verify_join_paths(paths):
    records = {}
    with ZipFile(paths[DYNASTY]) as arc:
        records[DYNASTY] = [
            inspect(arc, 'com/dynasty/army/ArmyEncounters', 'restored', (15, 25, 35, 58, 65, 88),
                    {19: 'ArmyCommander', 29: 'ArmyEncounter', 93: 'setCanceled'}),
            inspect(arc, 'com/dynasty/cod3/BossDeathState', 'join', (49, 59, 68, 73, 76, 112),
                    {42: 'entries', 63: 'Cleaned', 73: 'setCanceled'}),
            inspect(arc, 'com/dynasty/entity/ImperialPatrolPopulation', 'onLoad', (4, 61, 85, 88),
                    {1: 'loadedFromDisk', 58: 'com/dynasty/entity/ImperialSoldier', 93: 'setCanceled'}),
            inspect(arc, 'com/dynasty/worldevent/DynastyWorldEventManager', 'joined', (29, 64, 71, 99, 121, 158),
                    {24: 'DynastyWorldEvent', 94: 'containsKey', 163: 'setCanceled'}),
        ]
    with ZipFile(paths[LOOTR]) as arc:
        records[LOOTR] = [inspect(arc, 'noobanidus/mods/lootr/event/HandleCart', 'onEntityJoin', (51, 66, 203),
                                  {48: 'net/minecraft/world/entity/vehicle/MinecartChest', 173: 'setCanceled'})]
    with ZipFile(paths[TORCH]) as arc:
        records[TORCH] = [inspect(arc, 'net/xalcon/torchmaster/compat/MCARebornCompat', 'onEntityJoinLevel',
                                  (7, 14, 37, 46, 73), {32: 'mca:male_zombie_villager',
                                                        41: 'mca:female_zombie_villager', 136: 'setCanceled'})]
    with ZipFile(paths[ARCHITECTURY]) as arc:
        records[ARCHITECTURY] = [inspect(arc, 'dev/architectury/event/forge/EventHandlerImplCommon',
                                        'event', (12, 16, 27), {0: 'ADD', 24: 'isFalse', 32: 'setCanceled'},
                                        JOIN_DESC)]
    with ZipFile(paths[BALM]) as arc:
        records[BALM] = [inspect(arc, 'net/blay09/mods/balm/forge/event/ForgeBalmCommonEvents',
                                 'lambda$registerEvents$56', (26,), {19: 'fireEventHandlers', 23: 'isCanceled',
                                                                      31: 'setCanceled'})]
    with ZipFile(paths[PUZZLES]) as arc:
        records[PUZZLES] = [inspect(arc, 'fuzs/puzzleslib/impl/event/ForgeEventInvokerRegistryImpl',
                                    'lambda$registerEventHandlers$55', (35, 42, 45),
                                    {27: 'onEntityLoad', 32: 'isInterrupt', 61: 'setCanceled'})]
    with ZipFile(paths[FTB]) as arc:
        cls = 'dev/ftb/mods/ftbultimine/FTBUltimine'
        records[FTB] = [
            inspect(arc, cls, '<init>', (214,), {210: 'ADD', 219: 'register'}),
            inspect(arc, cls, 'entityJoinedWorld', (4, 18, 69),
                    {15: 'net/minecraft/world/entity/item/ItemEntity',
                     66: 'net/minecraft/world/entity/ExperienceOrb',
                     54: 'interruptFalse', 96: 'interruptFalse', 100: 'pass'}),
        ]
    return records


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--verify', action='store_true')
    args = parser.parse_args()
    pins = load(REGISTRY)['exact_outer_private_jars']
    paths, raw, stats = {}, [], Counter()
    for pin in pins:
        path = ROOT / pin['path']
        checked(path.resolve() == path and binding(path) == pin, path)
        paths[path.name] = path
        with ZipFile(path) as arc:
            walk(arc, (path.name,), stats, raw, TOKENS)
    checked(len(pins) == 86 and stats['nested_jars'] == 54, stats)
    matches = {label: {hit['jar_and_nested_path'][0] for hit in raw if label in hit['symbol_names']}
               for label in TOKENS}
    checked(matches == {'architectury_entity_add': {ARCHITECTURY, FTB}, 'balm_entity_added': {BALM},
                        'puzzles_server_entity_load_v2': {PUZZLES}}, matches)
    forge = binding(MAPPED)
    checked(forge['sha256'] == ARCHIVE_DIGESTS[MAPPED], MAPPED)
    with ZipFile(MAPPED) as arc:
        frames = source_ranges(arc, {
            MC + 'world/level/NaturalSpawner.java': [(165, 181)],
            MC + 'server/level/ServerLevel.java': [(814, 819), (855, 875)],
            MC + 'world/level/entity/PersistentEntitySectionManager.java': [(61, 105)],
            FORGE + 'common/ForgeInternalHandler.java': [(140, 147)],
        })
    result = {
        'stage': 'RUNTIME04_FRESH_ENTITY_JOIN_VETO_BOUNDARIES',
        'date_asia_shanghai': DATE,
        'earlier_event_screen': binding(LISTENERS), 'pack_pins': binding(REGISTRY),
        'observed_success_cases': binding(LIVE_SAVED),
        'static_archives_scanned': dict(stats), 'mod_adapter_class_references': raw,
        'verified_specific_join_paths': verify_join_paths(paths),
        'fixed_forge': {'archive': forge, 'source': frames},
        'findings': [
            'Native spawner calls addFreshEntityWithPassengers after finalization. The Forge entity manager '
            'emits EntityJoinLevelEvent before adding the UUID and entity section. A HIGHEST listener can '
            'block a Mob whose spawn-cancelled flag was set, and the manager can also refuse a duplicate UUID.',
            'The sealed Dynasty cancel paths inspected require an existing army session tag pair, an exact '
            'boss UUID with a Cleaned record, a disk-loaded ImperialSoldier, or a DynastyWorldEvent tag. '
            'Lootr requires a chest minecart and the Torchmaster compatibility path requires either '
            'named MCA zombie villager type. These paths do not establish a rejection for the six targets.',
            'Architectury ADD forwards a false result. The only direct external ADD client located is '
            'FTB Ultimine. It interrupts for an item or XP orb during its block-breaking scope. Balm '
            'and PuzzlesLib can relay cancellation, without a direct outside type reference to the '
            'checked EntityAddedEvent and ServerEntityLevelEvents.LoadV2 symbols in this pack.',
            'The callback inventory is bounded to exact class references and the captured listener bodies. '
            'It cannot exclude reflective registration, other hooked events or mixin changes. The raw logs '
            'have no target attempt UUID on which to establish a veto; later live lookup is required.'
        ],
        'births': [24, 30], 'same_uuid_pickups': [9, 10],
        'reference_credit': 0, 'game_or_java_starts': 0,
    }
    rendered = json.dumps(result, indent=2, ensure_ascii=False) + '\n'
    if args.verify:
        checked(OUTPUT.read_text() == rendered, OUTPUT)
    else:
        with OUTPUT.open('x') as stream:
            stream.write(rendered)
    print('verified sealed fresh-entity join and packed listener boundaries')


if __name__ == '__main__':
    main()
