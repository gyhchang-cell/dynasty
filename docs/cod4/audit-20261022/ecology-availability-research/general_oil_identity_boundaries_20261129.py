"""Read pinned server sources and two previously unprojected archived pickup examples."""

from hashlib import sha256
import json
from zipfile import ZipFile

from general_ecology_gap_audit_20261129 import AUDIT, ROOT, MAPPED, binding, checked, ranges
from general_fixed_ecology_references_20261129 import ARCHIVE_DIGESTS, FORGE, MC, source_ranges


def anchored(archive, member, spans):
    lines = archive.read(member).splitlines(keepends=True)
    for first, last, tokens in spans:
        excerpt = b''.join(lines[first - 1:last])
        checked(all(token.encode() in excerpt for token in tokens), (member, first, last))
    return source_ranges(archive, {member: [(first, last) for first, last, _ in spans]})


def capture_sources(archive):
    requests = {
        'stack_replacement': {
            MC + 'world/entity/item/ItemEntity.java': [
                (343, 364, ('ItemStack itemstack = this.getItem()', 'onItemPickup(this', 'itemstack.copy()',
                            'getInventory().add(itemstack)', 'firePlayerItemPickupEvent', 'this.discard()')),
                (388, 400, ('get(DATA_ITEM)', 'set(DATA_ITEM,', 'setEntityRepresentation(this)')),
            ],
            MC + 'network/syncher/SynchedEntityData.java': [
                (123, 135, ('ObjectUtils.notEqual', 'dataitem.setValue', 'onSyncedDataUpdated')),
            ],
            FORGE + 'event/ForgeEventFactory.java': [
                (491, 496, ('new EntityItemPickupEvent', 'EVENT_BUS.post', 'Result.ALLOW')),
                (913, 916, ('EVENT_BUS.post(new PlayerEvent.ItemPickupEvent',)),
            ],
            FORGE + 'event/entity/player/PlayerEvent.java': [
                (389, 412, ('getOriginalEntity()', 'getStack()')),
            ],
            MC + 'world/item/ItemStack.java': [
                (282, 295, ('"id"', '"Count"', '"tag"', '"ForgeCaps"')),
                (459, 465, ('areCapsCompatible',)),
                (846, 858, ('this.entityRepresentation = p_41637_',)),
            ],
        },
        'same_tick_contacts': {
            MC + 'server/MinecraftServer.java': [(906, 909, ('getConnection().tick()',))],
            MC + 'server/network/ServerConnectionListener.java': [
                (133, 156, ('synchronized(this.connections)', 'iterator.next()', 'connection.tick()')),
            ],
            MC + 'network/Connection.java': [(259, 264, ('tickablepacketlistener.tick()',))],
            MC + 'server/network/ServerGamePacketListenerImpl.java': [(258, 264, ('this.player.doTick()',))],
            MC + 'server/level/ServerPlayer.java': [(464, 468, ('super.tick()',))],
            MC + 'world/entity/player/Player.java': [
                (510, 534, ('!this.isSpectator()', 'this.level().getEntities', '!entity.isRemoved()', 'this.touch(entity)')),
                (559, 561, ('p_36278_.playerTouch(this)',)),
            ],
            MC + 'world/entity/player/Inventory.java': [
                (238, 277, ('this.add(-1', 'this.addResource', 'this.player.getAbilities().instabuild',
                            'getCount() < i')),
            ],
        },
        'disk_reopen': {
            MC + 'world/entity/Entity.java': [
                (142, 147, ('ENTITY_COUNTER.incrementAndGet',)),
                (220, 224, ('Mth.createInsecureUUID',)),
                (1579, 1615, ('shouldSave()', 'saveWithoutId', 'putUUID("UUID"')),
                (1711, 1719, ('hasUUID("UUID")', 'getUUID("UUID")')),
                (1749, 1753, ('readAdditionalSaveData',)),
                (3541, 3565, ('DISCARDED(true, false)', 'UNLOADED_TO_CHUNK(false, true)')),
            ],
            MC + 'world/entity/item/ItemEntity.java': [
                (298, 339, ('"Age"', '"PickupDelay"', '"Lifespan"', '"Thrower"', '"Owner"', '"Item"',
                            'ItemStack.of', 'this.discard()')),
            ],
            MC + 'world/item/ItemStack.java': [(163, 192, ('"ForgeCaps"', 'verifyTagAfterLoad', 'return EMPTY'))],
            MC + 'world/level/chunk/storage/EntityStorage.java': [
                (45, 66, ('loadAsync', 'upgradeChunkTag', 'EntityType.loadEntitiesRecursive')),
                (81, 109, ('save(compoundtag1)', 'writeChunkPos', 'worker.store')),
            ],
            MC + 'world/entity/EntityType.java': [
                (528, 539, ('.load(',)),
                (562, 587, ('loadStaticEntity', 'loadEntityRecursive')),
                (605, 612, ('Optional.empty()',)),
            ],
            MC + 'world/level/entity/PersistentEntitySectionManager.java': [
                (61, 105, ('knownUuids.add', 'EntityJoinLevelEvent', 'entitysection.add')),
                (227, 231, ('this.loadingInbox::add',)),
                (256, 264, ('this.addEntity(p_157593_, true)', 'entity.onAddedToWorld()')),
            ],
            MC + 'server/level/ServerLevel.java': [(1116, 1120, ('this.getEntities().get(p_8792_)',))],
            FORGE + 'event/entity/EntityJoinLevelEvent.java': [(41, 62, ('this.loadedFromDisk', 'return loadedFromDisk'))],
        },
        'player_inventory_custody': {
            MC + 'world/level/storage/PlayerDataStorage.java': [
                (26, 38, ('getStringUUID()', 'writeCompressed', 'Util.safeReplaceFile', 'firePlayerSavingEvent')),
                (42, 61, ('readCompressed', 'p_78436_.load(', 'firePlayerLoadingEvent')),
            ],
            MC + 'world/entity/player/Player.java': [
                (607, 613, ('RULE_KEEPINVENTORY', 'inventory.dropAll()')),
                (640, 653, ('new ItemEntity', 'setPickUpDelay(40)', 'setThrower')),
                (730, 735, ('UUIDUtil.getOrCreatePlayerUUID', 'getList("Inventory"', 'inventory.load')),
                (766, 772, ('put("Inventory"', 'inventory.save')),
            ],
            MC + 'world/entity/player/Inventory.java': [
                (392, 439, ('"Slot"', 'ItemStack.of', 'j - 150')),
                (513, 524, ('this.player.drop', 'list.set(i, ItemStack.EMPTY)')),
                (570, 576, ('setItem(i, p_36007_.getItem(i))',)),
            ],
            MC + 'world/entity/item/ItemEntity.java': [(56, 65, ('this(EntityType.ITEM', 'this.setItem(p_149667_)'))],
            MC + 'server/level/ServerPlayer.java': [
                (1118, 1139, ('getInventory().replaceWith', 'RULE_KEEPINVENTORY')),
                (1526, 1543, ('captureDrops().add', 'this.level().addFreshEntity(itementity)')),
            ],
            MC + 'server/players/PlayerList.java': [
                (425, 443, ('new ServerPlayer', 'serverplayer.restoreFrom', 'serverplayer.setId')),
                (479, 488, ('addRespawnedPlayer', 'playersByUUID.put', 'firePlayerRespawnEvent')),
            ],
        },
    }
    bound = {}
    for subject, members in requests.items():
        bound[subject] = {}
        for member, spans in members.items():
            bound[subject].update(anchored(archive, member, spans))
    return bound


