"""Bind independent paid-work, nested pickup and material attribution references."""

import argparse
from hashlib import sha1, sha256
import json
from math import floor
from zipfile import ZipFile

from general_ecology_gap_audit_20261129 import AUDIT, MAPPED, ROOT, binding, checked, ranges
from general_fixed_ecology_references_20261129 import ARCHIVE_DIGESTS, FORGE, LEDGER, MC, source_ranges
from general_oil_historical_field_join_20261129 import record
from general_oil_player_stat_continuity_20261203 import load


SOURCE_ROOT = ROOT / 'tools/cod4/legacy-migration-acceptance/.work/sources'
TREE_ROOT = ROOT / 'tools/cod4/immune-feedback-research/sources'
LEGACY = AUDIT.parent / 'legacy-migration-acceptance/reviewed.jsonl'
OCC = 'src/main/java/com/klikli_dev/occultism/'
BOT = 'Xplat/src/main/java/vazkii/botania/'
EMBER = 'src/main/java/teamroots/embers/'


def fixed_source(repo, revision, members, separate_tree=False):
    name = repo.replace('/', '__')
    source = SOURCE_ROOT / name
    tree_root = TREE_ROOT / name if separate_tree else source
    meta = source / 'source.json'
    tree_meta = tree_root / 'source.json'
    tree = tree_root / 'tree.json'
    archive_receipt, tree_receipt, index = (load(path) for path in (meta, tree_meta, tree))
    checked(archive_receipt['repo'] == tree_receipt['repo'] == repo
            and archive_receipt['sha'] == tree_receipt.get('commit', tree_receipt.get('sha')) == index['sha'] == revision
            and index['truncated'] is False and index['url'].endswith('/' + revision), tree)
    if 'tree_sha256' in tree_receipt:
        checked(tree_receipt['tree_sha256'] == binding(tree)['sha256'], tree)
    by_path = {entry['path']: entry for entry in index['tree'] if entry['type'] == 'blob'}
    result = {}
    for relative, spans in members.items():
        path = source / relative
        raw = path.read_bytes()
        oid = sha1(f'blob {len(raw)}\0'.encode() + raw).hexdigest()
        entry = by_path[relative]
        checked((oid, len(raw)) == (entry['sha'], entry['size'])
                and all(0 < start <= end <= len(raw.splitlines()) for start, end in spans), path)
        result[relative] = {'file': binding(path), 'git_blob': oid, 'spans': ranges(raw, spans)}
    return {'repo': repo, 'revision': revision, 'fetch_receipt': binding(meta),
            'pinned_tree_receipt': binding(tree_meta), 'pinned_tree': binding(tree), 'members': result}


def compare(ids):
    rows = load(LEDGER)['accepted'][:100]
    by_id = {row['id']: row['semantic_key'] for row in rows}
    checked(len(by_id) == 100 and rows[-1]['id'] == 'EA-0101', LEDGER)
    digest = sha256(json.dumps(by_id, ensure_ascii=False, sort_keys=True).encode()).hexdigest()
    return {'first_100_scope_last_entry': 'EA-0101', 'ordered_id_semantics_sha256': digest,
            'closest_accepted_policies': {key: by_id[key] for key in ids}}


def legacy_receipt(id):
    offset = 0
    with LEGACY.open('rb') as stream:
        for i, raw in enumerate(stream, 1):
            if id.encode() in raw and (parsed := json.loads(raw))['candidate_id'] == id:
                return {'path': str(LEGACY.relative_to(ROOT)), 'raw': record(i, offset, raw),
                        'id': id, 'family': parsed['family'], 'status': parsed['status'],
                        'credit': parsed['credit'], 'application_limit': parsed['application_limit']}
            offset += len(raw)
    raise ValueError(id)


