"""Inventory exact direct owner-target setters in the archived private pack."""

import argparse
from collections import Counter
from hashlib import sha256
import io
import json
from zipfile import ZipFile

from check_private_srg import parse
from general_ecology_coin_same_entity_endpoints_20261203 import OUTPUT as COINS
from general_ecology_gap_audit_20261129 import AUDIT, ROOT, binding, checked, ranges
from general_ecology_runtime04_registry_and_tags_20261202 import OUTPUT as PACK
from general_ecology_runtime04_release_habitat_branches_20261202 import switch_decoder
from general_ecology_saved_origin_join_20261202 import MAPPING
from general_oil_player_stat_continuity_20261203 import load


OUTPUT = AUDIT / 'general-ecology-exact-private-coin-target-writers-20261203.json'
ITEM_ENTITY = 'net/minecraft/world/entity/item/ItemEntity'
SET_TARGET = 'm_266426_'
SET_NO_DELAY = 'm_32061_'
DESCRIPTOR = '(Ljava/util/UUID;)V'
FIXTURE = 'dynasty-1.4.0.jar'
TWEAKS = 'craftingtweaks-forge-1.20.1-18.2.9.jar'
ARCHITECTURY = 'architectury-9.2.14-forge.jar'
JEI = 'jei-1.20.1-forge-15.59.0.210.jar'
PRODUCERS = {
    ARCHITECTURY: ('dev/architectury/hooks/item/ItemStackHooks', {'giveItem': 124}),
    TWEAKS: ('net/blay09/mods/craftingtweaks/network/CompressMessage', {'giveLeftoverItems': 52}),
    JEI: ('mezz/jei/common/util/ServerCommandUtil', {'giveToInventory': 137}),
    FIXTURE: (
        'com/dynasty/dungeon/LiftCargoGameTests',
        {'cargo': 78, 'lambda$foreignPickupOwnershipBlockedFluidAndMalformedDestinationDoNotChargeOrCopyCargo$4': 55},
    ),
}


def matching_reference(row):
    return isinstance(row, dict) and row.get('owner') == ITEM_ENTITY and row.get('name') in (SET_TARGET, 'setTarget') \
        and row.get('descriptor') == DESCRIPTOR


def scan(archive, lineage, stats, found):
    for entry in sorted(archive.namelist()):
        if entry.endswith('.jar'):
            stats['nested_archives'] += 1
            with ZipFile(io.BytesIO(archive.read(entry))) as child:
                scan(child, (*lineage, entry), stats, found)
        elif entry.endswith('.class'):
            stats['classes'] += 1
            raw = archive.read(entry)
            if ITEM_ENTITY.encode() not in raw or all(name.encode() not in raw for name in (SET_TARGET, 'setTarget')):
                continue
            parsed = parse(raw)
            for ref in parsed['refs']:
                if matching_reference(ref):
                    found.append({'archive_lineage': lineage, 'class_member': entry,
                                  'class_sha256': sha256(raw).hexdigest(), 'method_reference': ref})


def runtime_pins():
    filters = load(PACK)
    inventory = filters['exact_outer_private_jars']
    stats = Counter()
    found = []
    pins = {}
    for saved in inventory:
        path = ROOT / saved['path']
        checked(binding(path) == saved, path)
        pins[path.name] = path, saved
        with ZipFile(path) as z:
            scan(z, (path.name,), stats, found)
    checked(len(inventory) == 86 and stats == {'classes': 25092, 'nested_archives': 54}, stats)
    checked({(r['archive_lineage'][0], r['class_member']) for r in found} ==
            {(jar, value[0] + '.class') for jar, value in PRODUCERS.items()} and len(found) == 4, found)
    branches = {}
    for jar, (owner, expected) in PRODUCERS.items():
        path, pin = pins[jar]
        member = owner + '.class'
        with ZipFile(path) as z:
            raw = z.read(member)
        methods = switch_decoder(parse(raw)['major'])(raw, set(expected))['selected_methods']
        selected = []
        for method in methods:
            items = method['instructions']
            pc, = [r['pc'] for r in items if matching_reference(r.get('resolved'))]
            checked(pc == expected[method['name']], (jar, method['name'], pc))
            if jar != FIXTURE:
                cached_names = {r['resolved']['name'] for r in items if isinstance(r.get('resolved'), dict)
                                and 'name' in r['resolved']}
                checked({SET_NO_DELAY, 'm_20148_', 'm_36176_'} <= cached_names, (jar, cached_names))
            selected.append({'name': method['name'], 'descriptor': method['descriptor'], 'target_setter_pc': pc,
                             'code_sha256': method['Code_attribute_sha256'], 'instructions': items})
        branches[jar] = {'jar': pin, 'member': member, 'member_sha256': sha256(raw).hexdigest(), 'methods': selected}
    return {'sealed_registry_inventory': binding(PACK), 'recursive_jar_member_counts': stats,
            'direct_setter_reference_hits': found, 'decoded_direct_callers': branches}