def non_oil_comparisons():
    base = AUDIT.parent / 'ecology-acceptance/live-run1'
    summary_path = base / 'summary.json'
    ref = AUDIT / 'general-ecology-historical-uuid-recheck-20261122.json'
    summary, previous = [json.loads(p.read_bytes()) for p in (summary_path, ref)]
    path = base / 'events.jsonl'
    cache = binding(path)
    checked(cache == previous['historical_source'] and cache['sha256'] == summary['events_sha256_at_summary'], path)
    rows = {row['death_event_line']: row for report in summary['material_proofs'] if report['id'] == 'crab_shell'
            for row in report['proofs']}
    selected = [rows[line] for line in (6860, 10215)]
    wanted = {n for row in selected for n in
              (row['natural_spawn_event_line'], row['death_event_line'], *row['pickup_event_lines'])}
    raw = {}
    with path.open('rb') as stream:
        for number, line in enumerate(stream, 1):
            if number > max(wanted):
                break
            if number in wanted:
                raw[number] = line
    results = []
    prior_ids = {row['item_entity_uuid'] for row in previous['same_original_item_pickup_positive_controls']}
    for report in selected:
        nums = [report['natural_spawn_event_line'], report['death_event_line'], *report['pickup_event_lines']]
        birth, death, pickup = (json.loads(raw[n]) for n in nums)
        drop, = death['drops']
        checked(birth['kind'] == 'confirmed_natural_spawn' and birth['loaded_from_disk'] is False
                and any('NaturalSpawner.spawnCategoryForPosition' in frame for frame in birth['native_spawn_stack'])
                and death['kind'] == 'natural_entity_death_drops' and death['actual_player_damage'] is True
                and birth['uuid'] == death['uuid'] == report['natural_mob_uuid']
                and drop['entity_uuid'] == pickup['pickup_item_entity_uuid'] == report['actual_drop_entity_uuid']
                and drop['entity_uuid'] not in prior_ids
                and pickup['kind'] == 'native_item_pickup' and nums == sorted(nums)
                and birth['game_tick'] < death['game_tick'] < pickup['game_tick']
                and drop['item'] == pickup['item'] == 'dynasty:crab_shell'
                and drop['count'] == pickup['count'] == 1 and drop['stack'] == pickup['stack'], nums)
        results.append({
            'mob_uuid': birth['uuid'], 'item_entity_uuid': drop['entity_uuid'],
            'damage_owner_uuid': death['owner'], 'pickup_player_uuid': pickup['player'],
            'item': pickup['item'], 'count': pickup['count'], 'rendered_stack': pickup['stack'],
            'game_ticks': [birth['game_tick'], death['game_tick'], pickup['game_tick']],
            'raw_line_sha256': {str(n): sha256(raw[n]).hexdigest() for n in nums},
            'pickup_top_level_fields': sorted(pickup),
        })
    first, second = results
    checked(first['pickup_player_uuid'] == second['pickup_player_uuid']
            and first['rendered_stack'] == second['rendered_stack']
            and first['item_entity_uuid'] != second['item_entity_uuid'], 'distinct-item comparison changed')
    return {'archive': cache, 'summary': binding(summary_path), 'earlier_projected_control_receipt': binding(ref),
            'samples': results, 'reading': (
                'Two retained real pickups have the same player, item, count and stack text and different original entities. '
                'The comparator demonstrates why those four shared fields cannot substitute for the drop UUID. '
                'Historical exact-UUID event evidence only. These are separate ticks, without call-bound inventories, '
                'competing-player records or a restart witness. No oil event window was parsed.')}


