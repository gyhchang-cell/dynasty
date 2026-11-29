"""Reproduce the offline per-species spawn and exact oil pickup source audit."""

from hashlib import sha256
import json
import re
from zipfile import ZipFile

from general_ecology_gap_audit_20261129 import AUDIT, ROOT, MAPPED, binding, checked, ranges
from general_fixed_ecology_references_20261129 import (
    ARCHIVE_DIGESTS, BASE_DATA, FORGE, FORGE_UNIVERSAL, LEDGER, MC, source_ranges,
)


DOCS = AUDIT.parent
ECOLOGY = DOCS / 'ecology-acceptance'
JAVA = ROOT / 'src/main/java/com/dynasty'
DATA = ROOT / 'src/main/resources/data/dynasty'
IDS = ('famished_refugee', 'herb_picker', 'jingwei_bird', 'night_watchman', 'snail_maiden', 'swindler')


def local_evidence(path, spans):
    return {'file': binding(path), 'ranges': ranges(path.read_bytes(), spans)}


def birth_phases(archive):
    observations = ECOLOGY / 'normal-run2-observations.json'
    frozen_summary = AUDIT / 'general-six-creature-native-gates-and-private-inputs-20261122.json'
    measurement = json.loads(frozen_summary.read_bytes())['historical_runtime_04']
    recorded_rows = {row['id']: row for row in json.loads(observations.read_bytes())['observations']
                     if row['kind'] == 'registered_species'}
    file = JAVA / 'expansion/SecondaryMobs.java'
    flags = {name: (a, b, c) for name, a, b, c in re.findall(
        r'new Spec\("([a-z_]+)",[^\n]+,(true|false),(true|false),(true|false)\)', file.read_text())}
    behavior = JAVA / 'expansion/SecondaryMob.java'
    checked(not re.search(r'\b(?:checkSpawnRules|getWalkTargetValue)\s*\(', behavior.read_text()),
            'SecondaryMob instance rule was changed')
    ecology_rules = JAVA / 'blueprint/EcologyRules.java'
    rules = ecology_rules.read_text()
    checked(all(f'"{name}"' not in rules for name in IDS), 'PositionCheck listener membership changed')
    predicate_notes = {
        'famished_refugee': ('Loaded ghost-site or ruin start within expanded bounds of 16 blocks.',
                              'Ground support and a dry candidate.'),
        'herb_picker': ('Configured forest or mountain biome.', 'Ground support and a dry candidate.'),
        'jingwei_bird': ('Configured forest, mountain or listed shore biome.', 'Flying branch with a dry candidate and clear body.'),
        'night_watchman': ('Loaded road or military start within expanded bounds of 16 blocks, with isDay false.',
                           'Ground support and a dry candidate.'),
        'snail_maiden': ('Configured river, ocean or swamp biome.', 'Water at the candidate, local connected-water test and aquatic footprint.'),
        'swindler': ('Loaded road start within expanded bounds of 16 blocks.', 'Ground support and a dry candidate.'),
    }
    species = {}
    for name in IDS:
        neutral, flying, aquatic = (flag == 'true' for flag in flags[name])
        mod = DATA / f'forge/biome_modifier/secondary_{name}.json'
        tag = DATA / f'tags/worldgen/biome/secondary/{name}.json'
        modifier, tag_value = (json.loads(path.read_bytes()) for path in (mod, tag))
        record = recorded_rows[name]
        checked(neutral and record['category'] == 'creature' and record['biomes'], name)
        checked(modifier['type'] == 'forge:add_spawns' and modifier['biomes'] == f'#dynasty:secondary/{name}'
                and modifier['spawners'] == {'type': f'dynasty:{name}', 'weight': 1, 'minCount': 1, 'maxCount': 1}, mod)
        checked(all({'weight': 1, 'min': 1, 'max': 1} in row['native_spawn_entries'] for row in record['biomes']), name)
        species[name] = {
            'biome_injection': {'files': [binding(mod), binding(tag)], 'configured_tag_values': tag_value['values'],
                                'historical_live_biomes_with_row': [row['biome'] for row in record['biomes']],
                                'weight': 1, 'declared_group': [1, 1]},
            'category': 'CREATURE',
            'placement_type': 'NO_RESTRICTIONS' if flying or aquatic else 'ON_GROUND',
            'registered_dynasty_predicate_additions': list(predicate_notes[name]),
            'loaded_body_margin_blocks': 4 if aquatic else 1,
            'instance_check_default': {
                'spawn_rule': 'Inherited PathfinderMob comparison 0.0 >= 0.0.',
                'obstruction': ('Aquatic override uses world.isUnobstructed at the real entity box.'
                                if aquatic else 'Inherited Mob obstruction requires no liquid in the entity box and isUnobstructed.'),
            },
            'archived_per_species_native_rejection_stage': 'UNOBSERVED_BEYOND_CATEGORY_GATE',
        }
    checked(measurement['complete_scopes'] == measurement['closed'] == 283 and
            measurement['open'] == 0 and measurement['local_gate_return_observed'] is False, 'Historic category baseline changed')
    native_sources = {
        FORGE + 'common/world/ForgeBiomeModifiers.java': [(164, 175)],
        MC + 'world/level/biome/Biome.java': [(92, 94)],
        MC + 'server/level/ServerChunkCache.java': [(329, 359)],
        MC + 'world/level/NaturalSpawner.java': [(71, 79), (103, 110), (148, 185), (208, 225), (244, 264),
                                               (298, 328), (499, 506)],
        MC + 'world/entity/MobCategory.java': [(7, 14), (45, 51)],
        MC + 'world/entity/SpawnPlacements.java': [(53, 67), (177, 181)],
        MC + 'world/entity/PathfinderMob.java': [(17, 27)],
        MC + 'world/entity/Mob.java': [(836, 842)],
        FORGE + 'event/ForgeEventFactory.java': [(202, 227), (278, 288)],
        FORGE + 'event/entity/living/MobSpawnEvent.java': [(264, 274), (383, 402)],
        FORGE + 'common/ForgeInternalHandler.java': [(140, 147)],
        MC + 'world/level/entity/PersistentEntitySectionManager.java': [(78, 105)],
    }
    return {
        'registered_biome_observation': binding(observations),
        'historical_native_gate_receipt': binding(frozen_summary),
        'historical_category_scopes': {key: measurement[key] for key in
                                       ('complete_scopes', 'closed', 'open', 'native_global_cap',
                                        'local_gate_return_observed', 'species_specific_rejection_or_selection_inferred')},
        'common_phase_order': [
            'Forge ADD modifier writes the row under entity type category. Native biome/structure selection uses the resolved table.',
            'Persistent friendly CREATURE eligibility and category cap occur before weighted species selection.',
            'After table choice and position recheck, native placement type runs before the registered predicate and Forge SpawnPlacementCheck.',
            'The six share biome, world, loaded body, collision and local density rules inside the Dynasty placement predicate. '
            'The density query requires fewer than 20 secondary mobs and fewer than 3 of the exact species in the configured local region.',
            'Then native noCollision and spawn-density checks precede construction. Distance and Forge PositionCheck run on the created actor. '
            'The default PositionCheck calls its spawn rule and obstruction methods. Forge ALLOW or DENY chooses the result directly.',
            'The Dynasty EcologyManager listener adds an arena restriction and regional restrictions for EcologyRules members. '
            'The six audited IDs are outside that member list.',
            'An event cancellation suppresses initialization. The distinct spawn-cancel flag makes Forge deny the subsequent join. '
            'A finalization or join observation needs a successful same-object admission and a later living readback.',
        ],
        'documented_source_only_distinction': 'The dry candidate and clear collision shape can pass before a non-aquatic actor is rejected '
                                              'for liquid anywhere in its actual instance box. The aquatic override leaves the prior '
                                              'connected-water predicate in the earlier placement stage.',
        'species': species,
        'native_sources': source_ranges(archive, native_sources),
        'dynasty_sources': [
            local_evidence(JAVA / 'expansion/ExpansionContent.java', [(26, 30)]),
            local_evidence(file, [(15, 21), (34, 37), (55, 58)]),
            local_evidence(JAVA / 'expansion/SecondarySpawnHooks.java', [(19, 36), (41, 77)]),
            local_evidence(JAVA / 'entity/DynastySpawnPlacement.java', [(38, 47)]),
            local_evidence(behavior, [(25, 29), (125, 130)]),
            local_evidence(JAVA / 'blueprint/EcologyManager.java', [(46, 61), (165, 173)]),
            binding(ecology_rules),
        ],
    }


