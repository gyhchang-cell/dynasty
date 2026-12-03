"""Screen the sealed pack for concrete post-selection spawn listeners for the six targets."""

import argparse
from collections import Counter
from hashlib import sha256
import json
from zipfile import ZipFile

from general_ecology_gap_audit_20261129 import AUDIT, ROOT, binding, checked
from general_ecology_observed_phase_boundaries_20261202 import DATE, load
from general_ecology_runtime04_candidate_event_adapters_20261202 import OUTPUT as EARLY_EVENTS, walk
from general_ecology_runtime04_observer_and_pool_20261202 import released_methods
from general_ecology_runtime04_registry_and_tags_20261202 import OUTPUT as REGISTRY
from general_ecology_runtime04_release_habitat_branches_20261202 import switch_decoder
from general_ecology_runtime04_torchmaster_veto_20261202 import OUTPUT as TORCHMASTER
from general_ecology_saved_origin_join_20261202 import SIX


OUTPUT = AUDIT / 'general-ecology-runtime04-position-finalize-listeners-20261202.json'
DYNASTY = 'dynasty-1.4.0.jar'
ARCHITECTURY = 'architectury-9.2.14-forge.jar'
HELPER = 'dynasty-ecology-native-acceptance-1.4.0.jar'
BACKPACKS = 'sophisticatedbackpacks-1.20.1-3.26.3.2157.jar'
ECOLOGY = 'com/dynasty/blueprint/Ecology'
SECONDARY = 'com/dynasty/expansion/SecondaryMob.class'
EVENT = 'dev/architectury/event/events/common/EntityEvent'
BRIDGE = 'dev/architectury/event/forge/EventHandlerImplCommon'
BACKPACK_HANDLER = 'net/p3pp3rf1y/sophisticatedbackpacks/common/CommonEventHandler'
TOKENS = {
    'position_check': b'net/minecraftforge/event/entity/living/MobSpawnEvent$PositionCheck',
    'finalize_spawn': b'net/minecraftforge/event/entity/living/MobSpawnEvent$FinalizeSpawn',
    'set_spawn_cancelled': b'setSpawnCancelled',
    'architectury_check_spawn': b'LIVING_CHECK_SPAWN',
    'join_event': b'net/minecraftforge/event/entity/EntityJoinLevelEvent',
}


def compact(body, method):
    hit, = (item for item in body['methods'] if item['method'] == method)
    return {row['pc']: row for row in hit['selected_instructions']}


def inspect_dynasty(archive):
    decode = switch_decoder()
    manager = released_methods(archive, decode, ECOLOGY + 'Manager', {'checkSpawn': None})
    rules = released_methods(archive, decode, ECOLOGY + 'Rules', {'<clinit>': None})
    rows = list(compact(rules, '<clinit>').values())
    call = ECOLOGY + 'Rules'
    members = []
    begin = 0
    for index, row in enumerate(rows):
        operand = row.get('resolved')
        if not isinstance(operand, dict) or operand.get('owner') != call:
            continue
        name = operand['name']
        if name in {'mob', 'flying', 'elite'}:
            elements = [step['resolved'] for step in rows[begin:index] if step['opcode'].startswith('ldc')]
            if name == 'mob':
                # The prey string array takes an anewarray after the four fixed member parameters.
                string_starts = [at for at, step in enumerate(rows[begin:index])
                                 if step.get('resolved') == 'java/lang/String' and step['opcode'] == 'anewarray']
                checked(len(string_starts) == 1, (row, elements))
                start = begin + string_starts[0]
                # aload/stack can carry prey values afterward. The name is the last ldc before array setup.
                name_row = next(step for step in reversed(rows[begin:start]) if step['opcode'].startswith('ldc'))
                member_name = name_row['resolved']
            else:
                member_name = elements[-1]
            members.append({'type_argument': member_name, 'helper': name, 'call_offset': row['pc']})
            begin = index + 1
        elif name == 'rule':
            begin = index + 1
    # Check the simpler independent upper bound too. The six ids do not appear as literal inputs at all.
    literals = {str(row.get('resolved')) for row in rows if row['opcode'].startswith('ldc')}
    checked(len(members) == 35 and all(
        target not in literals and target.partition(':')[2] not in literals for target in SIX), members)
    check = compact(manager, 'checkSpawn')
    checked(check[69]['resolved'] == 'dynasty:zhenyuan_arena' and check[102]['resolved']['name'] == 'setResult'
            and check[174]['resolved']['name'] == 'mobType' and check[181]['target'] == 240
            and check[226]['resolved']['name'] == 'capAllows' and check[236]['resolved']['name'] == 'setResult',
            manager)
    raw = archive.read(SECONDARY)
    species = decode(raw, set())
    checked(species['parent'] == 'net/minecraft/world/entity/PathfinderMob', SECONDARY)
    return {'position_listener': manager, 'rule_initializer': rules, 'member_calls': members,
            'secondary_mob_member': {'path': SECONDARY, 'sha256': sha256(raw).hexdigest(),
                                     'class': species['class_name'], 'parent': species['parent']}}