def occultism_trade():
    paths = {
        'common/entity/job/TraderJob.java': [(62, 84), (109, 164), (181, 250), (267, 278)],
        'common/entity/spirit/SpiritEntity.java': [(419, 442), (465, 481), (666, 673)],
        'common/entity/ai/goal/PickupItemsGoal.java': [(49, 63), (69, 93), (96, 121)],
        'crafting/recipe/SpiritTradeRecipe.java': [(51, 89), (143, 155)],
        'crafting/recipe/result/WeightedRecipeResult.java': [(28, 56)],
        'common/entity/job/event/ItemProcessingJobEvent.java': [(1, 32)],
        'util/ItemTransferUtil.java': [(36, 54)],
    }
    return {
        'stage': 'fixed_occultism_trader_irreversible_input_before_optional_destination',
        'source': fixed_source('klikli-dev/occultism', '2373141325d6bcfabf1a03b28eb647e19ab745ee',
                               {OCC + p: s for p, s in paths.items()}, separate_tree=True),
        'comparison': compare(('EA-0023', 'EA-0027', 'EA-0049', 'EA-0062', 'EA-0066', 'EA-0099', 'EA-0100')),
        'existing_mineshaft_migration': legacy_receipt('bb3c9278d47cd414ab25'),
        'findings': [
            'The job factory ID and ingredient select the trader pool. The loose-item goal checks '
            'simulated partial admission before pathing, and later writes the unsent count back to '
            'the same item entity after actual insertion. The spirit reads its main-hand item '
            'from inventory slot zero. Arrival into another slot and actual conversion are separate.',
            'The job caches matching rows and their weighted results, rechecks the first matching '
            'recipe each tick, then performs up to min(round limit, held count) draws. Only a '
            'successful weighted draw shrinks one input. The input event copy is the entire '
            'held stack at that instant; the durable debit was one. An input event substitute '
            'does not change the earlier committed slot or the chosen draw.',
            'The processing event can replace or empty its result after the input debit. A '
            'dimensional extractor below the trader directs the result to an actual handler two '
            'blocks below. On this route the helper commits inserts and returns any remaining '
            'units, but the caller ignores that value and suppresses loose fallback whenever '
            'a handler is present. A full handler can accept zero while the input remains spent.',
            'Without a handler the code requests a world drop and tags a returned entity. The '
            'tag prevents trader re-collection until a short age condition only at target '
            'selection. A tagged entity is not reserved for a particular player. Save stores '
            'the process timer, but discovering the recipe again can reset it to zero.',
        ],
        'why_distinct': [
            'EA-0062 resolves one held currency to a destination toward a player. This job '
            'matches a type-specific recipe table, executes batches of one-unit debits and '
            'chooses a mutable post-debit result routed by a block. A payout suppression, '
            'partial inventory commit and loose drop are materially different outcomes.',
            'EA-0099 covers a machine receiver that observes actual remainder before claiming. '
            'The extractor path here does not inspect remainder. The pickup helper is support, '
            'not a separate mechanism for credit. The existing legacy mining receipt covers '
            'an independent machine and tool timing; it has no trader hand or result event.',
        ],
        'dynasty_evidence_fields': ['held slot, exact ingredient and quantity before/after',
                                    'selected recipe ID, units in result after event',
                                    'destination inventory or new loose entity UUID, actual remainder',
                                    'later claimant and matching accepted units'],
        'formal_or_native_credit_added': 0,
    }