def same_uuid_oil(archive):
    old = ECOLOGY / 'live-run1/summary.json'
    old_summary = json.loads(old.read_bytes())
    oil = next(item for item in old_summary['material_proofs'] if item['id'] == 'lantern_oil')
    drop_cases = oil['proofs']
    checked(len(drop_cases) == 9 and all(row['pickup_event_lines'] == [] for row in drop_cases), 'Oil drop baseline changed')
    checked((old_summary['natural_material_death_drop_verified'], old_summary['material_pickup_exact_uuid_verified']) == (10, 9),
            'Material counts changed')
    oil_pools = {}
    for name in ('lantern_ghost', 'night_watchman'):
        path = DATA / f'loot_tables/entities/{name}.json'
        pool, = [p for p in json.loads(path.read_bytes())['pools']
                 if any(entry['name'] == 'dynasty:lantern_oil' for entry in p['entries'])]
        checked(pool['rolls'] == 1 and pool['conditions'] ==
                [{'condition': 'minecraft:killed_by_player'}, {'condition': 'minecraft:random_chance', 'chance': 0.55}], path)
        oil_pools[name] = {'file': binding(path), 'pool': pool}
    requests = {
        MC + 'world/entity/item/ItemEntity.java': [(343, 365), (388, 399)],
        MC + 'world/entity/player/Inventory.java': [(55, 66), (167, 205), (209, 223), (238, 279)],
        FORGE + 'event/ForgeEventFactory.java': [(491, 496), (913, 916)],
        FORGE + 'event/entity/player/PlayerEvent.java': [(389, 412)],
        MC + 'world/level/entity/PersistentEntitySectionManager.java': [(78, 105)],
        MC + 'world/entity/LivingEntity.java': [(2785, 2789)],
        MC + 'network/protocol/game/ClientboundTakeItemEntityPacket.java': [(7, 44)],
        MC + 'client/multiplayer/ClientPacketListener.java': [(787, 818)],
        MC + 'world/entity/ExperienceOrb.java': [(206, 236)],
    }
    return {
        'archived_summary': binding(old),
        'existing_drop_only_milestone': {'material_types_with_native_kill_drop': 10,
                                         'exact_uuid_pickup_types': 9, 'original_lantern_oil_drops': 9,
                                         'exact_original_lantern_oil_pickups': 0,
                                         'sample_lantern_death_lines': [p['death_event_line'] for p in drop_cases]},
        'loot_sources': oil_pools,
        'authoritative_route': [
            'Bind the natural mob and player-caused death to a positive oil stack and the admitted original ItemEntity UUID.',
            'On the server, ItemEntity.playerTouch reads delay, the original stack and its count. The pre-event can cancel the contact or yield ALLOW. '
            'The ordinary add call needs zero delay and the target-owner condition. ALLOW also enters the notification expression without calling Inventory.add.',
            'The stack reference is captured before the pre-event. Verify that the argument of Inventory.add is still the same object held by '
            'the ItemEntity immediately before the call. A pre-event setItem can replace the entity stack while the local variable retains the prior object.',
            'Inventory.add receives the current original ItemStack. Compatible selected-slot and offhand-40 stacks precede other matching main slots. '
            'If needed it uses a free main slot. The terminal no-progress iteration can return false after earlier survival insertion.',
            'Creative instabuild can erase an uninserted remainder and return true. Snapshot the main/offhand gains attributable to this call '
            'and the original stack debit before the server post event.',
            'On the default successful same-stack branch Forge publishes ItemPickupEvent with the original entity and a copied stack of the measured decrement. '
            'Then the server broadcasts take and discards an empty source. The subsequent source-count restoration must remain outside the debit comparison.',
        ],
        'client_packet_readback': [
            'ClientboundTakeItemEntityPacket carries source runtime entity ID, collector runtime entity ID and amount.',
            'The client looks up those IDs, substitutes the local player if the collector lookup is null, '
            'plays effects and shrinks or removes its own item representation.',
            'LivingEntity.take also broadcasts for arrows and XP orbs. The orb path broadcasts before spending XP on Mending and awarding any remainder.',
            'Use the server original UUID, same player UUID, same-contact event and attributable inventory increase for acceptance.',
        ],
        'dynasty_merit_scope': local_evidence(JAVA / 'DynastyWorldEvents.java', [(149, 159)]),
        'merit_interpretation': 'The Dynasty first-obtain handler listens to the pre-event. Award or flag evidence can precede retained inventory.',
        'previous_private_exporter_contract': binding(AUDIT / 'general-lantern-oil-next-private-exporter-boundary-20261126.json'),
        'native_sources': source_ranges(archive, requests),
    }


