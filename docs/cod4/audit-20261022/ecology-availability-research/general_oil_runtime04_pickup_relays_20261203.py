"""Read the exact private package's pre-insertion and post-transfer event branches."""

import argparse
from collections import Counter
import json
from zipfile import ZipFile

from general_ecology_gap_audit_20261129 import AUDIT, MAPPED, PRIVATE, ROOT, binding, checked
from general_ecology_runtime04_candidate_event_adapters_20261202 import walk
from general_ecology_runtime04_join_veto_boundaries_20261202 import inspect
from general_ecology_runtime04_registry_and_tags_20261202 import OUTPUT as REGISTRY
from general_fixed_ecology_references_20261129 import ARCHIVE_DIGESTS, FORGE, MC, source_ranges
from general_oil_historical_field_join_20261129 import record
from general_oil_player_stat_continuity_20261203 import OUTPUT as STATS, load


OUTPUT = AUDIT / 'general-lantern-oil-runtime04-pickup-relays-20261203.json'
OLD = AUDIT / 'general-oil-original-uuid-destination-fields-20261202.json'
MERIT = AUDIT / 'general-lantern-oil-native-inventory-transaction-fixture-20261126.json'
BACKPACK = AUDIT / 'general-lantern-oil-original-uuid-container-custody-20261123.json'
ARCHITECTURY = 'architectury-9.2.14-forge.jar'
PUZZLES = 'PuzzlesLib-v8.1.33-1.20.1-Forge.jar'
DYNASTY = 'dynasty-1.4.0.jar'
HELPER = 'dynasty-ecology-native-acceptance-1.4.0.jar'
BACKPACK_MOD = 'sophisticatedbackpacks-1.20.1-3.26.3.2157.jar'
CURIOS = 'curios-forge-5.14.1+1.20.1.jar'
TOKENS = {
    'pre_insertion_forge': b'net/minecraftforge/event/entity/player/EntityItemPickupEvent',
    'post_transfer_forge': b'net/minecraftforge/event/entity/player/PlayerEvent$ItemPickupEvent',
    'forge_expiration': b'net/minecraftforge/event/entity/item/ItemExpireEvent',
    'architectury_pre_delegate': b'PICKUP_ITEM_PRE', 'architectury_post_delegate': b'PICKUP_ITEM_POST',
    'puzzles_delegate': b'fuzs/puzzleslib/api/event/v1/entity/player/ItemTouchCallback',
}


def recorded_load():
    path = PRIVATE / 'logs/debug.log'
    tokens = {
        'dynasty_pre_event_subscription': b'Auto-subscribing com.dynasty.DynastyWorldEvents to FORGE',
        'curios_inventory_predicate_mixin': b'Mixing MixinInventory from curios.mixins.json into '
                                             b'net.minecraft.world.entity.player.Inventory',
    }
    hits = {}
    offset = 0
    with path.open('rb') as stream:
        for number, raw in enumerate(stream, 1):
            for label, token in tokens.items():
                if token in raw:
                    checked(label not in hits, (path, label))
                    hits[label] = record(number, offset, raw)
            offset += len(raw)
    checked(set(hits) == set(tokens), path)
    return {'file': binding(path), 'debug_anchors': hits}


