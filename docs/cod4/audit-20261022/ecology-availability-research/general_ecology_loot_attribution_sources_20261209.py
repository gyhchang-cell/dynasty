"""Record fixed tools and collectors that can change material attribution."""

import argparse
from hashlib import sha1
import json

from general_ecology_fixed_material_acquisition_20261204 import SOURCE_ROOT, compare, fixed_source, legacy_receipt
from general_ecology_gap_audit_20261129 import AUDIT, ROOT, binding, checked, ranges
from general_oil_player_stat_continuity_20261203 import load


TINKERS = 'src/main/java/slimeknights/tconstruct/'
PROJECTE = 'src/main/java/moze_intel/projecte/'


def tinkers():
    members = {
        'tools/TinkerModifiers.java': [(780, 785), (945, 949)],
        'common/data/loot/GlobalLootModifiersProvider.java': [(60, 62)],
        'common/json/BlockOrEntityCondition.java': [(18, 26)],
        'tools/modifiers/ModifierLootModifier.java': [(44, 86)],
        'library/tools/helper/ModifierLootingHandler.java': [(53, 69)],
        'library/tools/item/ranged/ModifiableBowItem.java': [(263, 283)],
        'library/tools/capability/EntityModifierCapability.java': [(56, 64), (118, 127), (130, 146)],
        'tools/data/ModifierProvider.java': [(414, 420)],
        'tools/modules/AutosmeltModule.java': [(33, 52), (69, 117), (124, 176)],
    }
    return {
        'stage': 'fixed_tinkers_projectile_bound_loot_source_to_recipe_list_replacement_candidate',
        'source': fixed_source('SlimeKnights/TinkersConstruct', 'f4e77d43f39ba1047bf93ae816b7e1beaab514c2',
                               {TINKERS + path: spans for path, spans in members.items()}, separate_tree=True),
        'comparison': compare(('EA-0048', 'EA-0065', 'EA-0070', 'EA-0074', 'EA-0100')),
        'comparison_candidate': binding(AUDIT / 'general-ecology-reliquary-dual-pool-global-loot-origin-candidate-20261204.json'),
        'findings': [
            'The registered global loot modifier requires a block or entity in the context and first looks '
            'for a supplied TOOL stack. Without one, a direct projectile is a distinct source. The bow '
            'writes modifiers to its projectile before spawn and the entity capability has an NBT round '
            'trip. Loot processing consumes that stored modifier set. An empty projectile set returns '
            'without borrowing the current melee weapon.',
            'The no-projectile branch only uses the selected killer equipment slot for a tagged damage source. '
            'The explicit tool or selected held stack needs the loot-capable tag and an unbroken tool. '
            'The projectile uses a dummy view made from stored modifier and persistent data, with no '
            'late query of the shooter\'s held durability.',
            'Autosmelt processes a generated list entry only when it has a matching recipe and passes '
            'the exclusion tag. Tagged stacks bypass the by-item recipe cache. Recipe output can depend '
            'on input, scales with the input count, and can receive bounded additional units according '
            'to modifier level, output exclusion tag and per-unit chance. Then the list entry changes '
            'in place. This occurs before any loose replacement entity or actual receiving slot is witnessed.',
            'This differs from victim/attacker-selected extra loot, consume-before-add trophy attempts, '
            'fixed-habitat drops and synthetic-player loot evaluation. Reliquary appends independent loot '
            'pool outputs, whereas this hook processes an existing entry and binds eligibility to the '
            'direct tool/projectile route. Review as one mechanism with its source-selection prerequisites.',
        ],
        'output_scope': 'Pre-world material rewriting. The fixed upstream does not demonstrate any rewrite '
                        'of the old Dynasty lantern-oil drops, or establish inventory receipt or disk durability.',
        'new_formal_credit': 0, 'new_native_credit': 0, 'game_or_java_started': False,
    }