def flower_pouch():
    paths = {
        BOT + 'common/item/FlowerPouchItem.java': [(49, 125), (147, 169)],
        BOT + 'common/item/ItemBackedInventory.java': [(23, 52)],
        BOT + 'common/helper/EntityHelper.java': [(24, 36)],
        BOT + 'test/item/FlowerPouchTest.java': [(1, 43)],
        'Forge/src/main/java/vazkii/botania/forge/ForgeCommonInitializer.java': [(388, 393)],
        'Fabric/src/main/java/vazkii/botania/fabric/mixin/ItemEntityFabricMixin.java': [(24, 40)],
    }
    source = binding(MAPPED)
    checked(source['sha256'] == ARCHIVE_DIGESTS[MAPPED], MAPPED)
    with ZipFile(MAPPED) as archive:
        platform = source_ranges(archive, {
            MC + 'world/entity/item/ItemEntity.java': [(343, 364)],
            FORGE + 'event/ForgeEventFactory.java': [(491, 496), (913, 916)],
        })
    return {
        'stage': 'fixed_botania_type_mapped_first_pouch_partial_pre_pickup_interception',
        'source': fixed_source('VazkiiMods/Botania', '0ddec883d6ec4c7be78525267e29cbf1bd98c672',
                               paths, separate_tree=True),
        'fixed_forge_control': {'archive': source, 'sources': platform},
        'comparison': compare(('EA-0050', 'EA-0066', 'EA-0088', 'EA-0098', 'EA-0099')),
        'findings': [
            'The pickup hook accepts only two exact block classes. Normal and double flowers map '
            'to separate sixteen-color slots in each item-backed bag. The current selected '
            'inventory index is skipped. The first bag able to receive any units wins this call, '
            'and another bag is not tried after a positive partial transfer.',
            'On partial insertion the callback shrinks the same loose ItemEntity stack and writes '
            'bag inventory NBT. The forced synchronized data change updates client representation. '
            'The callback calls player.take with the moved amount, then returns true to stop the '
            'ordinary pickup flow. The source provides no Stats.ITEM_PICKED_UP update on this path.',
            'The Fabric interception checks delay zero and the field named thrower before invoking '
            'the shared hook. The Forge event listener has no extra check in its callback and '
            'cancels on true. The fixed Forge pre-event runs before native target authorization, '
            'Inventory.add and the post-pickup event. A successful pouch transfer can therefore '
            'be observed only in the destination bag or the already changed ground stack if '
            'logging was limited to that normal post-event.',
            'Deliberate secondary-use against a block inventory is a distinct subsequent transfer '
            'of bag contents. The amount left in each bag slot comes from returned remainders. A '
            'container deposit is not itself a fresh player pickup or proof of another original UUID.',
        ],
        'why_distinct': [
            'EA-0098 covers original target UUID authorization and combining loose drops. '
            'The pouch is a typed nested destination selected during a player pre-pickup '
            'path, with different explicit Fabric and Forge interception gates.',
            'EA-0099 covers full-admission simulation by an automated receiver and a pickup '
            'callback from remainder accounting. Here the shared handler deliberately accepts '
            'the first positive partial direct-to-bag transfer and then cancels the remaining '
            'normal player path. The stock item-capability persistence itself adds no credit.',
        ],
        'dynasty_evidence_fields': ['original loose UUID and count', 'player and pre-event result',
                                    'bag slot, storage identity and exact inserted units',
                                    'original ground-stack count after interception'],
        'historical_application_limit': 'The held item was lantern oil, not one of the exact accepted flower '
                                        'types. This reference explains how to observe nested receipts. It '
                                        'does not supply a receiver in the historical lantern-oil case.',
        'formal_or_native_credit_added': 0,
    }