def inspect_bridge(archive):
    decode = switch_decoder(60)
    bridge = released_methods(archive, decode, BRIDGE, {'eventLivingSpawnEvent': None})
    initializer = released_methods(archive, decode, EVENT, {'<clinit>': (20, 21, 24, 27)})
    relay = compact(bridge, 'eventLivingSpawnEvent')
    init = compact(initializer, '<clinit>')
    checked(init[20]['opcode'] == 'iconst_0' and init[24]['resolved']['name'] == 'createEventResult'
            and init[27]['resolved']['name'] == 'LIVING_CHECK_SPAWN', initializer)
    checked(relay[39]['resolved']['name'] == 'canSpawn' and relay[49]['target'] == relay[56]['target'] == 70
            and relay[67]['resolved']['name'] == 'setSpawnCancelled', bridge)
    return {'default_event': initializer, 'forge_event_relay': bridge}


def inspect_backpacks(archive):
    hook = released_methods(archive, switch_decoder(), BACKPACK_HANDLER, {'onLivingSpecialSpawn': None})
    rows = compact(hook, 'onLivingSpecialSpawn')
    checked(rows[6]['opcode'] == 'instanceof' and rows[6]['resolved'] == 'net/minecraft/world/entity/monster/Monster'
            and rows[9]['target'] == 38 and rows[35]['resolved']['name'] == 'handleBackpackAdditionOnSpawn', hook)
    return hook


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--verify', action='store_true')
    args = parser.parse_args()
    pins = load(REGISTRY)['exact_outer_private_jars']
    references, scans = [], Counter()
    paths = {}
    for pin in pins:
        path = ROOT / pin['path']
        checked(path.resolve() == path and binding(path) == pin, path)
        paths[path.name] = path
        with ZipFile(path) as archive:
            walk(archive, (path.name,), scans, references, TOKENS)
    by_symbol = {token: {hit['jar_and_nested_path'][0] for hit in references if token in hit['symbol_names']}
                 for token in TOKENS}
    checked(len(pins) == 86 and scans['nested_jars'] == 54, scans)
    checked(by_symbol['finalize_spawn'] == {HELPER, ARCHITECTURY, BACKPACKS, 'torchmaster-20.1.9.jar'}
            and by_symbol['position_check'] == {DYNASTY}
            and by_symbol['architectury_check_spawn'] == {ARCHITECTURY}, by_symbol)
    with ZipFile(paths[DYNASTY]) as dynasty, ZipFile(paths[ARCHITECTURY]) as architectury, \
            ZipFile(paths[BACKPACKS]) as backpacks:
        body = {'dynasty': inspect_dynasty(dynasty), 'architectury': inspect_bridge(architectury),
                'backpacks': inspect_backpacks(backpacks)}
    receipt = {
        'stage': 'RUNTIME04_PACK_POST_SELECTION_SPAWN_LISTENERS',
        'date_asia_shanghai': DATE,
        'input_inventory': binding(REGISTRY), 'earlier_candidate_and_placement_screen': binding(EARLY_EVENTS),
        'torchmaster_runtime_match': binding(TORCHMASTER), 'outer_jars': len(pins), 'scanned': dict(scans),
        'symbol_to_outer_jars': {key: sorted(value) for key, value in by_symbol.items()},
        'matching_class_members': references, 'exact_compiled_decisions': body,
        'findings': [
            'The sealed Dynasty PositionCheck hook unconditionally denies Dynasty natural spawns in '
            'zhenyuan_arena. All six witness positions are in the Overworld. Its later regional deny is '
            'guarded by exact entity membership in EcologyRules.ALL. None of the six is a member there.',
            'After entity-level positioning, Sophisticated Backpacks can add equipment to a Monster with '
            'an empty chest slot. The six neutral Dynasty entities are SecondaryMob/PathfinderMob and '
            'do not take its Monster-only branch.',
            'Architectury creates LIVING_CHECK_SPAWN with no initial listeners and relays a non-empty '
            'interrupting callback into Forge setSpawnCancelled. No direct event-field symbol outside '
            'Architectury exists in these pinned archives. Indirect clients and runtime transforms remain possible.',
            'The separate Torchmaster receipt proves a real installed FinalizeSpawn veto with empty '
            'Overworld light registries on both saved boundaries. These symbol and branch checks do not '
            'observe live attempts, event result changes or every possible joining listener.',
        ],
        'native_births': [24, 30], 'same_uuid_pickups': [9, 10], 'reference_credit': 0,
        'java_or_game_started': False, 'production_changed': False,
    }
    rendered = json.dumps(receipt, indent=2, ensure_ascii=False) + '\n'
    if args.verify:
        checked(OUTPUT.read_text() == rendered, OUTPUT)
    else:
        with OUTPUT.open('x') as stream:
            stream.write(rendered)
    print('verified sealed post-selection listener boundaries')


if __name__ == '__main__':
    main()