def trader_reference(archive, data):
    requests = {
        MC + 'server/MinecraftServer.java': [(331, 344)],
        MC + 'server/level/ServerLevel.java': [(379, 384)],
        MC + 'world/entity/npc/WanderingTraderSpawner.java': [(25, 162)],
        MC + 'world/level/storage/PrimaryLevelData.java': [(122, 129), (201, 205), (441, 464)],
        MC + 'world/entity/EntityType.java': [(387, 399), (402, 429)],
        MC + 'world/entity/npc/WanderingTrader.java': [(210, 245)],
    }
    member = 'data/minecraft/tags/worldgen/biome/without_wandering_trader_spawns.json'
    raw = data.read(member)
    return {
        'status': 'FIXED_SOURCE_CANDIDATE_PENDING_INDEPENDENT_REVIEW',
        'whole_mechanism': 'Custom merchant clock with persisted attempt state, meeting-point or player anchor, bounded placement and EVENT birth.',
        'observations': [
            'Server installs the trader in its Overworld custom spawner list. The class checks its trader gamerule before elapsed time.',
            'It starts with a 1200-tick probe cadence and persists decremented 24000-tick delay state. At the due attempt it stores an increased '
            'chance before testing the old value. The reset after success sets the local value to 25.',
            'It treats no available player as success before the one-in-ten gate. The positive scheduler return therefore needs an independent entity receipt.',
            'With a chosen player, a MEETING POI in 48 blocks is used if available, otherwise the player position. Up to 10 surface samples apply '
            'physical ON_GROUND support, then a separate collision-volume test and a biome exclusion tag.',
            'EntityType.spawn uses EVENT finalization and returns a constructed entity after the world add request. '
            'The merchant UUID, wander anchor and restriction are written after that return.',
        ],
        'dynasty_use': 'Classify an actor found at a road or market by its actual producer, finalization reason and admitted UUID. '
                       'The merchant scheduler illustrates a distinct event origin beside a naturally selected creature.',
        'overlap_docket': {
            'EA-0011': 'Existing trader companion finalization and expiry mechanism. Merchant initial attempt clock and MEETING anchor are the review unit.',
            'EA-0031': 'Existing cat POI density/local replenishment policy.',
            'EA-0032': 'Existing threatened village hostile wave policy.',
            'EA-0034': 'Existing patrol attempt migration with non-village player selection.',
        },
        'required_independent_review': {
            'review_unit': 'Read all listed source spans and the complete base biome tag. Compare the cited prior accepted units.',
            'world_admission_check': 'Read the previously bound EntityType and PersistentEntitySectionManager source. '
                                     'Tie any later runtime claim to an admitted entity and fresh UUID readback.',
        },
        'base_data': {'member': member, 'sha256': sha256(raw).hexdigest(), 'value': json.loads(raw)},
        'source': source_ranges(archive, requests),
        'credit_added': 0,
    }