def project_e_source(members):
    directory = SOURCE_ROOT / 'sinkillerj__ProjectE'
    meta, commit, tree = (directory / name for name in
                          ('additional-source.json', 'official-commit.json', 'official-tree.json'))
    pin = load(meta)
    commit_data, tree_data = load(commit), load(tree)
    commit_file, tree_file = binding(commit), binding(tree)
    checked(pin['repo'] == 'sinkillerj/ProjectE'
            and pin['sha'] == commit_data['sha'] == 'f432b0c66837759fb0731c9144dc53176b949c5d'
            and pin['git_tree'] == commit_data['commit']['tree']['sha'] == tree_data['sha']
            and pin['commit_metadata_sha256'] == commit_file['sha256']
            and pin['tree_metadata_sha256'] == tree_file['sha256']
            and tree_data['truncated'] is False, directory)
    index = {row['path']: row for row in tree_data['tree'] if row['type'] == 'blob'}
    result = {}
    for path, spans in members.items():
        file = directory / path
        body = file.read_bytes()
        blob = sha1(f'blob {len(body)}\0'.encode() + body).hexdigest()
        row = index[path]
        checked((row['sha'], row['size']) == (blob, len(body))
                and all(0 < a <= b <= len(body.splitlines()) for a, b in spans), file)
        result[path] = {'file': binding(file), 'git_blob': blob, 'spans': ranges(body, spans)}
    return {'repo': pin['repo'], 'revision': pin['sha'], 'source_receipt': binding(meta),
            'official_commit': commit_file, 'official_tree': tree_file, 'members': result}


def project_e():
    members = {
        'gameObjs/items/rings/BlackHoleBand.java': [(84, 121), (132, 163)],
        'gameObjs/items/rings/VoidRing.java': [(29, 45), (80, 90)],
        'gameObjs/items/GemEternalDensity.java': [(62, 75), (117, 134), (225, 237)],
        'gameObjs/block_entities/AlchBlockEntityChest.java': [(26, 39), (46, 82)],
        'gameObjs/block_entities/DMPedestalBlockEntity.java': [(52, 81)],
        'events/TickEvents.java': [(27, 41)],
        'utils/ItemHelper.java': [(105, 129)],
        'utils/WorldHelper.java': [(400, 413)],
    }
    return {
        'stage': 'fixed_projecte_same_entity_multiple_container_remainders_and_player_attraction_candidate',
        'source': project_e_source({PROJECTE + path: spans for path, spans in members.items()}),
        'comparison': compare(('EA-0066', 'EA-0098', 'EA-0099', 'EA-0100')),
        'prior_fixed_gem_conversion': legacy_receipt('ce3776320ec20818007e'),
        'comparison_candidate': binding(AUDIT / 'general-ecology-botania-first-pouch-pre-pickup-remainder-candidate-20261204.json'),
        'findings': [
            'An active band in player inventory changes a nearby item entity\'s velocity only after simulated partial '
            'main inventory fit. The helper counts compatible gaps and assumes an empty slot fits the '
            'entire stack. In a bag the active band changes motion without consulting the bag handler '
            'passed into that method. Both can move a live source without committing any transfer.',
            'A running pedestal increases velocity toward its center on both tick sides. Close enough on '
            'the server, it tries the enumerated adjacent capabilities in order. Each real handler '
            'insertion leaves its returned remainder on the same item entity for the next handler, '
            'and a zero remainder discards that entity. The code does not call the native player '
            'pickup path here and tests no player owner UUID. A single original identity can thus '
            'be apportioned across multiple destinations in one observer interval.',
            'An active ring in an alchemical chest can commit to that chest alone, and returns false '
            'from the ring callback even after handling a drop. The chest capability exposes the same '
            'StackHandler, whose onContentsChanged marks it for server resync. The false return is '
            'not a destination inventory delta and does not negate the handler\'s own change callback.',
            'VoidRing combines the existing inventory-to-EMC pass and this collection behavior. In '
            'chest and bag it uses non-short-circuit OR, so the condensation result and the collector '
            'run independently in that order within the tick call. The stored conversion ledger '
            'cannot witness the original ground UUID on a later pass by itself.',
            'The distinct comparison is per-surface an attraction-only route, a single container '
            'route or an ordered multi-container residual chain. This is separate from native owner '
            'reservation, the drone\'s full simulation gate, first-matching pouch interception and '
            'the gem\'s already reviewed conversion of material that is in inventory.',
        ],
        'output_scope': 'The modern NeoForge source is a custody design comparison. The concrete runtime '
                        'handler contracts, destination disk durability, concurrent contacts and any old '
                        'Dynasty oil custody are outside this static source receipt.',
        'new_formal_credit': 0, 'new_native_credit': 0, 'game_or_java_started': False,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--verify', action='store_true')
    args = parser.parse_args()
    for name, content in (('tinkers-projectile-attributed-autosmelt', tinkers()),
                          ('projecte-attraction-and-destination-remainders', project_e())):
        file = AUDIT / f'general-ecology-{name}-candidate-20261209.json'
        result = json.dumps(content, ensure_ascii=False, indent=2) + '\n'
        if args.verify:
            checked(file.read_text() == result, file)
        else:
            with file.open('x', encoding='utf-8') as stream:
                stream.write(result)
        print(file.relative_to(ROOT))


if __name__ == '__main__':
    main()
