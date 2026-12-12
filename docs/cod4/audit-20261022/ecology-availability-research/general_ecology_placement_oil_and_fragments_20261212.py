"""Read fixed Reliquary source and the named Dynasty placement and oil witnesses."""

import argparse
import importlib.util
import json
from zipfile import ZipFile
from hashlib import sha256

from general_ecology_candidate_closure_20261211 import raw_at
from general_ecology_fixed_material_acquisition_20261204 import EMBER, OCC, compare, fixed_source
from general_ecology_gap_audit_20261129 import AUDIT, ROOT, binding, checked
from general_ecology_runtime04_six_candidate_trace_20261202 import OLD, raw_rows
from general_ecology_saved_origin_join_20261202 import NBT_READER, actual_spawner_stack
from general_fixed_ecology_references_20261129 import LEDGER
from general_oil_destination_fields_20261202 import read_chunk
from general_oil_player_stat_continuity_20261203 import load


def fragments():
    prefix = 'src/main/java/reliquary/'
    spans = {
        'Reliquary.java': [(60, 76)],
        'item/MobCharmRegistry.java': [(73, 109)],
        'item/MobCharmFragmentItem.java': [(26, 45)],
        'init/ModDataComponents.java': [(26, 30)],
        'item/MobCharmDefinition.java': [(37, 47), (57, 65)],
        'crafting/FragmentRecipeHelper.java': [(21, 49)],
        'crafting/MobCharmRecipe.java': [(30, 40)],
        'crafting/MobCharmRepairRecipe.java': [(25, 67), (69, 94)],
    }
    ledger = load(LEDGER)['accepted'][:102]
    checked(len(ledger) == 102 and [r['id'] for r in ledger[-2:]] == ['EA-0102', 'EA-0103'], LEDGER)
    semantics = [(r['id'], r['semantic_key']) for r in ledger]
    return {
        'stage': 'fixed_reliquary_dynamic_type_kill_fragment_and_component_matching',
        'source': fixed_source('P3pp3rF1y/Reliquary', '20de88066c41dcb19e50d1744d3edd3627064629',
                               {prefix + name: lines for name, lines in spans.items()}, separate_tree=True),
        'reviewed_ledger_scope': {'count': len(semantics), 'id_and_semantics_sha256': sha256(
            json.dumps(semantics).encode()).hexdigest(), 'latest_two': semantics[-2:]},
        'closest': compare(('EA-0048', 'EA-0057', 'EA-0065', 'EA-0100')),
        'related_additive_pool_candidate': binding(AUDIT / 'general-ecology-reliquary-dual-pool-global-loot-origin-candidate-20261204.json'),
        'findings': [
            'At load complete, unmatched registry monster types get dynamic charm definitions unless blocked. '
            'The event listener uses that dynamic allow-set and a direct player damage entity. Indirect player '
            'ownership alone does not meet its literal player check. It computes one combined roll and appends '
            'a new, delayed loose fragment entity to the captured drops. This is before world admission.',
            'The dropped stack records the registry name component, not the victim UUID. The shaped charm '
            'requires all fragment components present to agree, then takes the first fragment identity for '
            'its output. The repair recipe uses item type to compare later ingredients and checks the first '
            'ingredient against the charm definition. Do not extend the shaped recipe identity guarantee '
            'to repair. Repair matching also uses a dynamic multiplier that assembly omits.',
            'The earlier Reliquary candidate appends generated stacks from exact-table keyed preset pools. '
            'This read follows dynamically registered victims through a direct death event and typed output. '
            'Treat it as a related branch for review, with at most one additional candidate if the full '
            'registry-to-fragment mechanism is accepted as distinct. EA-0103 starts from a future type in '
            'a spawner block and ends in paid artificial admission. EA-0102 begins with a live loose item.',
        ],
        'native_or_formal_credit_added': 0,
    }


def spirit_routing():
    paths = {
        'registry/OccultismBlocks.java': [(778, 780)],
        'common/entity/job/TraderJob.java': [(181, 217), (267, 272)],
        'common/entity/job/SmelterJob.java': [(221, 250), (288, 293)],
        'common/blockentity/DimensionalMineshaftBlockEntity.java': [(393, 412)],
        'util/ItemTransferUtil.java': [(36, 53)],
    }
    return {
        'stage': 'fixed_occultism_shared_extractor_branch_exclusion_and_trader_specific_debit',
        'source': fixed_source('klikli-dev/occultism', '2373141325d6bcfabf1a03b28eb647e19ab745ee',
                               {OCC + name: ranges for name, ranges in paths.items()}, separate_tree=True),
        'prior_trader_candidate': binding(AUDIT / 'general-ecology-occultism-spirit-trade-post-debit-destination-candidate-20261204.json'),
        'accepted_overlaps': compare(('EA-0062', 'EA-0077', 'EA-0099')),
        'findings': [
            'The extractor is registered as a plain non-pathfindable block. The two spirit jobs each '
            'perform the actual capability read at entity position minus two, facing UP, and refresh '
            'from the observed lower block state before insertion. Movement to a different position '
            'with the same block state is not itself a refresh condition in that branch.',
            'Trader and smelter both call the same committing insertion with the result chosen by their '
            'event, discard the returned remainder and suppress loose fallback solely because a handler '
            'exists. The mineshaft instead chooses one current handler with an internal-output fallback '
            'when a lower handler is absent. Extractor presence alone does not describe a transfer.',
            'Shared routing contributes no extra credit. The trader-specific subject is repeated weighted '
            'selection, one-unit debit only on a result, and mutable per-draw output. The smelter instead '
            'debits the bounded count as one deterministic batch. EA-0102 starts with a single live loose '
            'entity and forwards its remainder across adjacent destinations. Neither spirit branch does that.',
        ],
        'native_or_formal_credit_added': 0,
    }


