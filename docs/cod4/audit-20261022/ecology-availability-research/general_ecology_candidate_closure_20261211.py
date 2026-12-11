"""Verify additional fixed source boundaries and historical evidence still reusable."""

import argparse
import gzip
from hashlib import sha256
import json
import zlib

from general_ecology_enderio_transfer_sources_20261209 import MAIN, ender_io
from general_ecology_fixed_material_acquisition_20261204 import compare, fixed_source
from general_ecology_gap_audit_20261129 import AUDIT, ROOT, binding, checked
from general_ecology_loot_attribution_sources_20261209 import TINKERS
from general_fixed_ecology_references_20261129 import LEDGER
from general_oil_player_stat_continuity_20261203 import load


def source(repo, revision, base, paths):
    return fixed_source(repo, revision, {base + name: spans for name, spans in paths.items()},
                        separate_tree=True)


def candidates():
    ledger_rows = load(LEDGER)['accepted'][:101]
    checked(len(ledger_rows) == 101 and ledger_rows[-1]['id'] == 'EA-0102', LEDGER)
    recent = ledger_rows[-1]['semantic_key']
    return {
        'stage': 'additional_actual_source_closure_for_five_pending_candidates',
        'comparison_scope': {'count': len(ledger_rows), 'last_id': 'EA-0102', 'last_semantic_key': recent,
                             'id_and_semantics_sha256': sha256(json.dumps(
                                 [(r['id'], r['semantic_key']) for r in ledger_rows]).encode()).hexdigest()},
        'candidates': [
            {
                'prior': binding(AUDIT / 'general-ecology-tinkers-projectile-attributed-autosmelt-candidate-20261209.json'),
                'additional_source': source('SlimeKnights/TinkersConstruct', 'f4e77d43f39ba1047bf93ae816b7e1beaab514c2',
                                            TINKERS, {
                    'library/tools/helper/ToolAttackUtil.java': [(220, 243)],
                    'common/data/tags/DamageTypeTagProvider.java': [(105, 109)],
                    'tools/modifiers/ModifierLootModifier.java': [(46, 86)],
                }),
                'closest': compare(('EA-0048', 'EA-0065', 'EA-0100')),
                'closed': 'The attack supplies the actual equipment slot immediately before hurt and resets it after '
                          'hurt returns. The held-tool loot path uses the specific damage whitelist. The direct '
                          'projectile path returns before that fallback even when its modifier capability is empty.',
                'dedup': 'One source-attributed transformation of existing loot, with its melee and projectile branches '
                         'as supporting evidence. It is not a separate authored kill quota, new loot roll, or routing '
                         'of a live loose entity to adjacent handlers.',
            },
            {
                'prior': binding(AUDIT / 'general-ecology-create-moving-harvester-replant-and-storage-candidate-20261209.json'),
                'additional_source': source('Creators-of-Create/Create', '7ff2760e4924d35d4bc2e22c4b19923f0178cd16',
                                            'src/main/java/com/simibubi/create/', {
                    'content/contraptions/MountedStorageManager.java': [(89, 103), (366, 383)],
                    'api/behaviour/movement/MovementBehaviour.java': [(81, 99)],
                    'content/contraptions/actors/harvester/HarvesterMovementBehaviour.java': [(91, 104)],
                }),
                'closest': compare(('EA-0042', 'EA-0070', 'EA-0099')),
                'closed': 'Initialization exposes the filtered mounted inventory. Attached external handlers follow '
                          'it in the combined wrapper. The seed debit precedes any call to that wrapper and '
                          'the later state replacement. Only the remaining output stack may be put into a newly '
                          'constructed loose entity.',
                'dedup': 'The distinctive comparison is moving crop harvest and seed debit relative to replant, with '
                         'inventory routing as evidence. Routing alone is too close to the accepted ProjectE '
                         'handler sequence, and the hopper-like storage is not a second candidate.',
            },
            {
                'prior': binding(AUDIT / 'general-ecology-mekanism-miner-transaction-and-join-diversion-candidate-20261209.json'),
                'additional_source': source('mekanism/Mekanism', 'd4df9b354c209c85713bdc8a017bfe54aa044e40',
                                            'src/main/java/mekanism/', {
                    'common/content/miner/ThreadMinerSearch.java': [(64, 117), (120, 123)],
                    'common/tile/machine/TileEntityDigitalMiner.java': [(499, 547), (578, 605)],
                    'common/CommonWorldTickHandler.java': [(28, 53)],
                }),
                'closest': compare(('EA-0074', 'EA-0098', 'EA-0099')),
                'closed': 'The search caches acceptance by block identity and publishes chunk bitsets only for the '
                          'current searcher. The mining stage retrieves the live state and retests enabled filters. '
                          'A replacement can trigger a distinct ItemEntity join callback while the collector '
                          'is installed. That callback receives a stack, cancels admission and discards the entity.',
                'dedup': 'This joins prediction, live revalidation and replacement-triggered capture before world '
                         'admission. Neither the stack-only overflow record nor each candidate coordinate is countable. '
                         'The ProjectE route starts with a live entity and passes its remainder to other handlers.',
            },
            {
                'prior': binding(AUDIT / 'general-ecology-enderio-pending-spawn-type-craft-chain-candidate-20261209.json'),
                'additional_source': ender_io({MAIN + name: spans for name, spans in {
                    'init/EIOCapabilityProviders.java': [(102, 108)],
                    'foundation/soul/SoulCapabilityProviders.java': [(12, 18)],
                    'api/soul/binding/ComponentSoulBindable.java': [(17, 43)],
                    'api/soul/SoulBoundUtils.java': [(80, 92)],
                    'content/machines/powered_spawner/PoweredSpawnerBlockEntity.java': [(114, 128), (299, 307), (372, 375)],
                }.items()}),
                'closest': compare(('EA-0018', 'EA-0074', 'EA-0096')),
                'closed': 'The broken spawner and powered spawner item use the same SOUL component capability. The '
                          'item adapter accepts the bound data unconditionally; a component written at craft time '
                          'does not imply a valid machine task. The block restores the component, independently '
                          'checks for an available type and applies the type blacklist with whitelist precedence.',
                'dedup': 'Read the next scheduled type from a block into a material token, then use the token for an '
                         'artificial paid spawn. This differs from retaining a captured living entity or natural '
                         'weighted biome selection. No type or item transfer enters the NATURAL numerator.',
            },
            {
                'prior': binding(AUDIT / 'general-ecology-enderio-xp-transfer-quantization-candidate-20261209.json'),
                'additional_source': ender_io({
                    MAIN + 'init/EIOCapabilityProviders.java': [(61, 66)],
                    MAIN + 'content/tools/vials/VoidVialItem.java': [(42, 46), (148, 175)],
                    MAIN + 'foundation/io/fluid/MachineFluidHandler.java': [(111, 158)],
                    'endercore/src/main/java/com/enderio/core/common/capability/StrictFluidHandlerItemStack.java': [
                        (17, 37), (45, 62)],
                }),
                'closest': compare(('EA-0058', 'EA-0069', 'EA-0099')),
                'closed': 'The registered vial is a single-stack fluid-capable item with a level-ten XP fluid limit. '
                          'The wrapper checks the XP fluid tag, can normalize accepted input to the fluid already '
                          'held, and delegates both simulation and execution to the same superclass. The pickup '
                          'hook still determines source debit from requested aligned units and ignores actual fill.',
                'dedup': 'Quantization across distinct numerical units is one material-accounting comparator. '
                         'It cannot count as proof of real server-player item-slot acceptance, and the two '
                         'Ender IO collectors remain part of one proposal.',
            },
        ],
        'new_formal_credit': 0,
    }