def sealed_methods(paths):
    scanned = {}
    with ZipFile(paths[ARCHITECTURY]) as arc:
        handler = 'dev/architectury/event/forge/EventHandlerImplCommon'
        player_event = 'dev/architectury/event/events/common/PlayerEvent'
        scanned[ARCHITECTURY] = [
            inspect(arc, handler, 'event', (16, 36, 51),
                    {0: 'PICKUP_ITEM_PRE', 26: 'canPickup', 41: 'setCanceled', 55: 'ALLOW', 58: 'setResult'},
                    '(Lnet/minecraftforge/event/entity/player/EntityItemPickupEvent;)V'),
            inspect(arc, handler, 'event', (12, 16, 20),
                    {0: 'PICKUP_ITEM_POST', 23: 'pickup'},
                    '(Lnet/minecraftforge/event/entity/player/PlayerEvent$ItemPickupEvent;)V'),
            inspect(arc, player_event, '<clinit>', (71, 81),
                    {70: 'iconst_0', 74: 'createEventResult', 77: 'PICKUP_ITEM_PRE',
                     80: 'iconst_0', 84: 'createLoop', 87: 'PICKUP_ITEM_POST'}),
        ]
    with ZipFile(paths[PUZZLES]) as arc:
        scanned[PUZZLES] = [
            inspect(arc, 'fuzs/puzzleslib/impl/event/ForgeEventInvokerRegistryImpl',
                    'lambda$registerEventHandlers$31', (2, 6, 19, 26),
                    {9: 'onItemTouch', 16: 'isInterrupt', 30: 'ALLOW', 33: 'setResult', 41: 'setCanceled'}),
        ]
    with ZipFile(paths[DYNASTY]) as arc:
        scanned[DYNASTY] = [
            inspect(arc, 'com/dynasty/DynastyWorldEvents', 'onItemPickup', (1, 6, 9, 27, 51, 63, 74),
                    {58: 'dynasty', 71: 'onFirstObtain'}),
        ]
    with ZipFile(paths[CURIOS]) as arc:
        mixin = 'top/theillusivec4/curios/mixin/core/MixinInventory'
        scanned[CURIOS] = [
            inspect(arc, mixin, 'curios$containsStack', (1,), {5: 'containsStack', 16: 'setReturnValue'}),
            inspect(arc, mixin, 'curios$containsTag', (1,), {5: 'containsTag', 16: 'setReturnValue'}),
            inspect(arc, mixin, 'curios$hasAnyMatching', (1, 14), {18: 'hasAnyMatching', 29: 'setReturnValue'}),
        ]
    return scanned


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--verify', action='store_true')
    args = parser.parse_args()
    registry = load(REGISTRY)
    matches, counters, paths = [], Counter(), {}
    for pin in registry['exact_outer_private_jars']:
        path = ROOT / pin['path']
        checked(path.resolve() == path and binding(path) == pin, path)
        paths[path.name] = path
        with ZipFile(path) as archive:
            walk(archive, (path.name,), counters, matches, TOKENS)
    actual = {
        key: {row['jar_and_nested_path'][0] for row in matches if key in row['symbol_names']} for key in TOKENS
    }
    checked(len(paths) == 86 and counters['nested_jars'] == 54, counters)
    checked(actual == {
        'pre_insertion_forge': {ARCHITECTURY, PUZZLES, DYNASTY, BACKPACK_MOD, HELPER},
        'post_transfer_forge': {ARCHITECTURY, PUZZLES, HELPER},
        'forge_expiration': {HELPER}, 'architectury_pre_delegate': {ARCHITECTURY},
        'architectury_post_delegate': {ARCHITECTURY}, 'puzzles_delegate': {PUZZLES},
    }, actual)
    earlier = load(OLD)
    old_mod_classes = [row['class'] for row in earlier['backpack_lock_bindings']['earlier_reported_fml_mod_containers']]
    checked(set(old_mod_classes) == {'com.dynasty.Dynasty', 'net.minecraftforge.common.ForgeMod',
                                     'software.bernie.example.GeckoLibMod'}, OLD)
    raw4 = earlier['later_observer_scope']['archived_runtime_logs']['runtime-04']
    checked(all(value == 0 for value in raw4['actual_records'].values())
            and binding(ROOT / raw4['file']['path']) == raw4['file'], raw4)
    pinned = binding(MAPPED)
    checked(pinned['sha256'] == ARCHIVE_DIGESTS[MAPPED], MAPPED)
    with ZipFile(MAPPED) as arc:
        native = source_ranges(arc, {
            FORGE + 'event/ForgeEventFactory.java': [(491, 496), (913, 916)],
            MC + 'world/entity/item/ItemEntity.java': [(343, 364)],
        })
    output = {
        'stage': 'RUNTIME04_PICKUP_EVENT_ADAPTER_RETENTION_BOUNDARIES',
        'date_asia_shanghai': '2026-12-03', 'runtime04_exact_package_inventory': binding(REGISTRY),
        'retained_historical_player_stats': binding(STATS), 'historical_mod_container_source': binding(OLD),
        'historical_mod_entry_classes': old_mod_classes, 'runtime04_passive_oil_scope': raw4,
        'existing_merit_order_and_oil_zero': binding(MERIT), 'existing_actual_backpack_capture_paths': binding(BACKPACK),
        'observed_loaded_debug': recorded_load(), 'scanned': dict(counters),
        'mod_jars_by_symbol': {label: sorted(jars) for label, jars in actual.items()},
        'class_member_symbol_matches': matches, 'sealed_relay_methods': sealed_methods(paths),
        'fixed_native_sources': {'archive': pinned, 'selection': native},
        'findings': [
            'The pinned Forge pre-event can return -1 and stop playerTouch, or ALLOW with return 1 '
            'which bypasses vanilla Inventory.add. The post event is a separate notification. Neither '
            'bridge alone establishes that an exact original UUID entered a slot.',
            'Architectury initializes empty direct delegate lists and forwards pickup requests or '
            'notifications. PuzzlesLib can send either ALLOW or cancellation. No other class archive '
            'directly referenced the checked callback symbols. This does not exclude indirect registration.',
            'Dynasty contributes a readout before vanilla insertion through the merit callback. The '
            'prior oil-specific merit check returns zero. Curios packed mixin targets membership and '
            'predicate checks rather than the Inventory.add call. The previously pinned backpack '
            'receiver remains a separate custody route with no observed original oil transfer.',
            'The private runtime passive stream has no oil drop, attempt, expiry or pickup row. '
            'These sealed later-pack mechanisms cannot adjudicate old material custody. The historical '
            'test had a different recorded mod-container set and lacks the call-local records.',
        ],
        'births': '24/30', 'same_uuid_material_pickup': '9/10', 'credit_added': 0,
        'game_or_java_started': False,
    }
    rendered = json.dumps(output, indent=2, ensure_ascii=False) + '\n'
    if args.verify:
        checked(OUTPUT.read_text() == rendered, OUTPUT)
    else:
        with OUTPUT.open('x') as stream:
            stream.write(rendered)
    print('verified direct private runtime pickup-event bridges and historical package boundary')


if __name__ == '__main__':
    main()