def mapped_label():
    raw = MAPPING.read_bytes()
    text = raw.decode().splitlines()
    owner, = [i for i, row in enumerate(text) if row.startswith(ITEM_ENTITY + ' ')]
    next_class = next(i for i in range(owner + 1, len(text)) if not text[i].startswith('\t'))
    selected, = [i for i in range(owner + 1, next_class) if SET_TARGET in text[i]]
    no_delay, = [i for i in range(owner + 1, next_class) if SET_NO_DELAY in text[i]]
    checked(text[selected].strip().split() == [SET_TARGET, DESCRIPTOR, 'setTarget'] and
            text[no_delay].strip().split() == [SET_NO_DELAY, '()V', 'setNoPickUpDelay'], selected)
    return {'pinned_mapping': binding(MAPPING), 'owner_and_method_reference': ranges(
        raw, [(owner + 1, owner + 1), (selected + 1, selected + 1), (no_delay + 1, no_delay + 1)])}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--verify', action='store_true')
    args = parser.parse_args()
    record = {
        'stage': 'ARCHIVED_COIN_TARGET_PRODUCER_SCREEN_NO_HISTORICAL_CALL', 'date_asia_shanghai': '2026-12-03',
        'coin_receipt': binding(COINS), 'mapping': mapped_label(), 'sealed_producer_screen': runtime_pins(),
        'known_producers': {
            ARCHITECTURY: 'The helper tries player inventory first, with a fake loose visual for full '
                          'acceptance and zero-delay exact target on a returned overflow toss.',
            JEI: 'The inventory give branch can place its remainder through the same native target '
                 'setter after a toss, independent of the ordinary menu THROW input.',
            TWEAKS: 'The compression remainder handler first obtains the crafting remaining item '
                    'and tries the receiver inventory, then targets a surviving fallback toss. '
                    'No retained call ties this handler or a copper remaining item to the saved entities.',
            FIXTURE: 'The packaged calls are in the dungeon LiftCargoGameTests fixture and test lambda, '
                     'rather than a replay of a logged coin operation.',
            'vanilla': 'GiveCommand in the mapped jar is the independently verified native route. '
                       'The retained coin UUIDs are not paired with a command result.',
        },
        'inference_boundary': 'Three source-level overflow/toss routes and a test fixture all write identical '
                              'Owner semantics. This scoped direct-reference inventory does not see '
                              'reflective consumers, saved NBT manipulation or every transformed call. '
                              'It cannot choose a specific producer or prove a transfer into inventory. '
                              'Keep this as support for the prior target-reservation candidate.',
        'native_births': '24/30', 'same_uuid_pickups': '9/10', 'formal_credit_added': 0,
        'native_credit_added': 0, 'game_or_java_starts': 0,
    }
    rendered = json.dumps(record, ensure_ascii=False, indent=2) + '\n'
    if args.verify:
        checked(OUTPUT.read_text() == rendered, OUTPUT)
    else:
        with OUTPUT.open('x', encoding='utf-8') as handle:
            handle.write(rendered)
    print('verified four exact packed ItemEntity.setTarget caller classes and three non-fixture routes')


if __name__ == '__main__':
    main()