def raw_at(stream, anchor):
    stream.seek(anchor['byte_offset'])
    raw = stream.read(anchor['bytes'])
    checked(sha256(raw).hexdigest() == anchor['sha256'], anchor)
    return json.loads(raw)


def verify_frozen_chunk(anchor):
    path = ROOT / anchor['region']
    x, z = anchor['chunk']
    checked(path.resolve() == path and path.name == f'r.{x // 32}.{z // 32}.mca'
            and '/saves/ecology-checkpoint/region/' in str(path), path)
    slot = (x % 32) + 32 * (z % 32)
    checked(slot == anchor['region_slot'], anchor)
    with path.open('rb') as stream:
        stream.seek(4 * slot)
        header = stream.read(4)
        offset = int.from_bytes(header[:3], 'big') * 4096
        checked(offset >= 8192 and offset + 4 == anchor['byte_offset'], anchor)
        stream.seek(offset)
        size = int.from_bytes(stream.read(4), 'big')
        checked(size == anchor['bytes'] and 0 < size <= header[3] * 4096 - 4, anchor)
        packet = stream.read(size)
    checked(sha256(packet).hexdigest() == anchor['compression_byte_and_data_sha256'], anchor)
    body = {1: gzip.decompress, 2: zlib.decompress, 3: bytes}[packet[0]](packet[1:])
    checked(sha256(body).hexdigest() == anchor['body_sha256'], anchor)
    return anchor