def portal_random_tick_reference(archive, data):
    requests = {
        MC + 'server/level/ServerChunkCache.java': [(349, 362)],
        MC + 'server/level/ServerLevel.java': [(466, 487)],
        MC + 'world/level/block/Blocks.java': [(333, 335)],
        MC + 'world/level/block/NetherPortalBlock.java': [(48, 62)],
        MC + 'world/entity/Entity.java': [(496, 509), (2048, 2058)],
        MC + 'world/entity/EntityType.java': [(387, 399), (415, 429)],
        MC + 'world/Difficulty.java': [(9, 26)],
    }
    dims = {}
    for name in ('overworld', 'the_nether', 'the_end'):
        key = f'data/minecraft/dimension_type/{name}.json'
        raw = data.read(key)
        dims[name] = {'member': key, 'sha256': sha256(raw).hexdigest(), 'natural': json.loads(raw)['natural']}
    checked([row['natural'] for row in dims.values()] == [True, False, False], 'Base dimension policy changed')
    return {
        'status': 'FIXED_SOURCE_CANDIDATE_PENDING_INDEPENDENT_REVIEW',
        'whole_mechanism': 'Installed portal block random tick selects a grounded STRUCTURE-origin creature and starts its portal cooldown.',
        'observations': [
            'The registered portal block opts into random ticks. The chunk tick loop invokes it when the block is randomly selected.',
            'The producer gates on a natural dimension type, doMobSpawning and a difficulty-scaled draw out of 2000.',
            'It descends the contiguous portal column from the sampled cell to the first other block and applies that support block’s '
            'isValidSpawn for Zombified Piglin.',
            'EntityType.spawn creates the actor above the support using STRUCTURE origin and requests world admission. '
            'The producer sets the cooldown on the returned object. A later portal collision uses that cooldown to delay transport.',
        ],
        'dynasty_use': 'An automatic birth near a generated or player-built location can originate in a block tick. '
                       'Capture the producer and finalized spawn reason when assessing a NATURAL checklist.',
        'overlap_docket': {
            'EA-0035': 'Accepted ender pearl impact creates an encounter before relocation.',
            'EA-0052': 'Accepted grave-soil block tick chooses a local undead distribution and consumes source after admitted add.',
            'EA-0088': 'Accepted item dimension transfer preserves the travelling entity identity before a possible merge.',
        },
        'required_independent_review': {
            'review_unit': 'Read the listed tick, support, EntityType and cooldown source spans and all three exact base dimension JSON files.',
            'closure': 'Compare its block origin and post-request cooldown with the three cited accepted batches. '
                       'The successful admission requirement is inherited from the linked native add contract.',
        },
        'base_dimensions': dims, 'source': source_ranges(archive, requests), 'credit_added': 0,
    }