def embers_alchemy():
    paths = {
        'tileentity/TileEntityAlchemyTablet.java': [(205, 233), (286, 307), (323, 391)],
        'tileentity/TileEntityBeamCannon.java': [(225, 240)],
        'api/alchemy/AspectList.java': [(64, 71), (140, 169)],
        'api/alchemy/AlchemyResult.java': [(15, 47)],
        'api/event/AlchemyResultEvent.java': [(7, 52)],
        'api/upgrades/UpgradeUtil.java': [(87, 94)],
        'util/AlchemyUtil.java': [(21, 34), (41, 61)],
        'recipe/AlchemyRecipe.java': [(84, 113), (115, 133)],
    }
    exact = 300
    modeled = []
    for paid in (298, 299, 300, 301, 302):
        rounded = floor(max(0.0, 1.0 - abs(paid - exact) / exact) * 100.0 + 0.5) / 100.0
        modeled.append({'single_aspect_exact_target': exact, 'collected_ash': paid,
                        'rounded_accuracy': rounded, 'is_failure_before_event': rounded != 1.0})
    checked([row['is_failure_before_event'] for row in modeled] == [True, False, False, False, True], modeled)
    return {
        'stage': 'fixed_embers_early_presence_then_seeded_exactness_for_consumed_material',
        'source': fixed_source('DaedalusGame/EmbersRekindled', 'a2437713ea29ee9ca76b3e14f6e67f8e8862ccaa',
                               {EMBER + p: s for p, s in paths.items()}),
        'comparison': compare(('EA-0023', 'EA-0049', 'EA-0069', 'EA-0074', 'EA-0077', 'EA-0100')),
        'different_existing_ember_bore_migration': legacy_receipt('576c1dd01869d2c13532'),
        'synthetic_rounding_check_only': modeled,
        'findings': [
            'The tablet start looks up the recipe from the center and four outside slots. '
            'It scans a 7×7 planar pedestal square and uses per-aspect minima to start. The '
            'seeded exact value uses the world seed and recipe seed offset, with optional '
            'aspect salt; crossing minimum is not enough for the winning result.',
            'On the ten-angle cadence it rescans live pedestals, selects a pedestal with extractable '
            'ash, spends one and tallies the aspect of the current marker. At the end it resolves '
            'the currently installed ingredient recipe again. If the recipe vanished, the '
            'settlement branch has no progress reset; the spent ash has already left those slots.',
            'The result compares rounded accuracy against 1.0. Failure creates waste with '
            'per-aspect absolute deltas rather than enumerating the winning target. An upgrade '
            'event can choose the failure state, replacement failure stack and whether to '
            'consume the center and side ingredients. It does not reverse previously drained ash.',
            'The server requests a result or failure item, then resets progress and debits the '
            'selected ingredients without reading insertion success. The separate convenience '
            'method getResultInternal reverses a failure conditional; this receipt uses the live '
            'tablet call ordering above, not that separate method.',
        ],
        'why_distinct': [
            'EA-0077 and EA-0074 handle stored goods or finite archaeology sites with positive '
            'material discharge or an interruption. Embers repeatedly debits multiple physical '
            'aspect holders before reading the current recipe and can emit an intentional '
            'diagnostic material after failure. The shaped ordinary recipe is support only.',
            'EA-0023 and the legacy Ember Bore study use charged excavation. This tablet '
            'receives distinct physical supplies and can spend some before its recipe mutates. '
            'The seed-qualified exactness and graded failure payload are part of one mechanism.',
        ],
        'dynasty_evidence_fields': ['opened recipe and per-source committed material',
                                    'late resolved recipe and event-result mutation',
                                    'requested output UUID and admission',
                                    'retained player or machine inventory delta'],
        'formal_or_native_credit_added': 0,
    }