def archived_evidence():
    trace = AUDIT / 'general-ecology-runtime04-six-birth-candidate-trace-20261202.json'
    oil = AUDIT / 'general-lantern-oil-named-fixture-pickup-controls-20261203.json'
    slots = AUDIT / 'general-lantern-oil-native-slot-sync-causality-20261209.json'
    holder = AUDIT / 'general-lantern-oil-retained-holder-inventory-20261203.json'
    saved_controls = AUDIT / 'general-ecology-runtime04-live-to-saved-water-control-uuids-20261202.json'
    birth, picked = load(trace), load(oil)
    old = birth['old_raw_direct_callback_archive']
    checked(old == picked['archived_events'] == binding(ROOT / old['path']), old)
    rows = {}
    by_point = {}
    pinned_chunks = {}
    controls = picked['real_positive_using_same_named_recovery_fixture']
    positive = controls['same_original_uuid_native_pickup']
    with (ROOT / old['path']).open('rb') as stream:
        for name, record in birth['per_species'].items():
            checked(record['native_species_selected_record'] is None
                    and record['native_species_specific_rejection_record'] is None
                    and record['matching_native_target_join_with_later_presence'] == 0, name)
            checks = []
            for row in record['three_distinct_old_direct_candidate_positions']:
                raw = row['old_direct_callback']['raw']
                entry = raw_at(stream, raw)
                point = tuple(row['position'])
                checked(entry['kind'] == 'positive_native_position' and entry['species'] == name
                        and tuple(map(int, entry['pos'].split(', '))) == point, raw)
                by_point.setdefault(point, []).append(name)
                chunk = row['later_saved_biome']['raw_chunk']
                key = tuple(chunk['chunk'])
                if key not in pinned_chunks:
                    pinned_chunks[key] = verify_frozen_chunk(chunk)
                checked(pinned_chunks[key] == chunk, key)
                checks.append({'position': point, 'historical_event': raw,
                               'later_saved_chunk_coordinates': key,
                               'biome': row['later_saved_biome']['saved_block_biome']})
            rows[name] = {'geometry_and_direct_probe_only': checks,
                          'actual_selection': None, 'species_specific_failure': None, 'matching_fresh_join': None}
        control_event = raw_at(stream, positive['raw'])
        checked(all(control_event[k] == positive[k] for k in
                    ('player', 'pickup_item_entity_uuid', 'item', 'count')), positive)
        oil_drops = []
        for interval in picked['oil_interval_controls']:
            anchor = interval['death']['raw']
            drop = raw_at(stream, anchor)
            checked(interval['original_oil_uuid'] in json.dumps(drop)
                    and 'dynasty:lantern_oil' in json.dumps(drop), anchor)
            oil_drops.append({'original_item_uuid': interval['original_oil_uuid'], 'death_event': anchor,
                              'receiver_uuid': None, 'slot_delta_transaction': None})
    checked((len(rows), len(by_point), len(pinned_chunks), len(oil_drops)) == (6, 14, 5, 9),
            (len(rows), len(by_point), len(pinned_chunks), len(oil_drops)))
    observed = load(holder)['observed_match']
    checked(all(value is None for value in observed.values()), observed)
    return {
        'stage': 'reusable_original_archive_anchors_and_required_native_join_fields',
        'source_receipts': [binding(path) for path in (trace, oil, slots, holder, saved_controls)],
        'historical_stream': old,
        'births': '24/30', 'same_item_uuid_pickups': '9/10',
        'reusable_species_probes': rows, 'distinct_probe_coordinates': len(by_point),
        'verified_pinned_biome_chunks': list(pinned_chunks.values()),
        'shared_coordinates': [{'position': p, 'species': names} for p, names in by_point.items() if len(names) > 1],
        'oil_drops': oil_drops, 'existing_pickup_positive_control': {'raw': positive['raw'], 'fields': control_event},
        'minimum_missing_birth_fields': [
            'Actual weighted draw tied to the native attempt, species, dimension, tick, origin and candidate position.',
            'If rejected, first observed gate result for that species. If admitted, NATURAL origin, committed fresh '
            'entity UUID, loaded-from-disk false and kept state where the run requires save readback.',
        ],
        'minimum_missing_oil_fields': [
            'Join the original loose UUID and exact material fingerprint to a real same-contact receiver UUID.',
            'Authoritative same-contact before and after main/offhand slots and loose-stack count, plus matching '
            'post receipt. A different or pre-existing same-material stack does not establish custody.',
        ],
        'new_formal_credit': 0, 'new_native_credit': 0,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--verify', action='store_true')
    args = parser.parse_args()
    for name, payload in (('five-candidate-source-closure', candidates()),
                          ('archive-anchor-and-native-field-crosswalk', archived_evidence())):
        path = AUDIT / f'general-ecology-{name}-20261211.json'
        text = json.dumps(payload, ensure_ascii=False, indent=2) + '\n'
        if args.verify:
            checked(path.read_text() == text, path)
        else:
            with path.open('x', encoding='utf-8') as stream:
                stream.write(text)
        print(path.relative_to(ROOT))


if __name__ == '__main__':
    main()