def finalize_spawn_redirect():
    with ZipFile(FORGE_UNIVERSAL) as archive:
        index = archive.read('META-INF/coremods.json')
        js_member = json.loads(index)['method_redirector']
        raw = archive.read(js_member)
        targets_member = 'coremods/finalize_spawn_targets.json'
        targets_raw = archive.read(targets_member)
        targets = json.loads(targets_raw)
        checked(MC + 'world/level/NaturalSpawner' in targets and MC + 'world/entity/EntityType' in targets and
                b'"onFinalizeSpawn"' in raw, 'Native FinalizeSpawn redirect changed')
    return {'manifest_sha256': sha256(index).hexdigest(),
            'redirector': {'member': js_member, 'sha256': sha256(raw).hexdigest(), 'ranges': ranges(raw, [(1, 16), (33, 43)])},
            'targets': {'member': targets_member, 'sha256': sha256(targets_raw).hexdigest(),
                        'audited_targets': [MC + 'world/level/NaturalSpawner', MC + 'world/entity/EntityType']}}


def historical_sign_subitem():
    old = DOCS / 'cod4-before-ecology-24births.txt'
    old_line = old.read_text().splitlines()[20]
    checked('[-6520,-2626]' in old_line and 'BlockEntity.level' in old_line, 'Historic COD4-1 source line changed')
    records = DOCS / 'wangsi-sign-native-acceptance'
    receipt = records / 'verification.json'
    result = json.loads(receipt.read_bytes())
    checked(result['status'] == 'NATIVE_GENERATION_AND_SAVE_REOPEN_PASS', receipt)
    evidence_files = {}
    for name, digest in result['files'].items():
        info = binding(records / name)
        checked(info['sha256'] == digest, name)
        evidence_files[name] = info
    inputs = json.loads((records / 'input-manifest.json').read_bytes())
    patch, = inputs['changes_from_prior_native_failure_baseline']
    patch_info = binding(ROOT / patch)
    phases = {phase: json.loads((records / f'{phase}.json').read_bytes()) for phase in ('generate', 'reopen')}
    processes = {phase: json.loads((records / f'{phase}-process.json').read_bytes()) for phase in phases}
    checked(all(row['exit_code'] == 0 and row['native_status'] == 'PASS' for row in processes.values()), 'Wangsi exits')
    checked(all(row['native_FULL_request_chunk'] == [-6520, -2626] and row['full_chunks'] == row['pieces'] == 48
                and row['save_completed'] is True for row in phases.values()), 'Wangsi generated scope')
    signs = phases['generate']['observations']
    checked(signs == phases['reopen']['observations'] and len(signs) == 4 and
            all(len(row['messages']) == 4 and row['has_level'] and row['can_survive'] for row in signs), 'Wangsi sign evidence')
    return {
        'historical_line': {'file': binding(old), 'line': 21, 'text': old_line},
        'archived_case_status': 'HISTORICAL_WANGSI_SIGN_CRASH_SUBITEM_ACCEPTED',
        'acceptance_receipt': binding(receipt), 'evidence_files': evidence_files,
        'previous_failing_chunk': [-6520, -2626],
        'full_chunks_each_phase': 48,
        'same_sign_nbt_records_after_reopen': 4,
        'same_chinese_text_rows_after_reopen': 16,
        'current_patch': patch_info,
        'current_patch_exact_match': patch_info['sha256'] == inputs['wangsi_patch_sha256'],
        'scope': 'Same historical case in normal generation and save reopen. COD4-1 natural births, actual scenes '
                 'and player material acquisition retain their own native evidence requirements.',
    }


