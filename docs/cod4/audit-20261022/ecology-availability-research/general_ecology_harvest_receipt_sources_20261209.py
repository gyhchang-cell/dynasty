"""Trace machine harvest material before it can become a native player pickup."""

import argparse
import json

from general_ecology_fixed_material_acquisition_20261204 import compare, fixed_source, legacy_receipt
from general_ecology_gap_audit_20261129 import AUDIT, ROOT, binding, checked


def create_harvester():
    prefix = 'src/main/java/com/simibubi/create/'
    spans = {
        'AllBlocks.java': [(1426, 1435)],
        'infrastructure/config/CKinetics.java': [(48, 50)],
        'content/contraptions/AbstractContraptionEntity.java': [(438, 469), (526, 535)],
        'content/contraptions/actors/harvester/HarvesterMovementBehaviour.java': [(50, 104), (106, 173), (176, 220)],
        'api/behaviour/movement/MovementBehaviour.java': [(81, 99)],
        'foundation/utility/BlockHelper.java': [(213, 246), (248, 264)],
        'foundation/item/ItemHelper.java': [(36, 38)],
    }
    return {
        'stage': 'fixed_create_moving_harvester_replant_and_mounted_material_route_candidate',
        'source': fixed_source('Creators-of-Create/Create', '7ff2760e4924d35d4bc2e22c4b19923f0178cd16',
                               {prefix + name: lines for name, lines in spans.items()}, separate_tree=True),
        'comparison': compare(('EA-0042', 'EA-0063', 'EA-0070', 'EA-0078', 'EA-0082', 'EA-0099')),
        'different_legacy_create_actor': legacy_receipt('008751c62ccff8a41080'),
        'comparison_candidate': binding(AUDIT / 'general-ecology-create-live-cart-to-addressed-package-candidate-20261204.json'),
        'findings': [
            'The registered actor uses a rotated active-area position and triggers on a new grid position '
            'through the contraption tick, subject to stall and active checks. The server evaluates exact '
            'visited plant state using maturity, partial-growth settings and a separate cuttable path. '
            'Leaves choose shears for the loot calculation.',
            'The harvest invokes the block helper with a null player. The helper posts the player-specific '
            'BreakEvent only for a provided player. It calculates ItemStack loot for its callback and posts '
            'a distinct BlockDropsEvent with an initially empty entity list. Event cancellation here skips '
            'that event XP path, but does not gate the subsequent original stack loop.',
            'During the callback, replant configuration can subtract one matching block item once, before '
            'storage. The matching compares item type against the visited block item and does not verify '
            'actual replant success. After the helper, the actor computes the replacement state and tests '
            'its support. Berry-bush age one, crop reset, and fluid or empty fallback are different branches.',
            'Collection tries the combined mounted item handler by default. Any remainder can become a new '
            'loose item entity with contraption motion, if the route has an actor position. World add is '
            'called without checking its result. The normal actor tick supplies the position before callback. '
            'Neither the stack loot calculation nor the mounted inventory commit is a player slot receipt.',
            'The distinct mechanism is motion-selected plant renewal with pre-destination seed subtraction '
            'and mounted storage before world fallback. It differs from held-food foraging, planting '
            'growth, fixed worksite service, and source-side shipping after checkout.',
        ],
        'new_formal_credit': 0, 'new_native_credit': 0, 'game_or_java_started': False,
    }


def digital_miner():
    prefix = 'src/main/java/mekanism/'
    spans = {
        'common/CommonWorldTickHandler.java': [(27, 53)],
        'common/tile/machine/TileEntityDigitalMiner.java': [(255, 287), (477, 547), (578, 665),
                                                         (675, 731), (850, 859), (987, 1004), (1228, 1245)],
    }
    return {
        'stage': 'fixed_mekanism_world_candidate_revalidate_transaction_and_join_diversion_candidate',
        'source': fixed_source('mekanism/Mekanism', 'd4df9b354c209c85713bdc8a017bfe54aa044e40',
                               {prefix + name: lines for name, lines in spans.items()}, separate_tree=True),
        'comparison': compare(('EA-0036', 'EA-0067', 'EA-0070', 'EA-0074', 'EA-0098', 'EA-0099', 'EA-0100')),
        'prior_overflow_serialization_credit': legacy_receipt('fb17d9eda4eccfde49f1'),
        'comparison_candidate': binding(AUDIT / 'general-ecology-create-moving-harvester-replant-and-storage-candidate-20261209.json'),
        'findings': [
            'An earlier search supplies indexed world coordinates. The live stage revisits the block if loaded, '
            'rejects air or blacklisted state, and checks the current first enabled filter or inversion. It '
            'posts a server break permission event under a fake player set to emulate machine-owner data. '
            'That identity and tool influence loot evaluation but do not identify a receiving player.',
            'It stages all ordinary drops in a child transaction, requiring full item acceptance for each. '
            'The replacement source can be own slots, a material-generating upgrade, or a capable inventory '
            'above. Missing required material or invalid support returns without a child commit. When no '
            'replacement is mandatory it requests block removal. When replacement is valid it invokes the '
            'world update before committing inventory resources. The world-mutator booleans are not checked.',
            'During replacement the caller installs a temporary fallback collector. The event listener at '
            'highest priority checks for a server ItemEntity and the active predicate. On acceptance it '
            'discards the incoming item and cancels its join. The fallback receives the stack only and '
            'aggregates by resource identity, not by world UUID or source coordinate. Extra replacement '
            'drops can enter separately from the precomputed loot.',
            'Extra drops go to a persisted overflow map when not inserted. A later tick attempts pending '
            'overflow before new mining. Energy is withdrawn at the outer tick before a block result, and '
            'the outer transaction can still commit when the child failed. The provenance case concerns live '
            'coordinate revalidation, destination admission and side-effect join diversion. The prior '
            'credit for overflow disk and configuration-copy behavior stays with that earlier receipt.',
        ],
        'application_limit': 'Static code shows separate transaction and world calls. It does not establish '
                             'cross-world event ownership, atomic world rollback, disk settlement or a player '
                             'slot transfer. The fixed source runs on a different mod API version.',
        'new_formal_credit': 0, 'new_native_credit': 0, 'game_or_java_started': False,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--verify', action='store_true')
    args = parser.parse_args()
    for slug, builder in (('create-moving-harvester-replant-and-storage', create_harvester),
                          ('mekanism-miner-transaction-and-join-diversion', digital_miner)):
        file = AUDIT / f'general-ecology-{slug}-candidate-20261209.json'
        result = json.dumps(builder(), ensure_ascii=False, indent=2) + '\n'
        if args.verify:
            checked(file.read_text() == result, file)
        else:
            with file.open('x', encoding='utf-8') as stream:
                stream.write(result)
        print(file.relative_to(ROOT))


if __name__ == '__main__':
    main()