def event_dispatch():
    cache = ROOT / ('tools/cod4/ecology-acceptance/.work/gradle-home/caches/modules-2/files-2.1/'
                    'net.minecraftforge/eventbus/6.0.5')
    source = cache / '9e63113e81f9d25c5082ba61df851935d510957/eventbus-6.0.5-sources.jar'
    binary = cache / '699143dd438431d06b57416944f7cedbe52e1475/eventbus-6.0.5.jar'
    plan = (AUDIT.parent / 'ecology-native-acceptance/inputs-01/runtime-04/launch-plan.json')
    source_binding, binary_binding = binding(source), binding(binary)
    checked(source_binding['sha256'] == '04520b2cbaa8d9b34c84d095f108d3788977722d5451637eb73cfc27f5ad559b'
            and binary_binding['sha256'] == 'ae8bd4ea6b32509ace6dba904698b52e13d222625488c8291a05ab870e66c1dd',
            'EventBus artifacts changed')
    argv = json.loads(plan.read_bytes())['argv']
    checked(any('/eventbus/6.0.5/eventbus-6.0.5.jar' in part for part in argv), 'Archived EventBus version moved')
    with ZipFile(source) as archive:
        dispatch = anchored(archive, 'net/minecraftforge/eventbus/EventBus.java',
                            [(294, 324, ('IEventListener::invoke', 'getListeners(busID)',
                                         'wrapper.invoke(listeners[index], event)', 'event.isCanceled()'))])
    return {'source': source_binding, 'version_matched_local_binary': binary_binding,
            'archived_configuration': binding(plan), 'dispatch': dispatch,
            'reading': 'The recorded QA command names version 6.0.5. Its local matching-version source invokes event '
                       'listeners directly in a loop before returning cancellation. A nested call from a subscriber '
                       'can interleave in the originating server call. This check reads retained configuration and '
                       'cache artifacts and provides no fresh process evidence.'}