def native_merchant():
    receipt = binding(MAPPED)
    checked(receipt['sha256'] == ARCHIVE_DIGESTS[MAPPED], MAPPED)
    spans = {
        MC + 'world/inventory/MerchantContainer.java': [(69, 131)],
        MC + 'world/inventory/MerchantResultSlot.java': [(28, 58)],
        MC + 'world/inventory/MerchantMenu.java': [(101, 144), (154, 201), (206, 225)],
        MC + 'world/inventory/AbstractContainerMenu.java': [(377, 398), (599, 668)],
        MC + 'world/item/trading/MerchantOffer.java': [(74, 99), (144, 172), (175, 203)],
        MC + 'world/item/trading/MerchantOffers.java': [(28, 41)],
        MC + 'world/entity/npc/AbstractVillager.java': [(88, 119), (128, 132)],
        MC + 'world/entity/npc/Villager.java': [(330, 339), (527, 540)],
        FORGE + 'event/entity/player/TradeWithVillagerEvent.java': [(12, 51)],
    }
    with ZipFile(MAPPED) as archive:
        files = source_ranges(archive, spans)
    return {
        'stage': 'fixed_native_merchant_quote_take_and_player_destination_separately_observable',
        'source': {'mapped_forge_and_minecraft_archive': receipt, 'members': files},
        'comparison': compare(('EA-0026', 'EA-0045', 'EA-0062', 'EA-0066', 'EA-0099')),
        'legacy_readers_support_only': [legacy_receipt(key) for key in (
            'fea391d8f8b7ded073b2', '20c7aad806851755d79b')],
        'findings': [
            'The trading container reads staged payment slots and forms an offer preview. It '
            'can look up swapped slots when the first match is absent or out of stock. The '
            'preview is a copy of the configured item. Merely moving items into payment slots '
            'or notifying the user of a preview does not spend them or deliver anything.',
            'Taking output rechecks the complete payment combination in both orientations. '
            'Only a successful MerchantOffer.take shrinks the payment stacks and reaches '
            'notifyTrade. The current stack quantity and required item/tag comparison '
            'are checked for both inputs before either input is debited.',
            'On accepted payment the stock counter advances and the native statistic, criterion '
            'and Forge villager-trade event are reached. The Forge event carries the trading '
            'player, merchant and offer. It does not carry a destination slot or the quantity '
            'actually deposited after result movement.',
            'Quick-move from the result tries the player inventory first. If that move cannot '
            'change the result count, the method exits before onTake. The underlying movement '
            'helper can report a positive partial transfer. The configured offer quantity '
            'and actual moved quantity therefore need separate fields. Restock and saved '
            'offers describe stock and do not certify delivery of a particular result.',
        ],
        'why_distinct': [
            'EA-0062 is a held-item barter terminating in an unbound world throw. The merchant '
            'uses a displayed offer selected from two staged inputs and revalidates both before '
            'payment, with a separate menu cursor/inventory output path.',
            'EA-0099 tests a receiver operating against a previously loose entity. A merchant '
            'offer result has no required loose entity. The legacy offer and villager readers '
            'cover price, progression and stock persistence; their retained trade helper '
            'observations are supporting context, not recounted as a new receipt.',
        ],
        'dynasty_evidence_fields': ['actor and merchant identity', 'quote and current actual offer',
                                    'both staged payment quantities before/after',
                                    'offer uses and accepted trade event',
                                    'actual destination cursor/slot delta for result item and payload'],
        'formal_or_native_credit_added': 0,
    }


def goety_absorber():
    prefix = 'src/main/java/com/Polarice3/Goety/'
    paths = {
        'common/blocks/entities/SoulAbsorberBlockEntity.java': [(38, 116), (193, 230), (239, 257)],
        'common/blocks/entities/ArcaBlockEntity.java': [(10, 27)],
        'common/blocks/entities/OwnedBlockEntity.java': [(42, 54), (79, 113)],
        'common/blocks/SoulAbsorberBlock.java': [(58, 105)],
        'common/crafting/SoulAbsorberRecipes.java': [(20, 34), (46, 57)],
        'common/events/spell/GoetyEventFactory.java': [(71, 78)],
        'common/capabilities/soulenergy/SEImp.java': [(96, 108)],
        'api/items/magic/ISoulContainer.java': [(42, 52), (103, 115)],
        'api/items/magic/ITotem.java': [(60, 66)],
        'utils/EntityFinder.java': [(85, 99)],
        'utils/SEHelper.java': [(157, 163), (282, 296)],
    }
    return {
        'stage': 'fixed_goety_material_conversion_to_dynamic_block_owner_and_bounded_store',
        'source': fixed_source('Polarice3/Goety-2', '02adbe7491767210f63857fa763a6f1de1262cbd',
                               {prefix + p: s for p, s in paths.items()}),
        'comparison': compare(('EA-0026', 'EA-0050', 'EA-0060', 'EA-0069', 'EA-0077', 'EA-0099')),
        'findings': [
            'The manual item route moves one valid recipe input or a charged totem into a single '
            'slot, without checking that the worker has a live recipient at placement. The '
            'server processing tick resolves the current owner of the immediately lower Arca. '
            'It is not the person who placed the item. The server resolves the owner UUID across '
            'its current levels. With no resolvable owner, ordinary working progress decays.',
            'An ordinary recipe recomputes the gain from the current one-slot input and consumes '
            'one item at completion. A charged totem transfers one requested soul each worker tick '
            'and decrements its own charge, then destroys the empty token on the empty branch. '
            'Returning a still-installed token through block interaction emits a fresh loose item, '
            'not the original incoming item entity.',
            'GoetyEventFactory can turn the requested gain into zero or another amount. The server '
            'then selects a personal energy store or a totem, whose rules can clamp or reject the '
            'credit. The absorber calls a void gain helper and does not condition its debit on a '
            'positive balance change. A processing block being lit only indicates that an owner '
            'was resolved, not acceptance or an item pickup.',
            'The sided placement callback reaches placeItem, which splits the supplied stack. '
            'The verified fact is a side effect in this callback. No automated caller or second '
            'mutation is assumed from the name of the method.',
        ],
        'why_distinct': [
            'EA-0077 concerns held materials processed in a physical fixture, where the result '
            'is a world item. Here the fixture resolves the current owner of the lower block and '
            'routes a changing numerical balance into a selected personal store.',
            'EA-0026 assigns the original feeder. Goety resolves a different entitlement basis '
            'at work time and may expend input with no recipient gain. This is one shared '
            'mode-dependent mechanism, not separate credits for its ordinary and totem modes.',
        ],
        'dynasty_evidence_fields': ['item lender', 'current recipient UUID at completion',
                                    'credit event amount', 'store acceptance and identifier',
                                    'separate source count and destination delta'],
        'formal_or_native_credit_added': 0,
    }