def alchemy_persistence():
    spans = {
        'tileentity/TileEntityAlchemyTablet.java': [(109, 148), (210, 240), (323, 375)],
        'tileentity/TileEntityAlchemyPedestal.java': [(94, 108)],
        'api/alchemy/AspectList.java': [(64, 85)],
    }
    return {
        'stage': 'fixed_embers_progress_and_consumed_aspects_persistence_boundary',
        'source': fixed_source('DaedalusGame/EmbersRekindled', 'a2437713ea29ee9ca76b3e14f6e67f8e8862ccaa',
                               {EMBER + name: ranges for name, ranges in spans.items()}),
        'prior': binding(AUDIT / 'general-ecology-embers-live-ash-debit-and-graded-failure-candidate-20261204.json'),
        'closest': compare(('EA-0023', 'EA-0074', 'EA-0077')),
        'findings': [
            'Starting a new tablet operation clears the aspect tally after minimum presence passes. '
            'Persistence stores progress, the accumulated aspect totals and five ingredient slots. '
            'The tablet updates through the same NBT read method. The aspect reader overlays numeric '
            'keys without clearing absent keys. A later read into an existing object and a fresh load '
            'therefore have different potential state when a key is missing.',
            'Pedestal input inventory is persisted by the separate pedestal tile. At each debit, the '
            'tablet and the selected pedestal are both marked dirty. The tally keys record aspects and '
            'amounts, with no individual source positions or transfer IDs. This cannot show which '
            'pedestal supplied each unit, or atomic durability across both tiles.',
            'The recipe is recomputed from the five current slots and can be changed in the lookup '
            'event. The code reaches the single fresh-output request before setting progress to zero '
            'and conditionally consuming those slots. Persisted tally and outward item admission are '
            'independent evidence. This is supporting closure for the existing candidate, not a '
            'separate reference credit for serialization, each pedestal or graded failures.',
        ],
        'native_or_formal_credit_added': 0,
    }


def placement():
    path = AUDIT / 'general-ecology-runtime04-six-birth-candidate-trace-20261202.json'
    prior = load(path)
    spec = importlib.util.spec_from_file_location('ecology_frozen_terrain_nbt', NBT_READER)
    nbt = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(nbt)
    footprint = {key for species in prior['per_species'].values()
                 for site in species['three_distinct_old_direct_candidate_positions']
                 for key in site['body_and_margin_saved_chunk_keys']}
    checked(footprint == set(prior['terrain_chunks']) and len(footprint) == 6, footprint)
    results = {}
    for key in sorted(footprint):
        entry = prior['terrain_chunks'][key]
        parsed = []
        for name in ('before_packet', 'after_packet'):
            pin = entry[name]
            region = ROOT / pin['region']
            expected_root = ('/.work/static-handoff-20261024/world/region/' if name == 'before_packet'
                             else '/inputs-01/host/saves/ecology-checkpoint/region/')
            checked(expected_root in str(region), region)
            chunk, loc = read_chunk(region.parent.parent, f'region/{region.name}',
                                   tuple(pin['chunk']), nbt.Nbt)
            checked(json.loads(json.dumps(loc)) == pin, pin)
            parsed.append(chunk)
        left, right = parsed
        same = ['sections', 'structures', 'Heightmaps', 'Status']
        changed = sorted(k for k in left.keys() | right.keys() if left.get(k) != right.get(k))
        checked(all(left[k] == right[k] for k in same)
                and changed == sorted(entry['changed_chunk_nbt_fields'])
                and left['Status'] == 'minecraft:full', (key, changed))
        results[key] = {'before_packet': entry['before_packet'], 'after_packet': entry['after_packet'],
                        'equal_fields': same, 'changed_fields': changed}
    sites = {name: [{'position': site['position'], 'footprint_chunks': site['body_and_margin_saved_chunk_keys']}
                    for site in species['three_distinct_old_direct_candidate_positions']]
             for name, species in prior['per_species'].items()}
    return {'stage': 'six_species_complete_frozen_placement_footprint_packet_readback',
            'prior_receipt': binding(path), 'reader': binding(NBT_READER), 'sites': sites, 'chunks': results,
            'boundary': 'Only the exact six previously named footprint chunks were read from each archived snapshot. '
                        'Matching full-status terrain fields support later offline placement comparison. They cannot '
                        'recover the live loaded-chunk or entity-ticking state, select a species or time a rejection.',
            'new_native_births': 0}