def main():
    checklist = ROOT.parent / 'code x提示词/cod4.txt'
    raw = checklist.read_bytes()
    lines = raw.decode().splitlines()
    checked(len(lines) >= 106 and '24/30' in lines[20] and '9/10' in lines[20], 'COD4-1 line changed')
    checked('材料来源' in lines[105] and '实际可达' in lines[105], 'COD4-11 line changed')
    ledger = json.loads(LEDGER.read_bytes())
    accepted = {row['id']: row for row in ledger['accepted']}
    audit_input = {}
    for path in (MAPPED, BASE_DATA, FORGE_UNIVERSAL):
        info = binding(path)
        checked(info['sha256'] == ARCHIVE_DIGESTS[path], path)
        audit_input[info['path']] = info
    with ZipFile(MAPPED) as archive, ZipFile(BASE_DATA) as data:
        birth = birth_phases(archive)
        oil = same_uuid_oil(archive)
        trader = trader_reference(archive, data)
        portal = portal_random_tick_reference(archive, data)
    for reference in (trader, portal):
        for key, difference in reference['overlap_docket'].items():
            row = accepted[key]
            batch = ROOT / row['batch']
            info = binding(batch)
            checked(info['sha256'] == row['batch_sha256'], key)
            reference['overlap_docket'][key] = {'difference': difference, 'semantic_key': row['semantic_key'],
                                               'prior_batch': info}
    print(json.dumps({
        'date': '2026-11-29',
        'status': 'OFFLINE_NATIVE_PHASES_AND_REFERENCE_CANDIDATE',
        'input_archives': audit_input,
        'formal_ledger': binding(LEDGER),
        'formal_count': ledger['independently_accepted'],
        'native_counts': {'births': '24/30', 'same_uuid_material_pickup': '9/10'},
        'six_species': birth,
        'same_uuid_oil': oil,
        'forge_finalize_spawn_redirect': finalize_spawn_redirect(),
        'new_fixed_references': {'wandering_trader_custom_clock': trader, 'nether_portal_block_random_birth': portal},
        'checklist_scope': {
            'external_path': str(checklist), 'sha256': sha256(raw).hexdigest(),
            'original_lines': {'COD4-1 line 21': lines[20], 'COD4-11 line 106': lines[105]},
            'archived_completed_subscope': 'Native kill to positive world material drop is established for the old 10/10 sample, '
                                           'including nine original lantern oil UUID records. The current line 21 already retains '
                                           'the outstanding pickup, six births and scene acceptance.',
            'historical_wangsi_closed_subitem': historical_sign_subitem(),
            'independently_removable_line_found': False,
        },
        'formal_credit_added': 0,
        'native_credit_added': 0,
        'games_started': 0,
    }, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