def bloodmagic_area_resource():
    prefix = 'src/main/java/wayoftime/bloodmagic/'
    paths = {
        'ritual/types/RitualWellOfSuffering.java': [(26, 43), (47, 139)],
        'common/tile/TileMasterRitualStone.java': [(62, 91), (233, 254)],
        'common/tile/TileAltar.java': [(88, 92)],
        'altar/BloodAltar.java': [(492, 502), (507, 529)],
        'core/data/SoulNetwork.java': [(85, 108)],
    }
    return {
        'stage': 'fixed_bloodmagic_accepted_actor_action_separate_fixed_reservoir_and_network_charge',
        'source': fixed_source('WayofTime/BloodMagic', '35f0188665e648d981095b6933cc75b0ca96eca5',
                               {prefix + p: s for p, s in paths.items()}),
        'comparison': compare(('EA-0047', 'EA-0050', 'EA-0051', 'EA-0057', 'EA-0069', 'EA-0100')),
        'prior_migration_only': legacy_receipt('06144eed9b51b3370e94'),
        'findings': [
            'On its 25-tick server cadence an active validated ritual can be vetoed before work. '
            'The ritual uses a current altar or bounded search for a replacement and checks the '
            'owner network for a two-unit minimum. The initial balance sets a limit of '
            'floor(balance / 2) accepted entity actions in this invocation.',
            'Each non-player living entity is filtered by entity-type configured eligibility and '
            'rate. Only a true result from the live in-game damage call reaches the altar write. '
            'Young actors have a reduced truncated contribution. Livelihood and lethal reward '
            'are separate, as the method does not require death.',
            'Main tank headroom clamps the credit. Lockdown routes the amount to a separate '
            'bounded input buffer. The altar call has no return amount and a full destination '
            'can accept zero. The caller increments the effect count after the call regardless '
            'of how much the altar accepted.',
            'After all entity actions the network is asked to debit twice the counted effects. '
            'That transaction can be canceled, can use an adjusted amount, or return zero for '
            'lack of balance. Its actual return is unused. Do not infer actual damage, accepted '
            'tank quantity or paid network amount from either of the other two.',
        ],
        'why_distinct': [
            'EA-0050 exchanges a held container at an adult living source. This uses a bounded '
            'batch of accepted live source actions, then independently settles reservoir '
            'quantity and an owner network charge.',
            'EA-0100 evaluates a live entity loot table without requiring the native death. '
            'This ritual counts an actual accepted in-world source call and captures a typed '
            'reservoir increase instead of generated loot. Existing altar migration covers '
            'the internal fluid/recipe checkpoint and adds no shared credit here.',
        ],
        'dynasty_evidence_fields': ['living source UUID and causal action outcome',
                                    'requested and accepted tank quantities and separate tank identity',
                                    'network debit requested and accepted',
                                    'middle-stage amount before any later material conversion'],
        'formal_or_native_credit_added': 0,
    }