def main():
    mapped = binding(MAPPED)
    checked(mapped['sha256'] == ARCHIVE_DIGESTS[MAPPED], MAPPED)
    with ZipFile(MAPPED) as archive:
        sources = capture_sources(archive)

    parent = AUDIT / 'general-ecology-six-species-phase-and-oil-provenance-20261129.json'
    contract = AUDIT / 'general_oil_pickup_audit_20261126.py'
    eligibility = AUDIT / 'general-lantern-oil-historical-field-contract-rejection-20261126.json'
    custody = AUDIT / 'general-lantern-oil-original-uuid-container-custody-20261123.json'
    observer = ROOT / 'tools/cod4/ecology-acceptance/src/EcologyLiveAcceptance.java'
    observer_data = observer.read_bytes()
    observer_line = observer_data.splitlines()[78]
    excluded = json.loads(custody.read_bytes())['historic_targeted_crosscheck']['recorded_saved_main_inventory']
    old = json.loads(parent.read_bytes())
    checked(old['native_counts'] == {'births': '24/30', 'same_uuid_material_pickup': '9/10'}
            and excluded['saved_entity_region_original_oil_uuids'] == 0, 'prior baseline changed')
    checked(b'pickup(PlayerEvent.ItemPickupEvent e)' in observer_line and b'equals("EcologyQA")' in observer_line
            and b'getOriginalEntity().getUUID()' in observer_line, 'Archived pickup observer changed')
    product = {
        'stage': 'OFFLINE_SOURCE_AND_EXISTING_ARCHIVE_COMPARISON',
        'date_asia_shanghai': '2026-11-29',
        'mapped_source_archive': mapped,
        'prior_reporting': {
            'pickup_source_and_55_percent_configuration': binding(parent),
            'v1_contract': {'file': binding(contract), 'ranges': ranges(contract.read_bytes(), [(78, 117), (119, 183)])},
            'earlier_literal_historical_rejection': binding(eligibility),
            'archived_custody': {'report': binding(custody), 'saved_main_inventory_projection': excluded},
            'archived_observer_visibility': {
                'source': binding(observer), 'pickup_handler': ranges(observer_data, [(79, 79)]),
                'scope': 'The retained observer records post-event pickup only for the EcologyQA profile. '
                         'It has no evidence of another profile’s attempt, owner gate or before/add/after slots.',
            },
        },
        'historical_comparison': non_oil_comparisons(),
        'event_dispatch_comparator': event_dispatch(),
        'decisions': {
            'stack_replacement': {
                'observed_in_server_source': (
                    'ItemEntity captures its local ItemStack, Item and count before the synchronous Forge pre-event. '
                    'It subsequently copies and ordinarily passes the captured reference to Inventory.add. '
                    'Replacing the synchronized DATA_ITEM does not rebind that local. In-place mutations leave the '
                    'pointer unchanged. The post event precedes discard and count restoration on the captured object. '
                    'Either callback can alter what a later live stack lookup observes.'),
                'capture': (
                    'At contact and again at the exact add entry, compare reference equality of the live stack, '
                    'captured operand and actual argument. Track in-place changes with a typed fingerprint and source '
                    'debit provenance. Observe the add exit before the post event. Join the local debit to the live '
                    'remainder and attributed destination gains; log any later changes in separate ordered entries.'),
                'v1_boundary': (
                    'v1 has a claimed same-stack call and a completeness bit. Its world-lineage schema describes only '
                    'debits and merges. Replacement or uninstrumented changes leave lineage incomplete; neither '
                    'equal serialization nor a retained ItemStack entityRepresentation sets the same-stack claim.'),
            },
            'same_tick_contacts': {
                'observed_in_server_source': (
                    'The ordinary server tick walks connections serially and calls each ServerPlayer.doTick. The nearby '
                    'entity scan skips removed items and can consider the same still-live item for a later player. '
                    'The current captured source delay and target-owner predicates gate the ordinary branch; the Forge '
                    'pre-event can already have run before the owner check. A surviving remainder or a first denied '
                    'contact leaves a possible later attempt. Synchronous mod callbacks may nest additional contacts.'),
                'capture': (
                    'Record per-contact monotonic order and parent scope before dispatch, with the attempted player UUID, '
                    'actual destination player UUID, world/dimension, source UUID, owner, delay, route and counts. '
                    'Keep denied contacts and all verified debits. A later player must prove its own scoped transaction. '
                    'Bind a distinct call and recipient even if another contact shares the same server tick.'),
                'v1_boundary': (
                    'The current expected player and exact contact scope describe one proof at a time. Reentrant '
                    'changes or a surviving partial transfer may require additional provenance and stay pending when '
                    'the transaction cannot be attributed in the recorded order.'),
            },
            'disk_reopen': {
                'observed_in_server_source': (
                    'Entity NBT stores the UUID, while the disk load creates an object and restores that UUID if present. '
                    'It reconstructs stack contents and owner, thrower, age, delay and lifespan. The chunk entity '
                    'loader routes through Forge EntityJoinLevelEvent with loadedFromDisk true and the UUID index. '
                    'That event runs before admission, and the pending-load code calls onAddedToWorld regardless of '
                    'the returned admission boolean. A callback alone therefore does not prove a living indexed object.'),
                'capture': (
                    'For any future separate cross-session proof, bind an immutable world and dimension, the original '
                    'admission, the actual committed entity record and its location, complete intervening custody, '
                    'the new session identity, disk-backed load and same-object live lookup after successful admission. '
                    'Then bind the later collector and new-session inventory transaction. The runtime entity number '
                    'and Java/stack objects belong to their own process. A same-name world or an older matching save '
                    'alone leaves this connection unproven.'),
                'v1_boundary': (
                    'Current v1 demands a single session UUID and rejects a mixed-session packet. The archived save '
                    'projection had zero original oil UUIDs and no attributable inventory transaction. It cannot '
                    'identify whether an item was removed, stored, replaced or ever available after reopen.'),
            },
        },
        'fixed_custody_comparator': {
            'scope': 'Pinned native source comparison of player re-drop, player respawn and disk-backed inventory load.',
            'observations': [
                'A spill or toss can wrap the same carried ItemStack in a newly constructed ItemEntity. Its world UUID '
                'is generated for that new entity. The server can capture the drop before requesting actual admission.',
                'Respawn can construct a replacement ServerPlayer and reuse the old numeric entity ID. Inventory slot '
                'references can move through replaceWith under the keep rules. The live player instance changes.',
                'Player disk save records stack slot contents in separate UUID-keyed .dat files from the chunk entity '
                'region. Loading reconstructs ItemStack instances. Establish a link between the independent snapshots '
                'through the original cause and observed transaction.',
            ],
            'interpretation': (
                'A retained inventory stack, a matching actor identity or a newly re-dropped equal stack needs the '
                'original admission-to-contact and attributed add chain for strict pickup proof. For a restart proof, '
                'bind each actual save/load record and its session independently.'),
        },
        'bound_server_sources': sources,
        'counts_preserved': {'formal': '91/1000', **old['native_counts']},
        'formal_credit_added': 0,
        'native_credit_added': 0,
        'game_starts': 0,
    }
    print(json.dumps(product, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
