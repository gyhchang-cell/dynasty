"""Bind the native inventory sync channels to the missing historical oil fields."""

import argparse
from gzip import decompress
from hashlib import sha256
import json
import re
from zipfile import ZipFile

from general_ecology_gap_audit_20261129 import AUDIT, MAPPED, ROOT, binding, checked
from general_fixed_ecology_references_20261129 import ARCHIVE_DIGESTS, MC, source_ranges
from general_oil_player_stat_continuity_20261203 import load


OUTPUT = AUDIT / 'general-lantern-oil-native-slot-sync-causality-20261209.json'
HISTORY = AUDIT / 'general-oil-historical-player-slot-join-20261129.json'
CLIENT = AUDIT / 'general-lantern-oil-exact-client-attack-vs-slot-witness-20261204.json'
FIXTURE = AUDIT / 'general-lantern-oil-native-inventory-transaction-fixture-20261126.json'


def entity_id_transport_logs(console):
    names = ('ClientboundAddEntityPacket', 'ClientboundSetEntityDataPacket', 'ClientboundRemoveEntitiesPacket',
             'ClientboundBundlePacket')
    counts = dict.fromkeys(names, 0)
    for row in console['files']:
        pin = row['source']
        path = ROOT / pin['path']
        body = path.read_bytes()
        checked((len(body), sha256(body).hexdigest()) == (pin['bytes'], pin['sha256']), path)
        content = decompress(body) if path.suffix == '.gz' else body
        for name in names:
            counts[name] += content.count(name.encode())
    checked(not any(counts.values()), counts)
    return counts