def reliquary_loot():
    prefix = 'src/main/java/reliquary/'
    paths = {
        'data/EntityLootInjectSubProvider.java': [(34, 60), (68, 86), (92, 112), (115, 145)],
        'data/ReliquaryLootModifierProvider.java': [(30, 75)],
        'data/EntityLootEnabledCondition.java': [(10, 35)],
        'data/LootItemRandomChanceWithSeveringBonusCondition.java': [(9, 14)],
        'data/ReliquaryEnchantmentProvider.java': [(13, 20)],
        'data/ReliquaryLootTableProvider.java': [(15, 29)],
        'init/ModItems.java': [(232, 235)],
    }
    return {
        'stage': 'fixed_reliquary_table_matched_additive_dual_conditioned_material_pool',
        'source': fixed_source('P3pp3rF1y/Reliquary', '20de88066c41dcb19e50d1744d3edd3627064629',
                               {prefix + p: s for p, s in paths.items()}, separate_tree=True),
        'comparison': compare(('EA-0048', 'EA-0057', 'EA-0065', 'EA-0068', 'EA-0100')),
        'findings': [
            'The datagen provider maps each configured vanilla entity default table key to a '
            'separate supplemental table. The global modifier is gated by the mob-drop config '
            'and exact original loot-table identity. It resolves the extra table and appends '
            'items using the existing loot context and raw generation, bypassing recursive '
            'global modifier evaluation inside its own supplement.',
            'Each material entry is installed into separate looting and severing pools. Both '
            'have their own killed-by-player test and enchant-specific chance condition. The '
            'Severing condition explicitly has its own base chance. The source does not '
            'make the two pools mutually exclusive. A powered-creeper bonus adds its '
            'own paired pools under a victim-state NBT predicate.',
            'For example the generator installs a bat-wing material entry in both pools '
            'using configured base 0.02, Looting increment 0.03 and Severing increment 0.10. '
            'Treat these as authored per-pool values. Do not infer a single combined percentage, '
            'actual loaded table configuration or a natural origin from those values alone.',
            'The result is an appended ItemStack in evaluation. Later drop admission, player '
            'contact and accepted units are independent. This source does not grant directly '
            'to a player and does not document a Dynasty/Forge 1.20.1 deployment.',
        ],
        'why_distinct': [
            'EA-0048 records an eligible killer with a shared quota; EA-0065 selects material by '
            'predator phenotype and cause. Reliquary composes independent conditional pools '
            'as an exact-table shared-context supplement to already generated loot.',
            'EA-0100 supplies a simulated quarry context and obtains living-entity loot. This '
            'whole policy is also a negative provenance control: table-generated material has '
            'the same typed payload only when the relevant context passes, regardless of how '
            'a later consumer observes the material. Do not count loot entries or pools separately.',
        ],
        'dynasty_evidence_fields': ['actual table ID and live config', 'per-pool matched actor and victim',
                                    'distinct emitted ground UUID(s)', 'later exact player and accepted count'],
        'formal_or_native_credit_added': 0,
    }