def oil_sources():
    stats = AUDIT / 'general-lantern-oil-player-stat-continuity-20261203.json'
    custody = AUDIT / 'general-lantern-oil-live-lookups-and-chunk-save-clocks-20261203.json'
    table = AUDIT / 'general-lantern-oil-two-sources-effective-loot-20261123.json'
    drop_data, lookup_data, table_data = (load(p) for p in (stats, custody, table))
    old = binding(OLD)
    checked(old == drop_data['historical_event_archive'] == lookup_data['sources']['original_observation_log'], OLD)
    jar = ROOT / table_data['historic_private_jar']['path']
    checked(binding(jar) == table_data['historic_private_jar'], jar)
    source_tables = {}
    with ZipFile(jar) as archive:
        for name, entry in table_data['two_source_verification'].items():
            member = entry['source_jar_member']
            blob = archive.read(member)
            pool = json.loads(blob)['pools'][0]
            fingerprint = sha256(blob).hexdigest()
            checked(pool == entry['first_oil_pool'] and fingerprint ==
                    entry['worktree_and_historic_jar_bytes_equal']['sha256']
                    and pool['conditions'] == [{'condition': 'minecraft:killed_by_player'},
                                               {'condition': 'minecraft:random_chance', 'chance': 0.55}], member)
            source_tables[name] = {'member': member, 'sha256': fingerprint, 'oil_pool': pool}
    drops = {d['source_mob_uuid']: d for d in drop_data['real_original_unit_drops']}
    lookup = {row['original_item_uuid']: row for row in lookup_data['lookups']}
    checked(len(drops) == len(lookup) == 9 and set(source_tables) == {'night_watchman', 'lantern_ghost'}, drops)
    born = {}
    for row, anchor in raw_rows(OLD, {'confirmed_natural_spawn'}):
        if row['uuid'] in drops:
            checked(row['uuid'] not in born, anchor)
            born[row['uuid']] = (row, anchor)
    checked(set(born) == set(drops), OLD)
    joined = []
    with OLD.open('rb') as stream:
        for source, drop in drops.items():
            entity = drop['entity_uuid']
            death = raw_at(stream, drop['raw'])
            first = lookup[entity]['first']
            request = raw_at(stream, first['raw'])
            spawn, spawn_anchor = born[source]
            material, = (d for d in death['drops'] if d['entity_uuid'] == entity)
            checked(death['actual_player_damage'] is True and death['owner'] == drop['damage_player_uuid']
                    and death['uuid'] == spawn['uuid'] == source
                    and death['species'] == spawn['species'] == 'dynasty:lantern_ghost'
                    and spawn['loaded_from_disk'] is False and actual_spawner_stack(spawn['native_spawn_stack'])
                    and spawn['game_tick'] < death['game_tick'] < request['game_tick']
                    and material['item'] == 'dynasty:lantern_oil' and material['count'] == 1
                    and request['reason'] == f'recover_existing_unpicked_natural_ItemEntity_{entity}', drop)
            joined.append({'mob_uuid': source, 'birth_tick': spawn['game_tick'], 'birth': spawn_anchor,
                           'death_tick': death['game_tick'], 'death': drop['raw'],
                           'damage_player_uuid': death['owner'], 'original_item_uuid': entity,
                           'first_named_live_lookup_tick': request['game_tick'], 'first_lookup': first['raw']})
    return {'stage': 'existing_oil_natural_mob_death_and_first_loose_item_lookup_exact_uuid_join',
            'known_native_pickups': '9/10', 'original_stream': old,
            'previous_receipts': [binding(path) for path in (stats, custody, table)],
            'later_fixed_private_jar': table_data['historic_private_jar'], 'configured_sources': source_tables,
            'observed_source': 'lantern_ghost', 'nine_original_drop_chains': joined,
            'boundary': 'Both fixed later tables declare the player-kill and 55 percent conditions. All nine '
                        'retained chains come from actual lantern ghosts. The source damage actor and the '
                        'first observed loose identity do not resolve a later recipient, slot or stack debit.',
            'new_same_uuid_pickups': 0}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--verify', action='store_true')
    args = parser.parse_args()
    for name, build in (('reliquary-dynamic-fragment-source', fragments),
                        ('occultism-shared-extractor-dedup', spirit_routing),
                        ('embers-ash-tally-persistence-boundary', alchemy_persistence),
                        ('frozen-placement-footprint', placement), ('lantern-oil-original-source-chain', oil_sources)):
        path = AUDIT / f'general-ecology-{name}-20261212.json'
        text = json.dumps(build(), ensure_ascii=False, indent=2) + '\n'
        if args.verify:
            checked(path.read_text() == text, path)
        else:
            with path.open('x', encoding='utf-8') as stream:
                stream.write(text)
        print(path.relative_to(ROOT))


if __name__ == '__main__':
    main()