def build():
    native = binding(MAPPED)
    checked(native['sha256'] == ARCHIVE_DIGESTS[MAPPED], MAPPED)
    history = load(HISTORY)
    names = ('ClientboundTakeItemEntityPacket', 'ClientboundContainerSetSlotPacket',
             'ClientboundContainerSetContentPacket')
    console = history['auxiliary_console_and_debug_logs']
    checked(tuple(console['probes']['named_pickup_or_slot_packet']) == names
            and console['match_counts']['named_pickup_or_slot_packet'] == 0, HISTORY)
    fields = history['field_resolution']
    checked(all(fields[name] is None for name in ('actual_contacting_player',
                                                  'collector_player_uuid_at_original_pickup',
                                                  'slot_attributed_to_original_add')), fields)
    client = load(CLIENT)
    origins = client['all_nine_original_mob_uuids_reconciled_with_only_one_client_attack']
    checked({row['original_entity_uuid'] for row in origins} ==
            set(console['probes']['exact_original_item_uuid']), CLIENT)
    checked(client['client_inventory_writer']['validated_take_or_slot_write_fields'] == [], CLIENT)
    fixture = load(FIXTURE)
    checked(fixture['native_birth_delta'] == fixture['same_uuid_pickup_delta'] == fixture['formal_delta'] == 0,
            FIXTURE)

    packet_members = {
        names[0]: ((7, 26), ('itemId', 'playerId', 'amount')),
        names[1]: ((8, 33), ('containerId', 'stateId', 'slot', 'itemStack')),
        names[2]: ((10, 38), ('containerId', 'stateId', 'items', 'carriedItem')),
    }
    requested = {
        'server/level/ServerPlayer.java': [(202, 222)],
        'server/level/ServerEntity.java': [(221, 239)],
        'server/network/ServerGamePacketListenerImpl.java': [(1539, 1569)],
        'world/inventory/AbstractContainerMenu.java': [(130, 153), (171, 177), (195, 206),
                                                       (229, 242), (774, 780), (812, 819)],
        'world/inventory/InventoryMenu.java': [(17, 27), (80, 92)],
        'client/multiplayer/ClientPacketListener.java': [(445, 458), (498, 505), (587, 592),
                                                         (787, 811), (1121, 1166)],
        'world/entity/item/ItemEntity.java': [(30, 35), (343, 364), (389, 399)],
        'world/entity/Entity.java': [(3277, 3288)],
        'network/protocol/game/ClientboundAddEntityPacket.java': [(16, 35), (58, 83), (94, 104)],
        'network/protocol/game/ClientboundSetEntityDataPacket.java': [(9, 14), (35, 42)],
        'network/protocol/game/ClientboundRemoveEntitiesPacket.java': [(18, 32)],
    }
    with ZipFile(MAPPED) as archive:
        for name, (span, expected) in packet_members.items():
            member = f'network/protocol/game/{name}.java'
            data = archive.read(MC + member).decode()
            declared = tuple(re.findall(r'^   private final \S+ (\w+);$', data, re.MULTILINE))
            checked(declared == expected, (member, declared))
            requested[member] = [span]
        excerpts = source_ranges(archive, {MC + member: spans for member, spans in requested.items()})
    return {
        'stage': 'fixed_native_menu_sync_has_no_original_item_uuid_or_shared_pickup_transaction_id',
        'native_archive': native, 'native_sources': excerpts,
        'retained_historical_inputs': [binding(path) for path in (HISTORY, CLIENT, FIXTURE)],
        'packet_fields_in_declaration_order': {name: fields for name, (_, fields) in packet_members.items()},
        'history': {'distinct_original_drops': len(origins), 'retained_console_streams': console['source_count'],
                    'named_sync_or_take_packet_matches': console['match_counts']['named_pickup_or_slot_packet'],
                    'new_entity_identity_packet_name_matches': entity_id_transport_logs(console),
                    'raw_joined_original_item_player_and_inventory_delta': None},
        'findings': [
            'ItemEntity calls inventory.add in the ordinary route, derives the taken amount from the loose '
            'stack count change, posts the Forge receipt and then broadcasts take. Forge hook result 1 can '
            'bypass the ordinary inventory.add call. A receipt alone does not identify the destination slot.',
            'The server sends slot changes from cached remote menu comparisons, with Forge share-relevant '
            'filtering. Handling a click can temporarily suppress updates. The server then reconciles its '
            'remote cache and broadcasts full state on a state-ID mismatch, or differences otherwise. A '
            'full-state update and any slot delta can therefore originate outside the item-touch call.',
            'A state ID is a wrapping per-menu revision, with no shared ID in the take packet. A container-zero '
            'snapshot has menu slot numbering. Set-slot -2 addresses actual player inventory indexes, and '
            'set-slot -1 addresses the carried cursor, not a settled slot. Slot 36 in the player menu points '
            'to inventory index 0, so treating both channels as the same address space breaks the join.',
            'During tracking, the add-entity packet pairs the runtime ID with a UUID and entity type. Its '
            'synchronized item payload arrives via entity data addressed to that ID. Removal similarly '
            'addresses an ID with no cause in the packet. The 51 retained historical text streams contain '
            'none of the four exact pairing, metadata, removal or bundle packet names. A raw packet trace '
            'was not present in this scope. The same-session mapping is missing.',
            'The take packet carries runtime entity IDs and a count. The sync packet goes to a player '
            'connection and carries menu/slot state, without the original loose UUID. Even paired messages '
            'would need a same-world UUID mapping and an isolated server-side add transaction. The archived '
            'client inputs and text stream already inspected do not contain a usable pair.',
        ],
        'minimum_native_evidence': ['Original loose item UUID, item fingerprint, level and tick.',
                                    'Receiving ServerPlayer UUID at actual transfer.',
                                    'Authoritative before and after state of the same player slots and '
                                    'the loose stack within the transaction, including partial acceptance '
                                    'and hook-handled destinations.'],
        'new_natural_births': 0, 'new_same_uuid_pickups': 0, 'new_formal_credit': 0,
        'game_or_java_started': False,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--verify', action='store_true')
    args = parser.parse_args()
    text = json.dumps(build(), ensure_ascii=False, indent=2) + '\n'
    if args.verify:
        checked(OUTPUT.read_text() == text, OUTPUT)
    else:
        with OUTPUT.open('x', encoding='utf-8') as stream:
            stream.write(text)
    print(OUTPUT.relative_to(ROOT))


if __name__ == '__main__':
    main()