def create_shop():
    prefix = 'src/main/java/com/simibubi/create/content/logistics/'
    paths = {
        'tableCloth/ShoppingListItem.java': [(39, 82), (116, 128)],
        'tableCloth/TableClothBlockEntity.java': [(219, 259), (261, 294), (356, 363)],
        'stockTicker/StockTickerInteractionHandler.java': [(60, 77), (97, 196)],
        'stockTicker/StockTickerBlockEntity.java': [(133, 150)],
        'stockTicker/StockCheckingBlockEntity.java': [(33, 47)],
        'packagerLink/LogisticsManager.java': [(41, 70), (80, 96), (108, 181), (184, 218)],
        'box/PackageItem.java': [(217, 222), (289, 316)],
    }
    return {
        'stage': 'fixed_create_cart_repriced_before_paid_addressed_dispatch',
        'source': fixed_source('Creators-of-Create/Create', '7ff2760e4924d35d4bc2e22c4b19923f0178cd16',
                               {prefix + p: s for p, s in paths.items()}, separate_tree=True),
        'comparison': compare(('EA-0045', 'EA-0062', 'EA-0066', 'EA-0099', 'EA-0101')),
        'existing_shop_persistence_support_only': legacy_receipt('a1ca3bc55a5365ea898e'),
        'findings': [
            'A shopping list retains table coordinates, quantities and a seller network identity. '
            'At checkout the server verifies the ticker network and rebuilds prices and goods '
            'from currently accessible table entries. The inventory summary is therefore a '
            'current quote, and a missing table is skipped by the baking helper.',
            'The ticker runs a stock summary check, estimates free payment slots and tallies '
            'payment from the player inventory. The simulated pass rejects shortfall before the '
            'mutating pass. The mutating pass updates the player slots and submits the payment '
            'stacks to the received-payments inventory. It does not inspect its returned rest.',
            'After payment, the ticker requests addressed packages, consumes the shopping list '
            'and plays a trade sound for a nonempty order. The caller ignores the dispatch '
            'result. The manager can refuse packages when the associated packager is busy. '
            'An aggregate stock snapshot, payment accepted and nonempty request are not proof '
            'that packages were made or delivered. The manager identifies its order '
            'and fragments and limits attempts per packager, not successful delivery.',
            'Package opening has another server path that reads contents from the actual box '
            'and hands ordinary stacks back into player inventory. Evidence can bind '
            'checkout to dispatched package and receiver, while making the final accepted '
            'contents an explicit separate measurement.',
        ],
        'why_distinct': [
            'EA-0062 discards held currency and throws unbound barter goods. Here one order can '
            'aggregate multiple sellers on the same configured network into an addressed '
            'multi-package dispatch after a separately committed payment.',
            'Within this batch the native merchant result flows through a local result slot; '
            'the Occultism worker uses one immediate destination handler or ground drop. '
            'Neither brokers paid goods from independent remote inventory groups into package '
            'fragments. The prior library item/block owner reader is only supporting context.',
        ],
        'dynasty_evidence_fields': ['quoted and actual price payloads', 'debit and seller registered balance',
                                    'order ID with accepted package fragments and delivery address',
                                    'actual open event and accepted player stack counts'],
        'formal_or_native_credit_added': 0,
    }


CANDIDATES = {
    'occultism-spirit-trade': (occultism_trade, 'occultism-spirit-trade-post-debit-destination'),
    'botania-flower-pouch': (flower_pouch, 'botania-first-pouch-pre-pickup-remainder'),
    'embers-tablet': (embers_alchemy, 'embers-live-ash-debit-and-graded-failure'),
    'native-merchant': (native_merchant, 'native-merchant-paid-quote-and-delivery'),
    'goety-absorber': (goety_absorber, 'goety-absorber-resolved-owner-and-credit'),
    'bloodmagic-area-resource': (bloodmagic_area_resource, 'bloodmagic-area-accepted-action-to-altar'),
    'reliquary-loot': (reliquary_loot, 'reliquary-dual-pool-global-loot-origin'),
    'create-shop': (create_shop, 'create-live-cart-to-addressed-package'),
}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('candidate', choices=tuple(CANDIDATES))
    parser.add_argument('--verify', action='store_true')
    args = parser.parse_args()
    make, suffix = CANDIDATES[args.candidate]
    dest = AUDIT / f'general-ecology-{suffix}-candidate-20261204.json'
    content = json.dumps(make(), indent=2, ensure_ascii=False) + '\n'
    if args.verify:
        checked(dest.read_text() == content, dest)
    else:
        with dest.open('x', encoding='utf-8') as stream:
            stream.write(content)
    print(dest.relative_to(ROOT))


if __name__ == '__main__':
    main()
