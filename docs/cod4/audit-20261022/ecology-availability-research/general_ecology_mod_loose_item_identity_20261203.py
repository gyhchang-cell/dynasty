"""Pin two external mod examples that retain a loose entity while changing its state."""

import argparse
from hashlib import sha1
import json

from general_ecology_gap_audit_20261129 import AUDIT, ROOT, binding, checked
from general_ecology_item_lifespan_extension_20261203 import OUTPUT as FORGE_EXPIRY
from general_ecology_item_pickup_target_reservation_20261203 import OUTPUT as RESERVATION
from general_ecology_observed_phase_boundaries_20261202 import source
from general_ecology_thrown_pickup_criteria_20261203 import OUTPUT as PICKUP_CRITERIA
from general_fixed_ecology_references_20261129 import LEDGER
from general_oil_player_stat_continuity_20261203 import load


OUTPUT = AUDIT / 'general-ecology-fixed-mod-same-object-stack-and-age-candidates-20261203.json'
SOURCE_ROOT = ROOT / 'tools/cod4/legacy-migration-acceptance/.work/sources'
AOA = SOURCE_ROOT / 'Tslat__Advent-Of-Ascension'
PNC = SOURCE_ROOT / 'TeamPneumatic__pnc-repressurized'
PNC_COPY = ROOT / 'build/cod4-pack-20261022/language-sources/TeamPneumatic__pnc-repressurized'


def aoa_source():
    manifest, tree = AOA / 'source.json', AOA / 'tree.json'
    ref, entries = load(manifest), load(tree)
    checked(ref['repo'] == 'Tslat/Advent-Of-Ascension' and ref['sha'] == entries['sha'] ==
            '7919b5fe48599e6105c5740937ce36c36ef21d16' and not entries['truncated'], manifest)
    index = {node['path']: node['sha'] for node in entries['tree'] if node['type'] == 'blob'}
    read = {}
    for member, spans in {
        'source/content/item/misc/ReservedItem.java': [(29, 48), (99, 124)],
        'source/content/item/misc/SequenceVerifiedItem.java': [(7, 24)],
        'source/event/PlayerEvents.java': [(75, 82), (256, 271)],
        'source/common/registration/item/AoAItems.java': [(147, 149)],
        'source/common/registration/item/AoADataComponents.java': [(25, 28)],
    }.items():
        file = AOA / member
        raw = file.read_bytes()
        blob = sha1(f'blob {len(raw)}\0'.encode() + raw).hexdigest()
        checked(blob == index[member], file)
        read[member] = {**source(file, spans), 'verified_git_blob': blob}
    return {'pin': binding(manifest), 'tree': binding(tree), 'original_source_ranges': read,
            'source_platform': 'the pinned AoA NeoForge source using item data components'}


def pneumatic_source():
    metadata = PNC / 'source.json'
    ref = load(metadata)
    checked(ref['repo'] == 'TeamPneumatic/pnc-repressurized' and
            ref['sha'] == '93d04cc52714742c4ef747eed82528d0fdbde581'
            and metadata.read_bytes() == (PNC_COPY / 'source.json').read_bytes(), metadata)
    read = {}
    for member, spans in {
        'common/item/NonDespawningItem.java': [(32, 59)],
        'common/item/EmptyPCBItem.java': [(44, 54)],
        'common/registry/ModItems.java': [(141, 146)],
        'mixin/accessors/ItemEntityAccess.java': [(1, 13)],
    }.items():
        rel = 'src/main/java/me/desht/pneumaticcraft/' + member
        primary, duplicate = PNC / rel, PNC_COPY / rel
        checked(primary.read_bytes() == duplicate.read_bytes(), primary)
        read[member] = {'primary': source(primary, spans), 'byte_identical_separate_cache': binding(duplicate)}
    return {'pin': binding(metadata), 'fixed_repository_metadata': ref, 'original_source_ranges': read,
            'binding_limit': 'Java source and matching second cache are retained. The mixin configuration '
                             'and loader-run application are not established by these files.'}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--verify', action='store_true')
    args = parser.parse_args()
    ledger = load(LEDGER)
    rows = {r['id']: r['semantic_key'] for r in ledger['accepted']}
    receipt = {
        'stage': 'AUTHOR_CANDIDATES_PINNED_MODS_IN_PLACE_STACK_REWRITE_AND_PRETICK_AGE_REWIND',
        'date_asia_shanghai': '2026-12-03', 'formal_ledger': binding(LEDGER), 'formal_count': ledger['independently_accepted'],
        'advent_of_ascension': {
            'fixed_source': aoa_source(),
            'mechanism': 'A server-player ItemTossEvent listener passes an actual ReservedItem to its '
                         'toss handler. At moon brightness 1 the molten upgrader’s ItemEntity has its '
                         'stack replaced in place with a newly instantiated verified moonstone stack. '
                         'The handler calls setItem on the same object and does not change or assign '
                         'its world UUID. The reserved stage component is registered for persistence '
                         'and network sync. Subsequent invalid-stage stacks can be cleared by the '
                         'loose item update. Admission and final pickup succeed outside these methods.',
            'formal_comparators': {key: rows[key] for key in ('EA-0020', 'EA-0066', 'EA-0088')},
            'dedup': 'EA-0020 changes a live actor with dimension exposure, EA-0066 changes custody and '
                     'may emit a new object, and EA-0088 rebuilds a loose object while carrying UUID. '
                     'The scoped candidate is this actual producer overwriting a loose stack type '
                     'during toss while preserving the existing object. Do not count each reserved item.',
            'related_prior_receipts': [binding(RESERVATION), binding(PICKUP_CRITERIA)],
            'application': 'An exact UUID at a receiving callback can span a payload replacement. '
                           'A qualified lantern-oil receipt also needs matching source and admitted payload. '
                           'No AoA registration in the private Dynasty runtime is inferred.',
        },
        'pneumaticcraft': {
            'fixed_source': pneumatic_source(),
            'mechanism': 'The registered unassembled and failed PCBs call the item update hook on the '
                         'server. It reads the current entity age through ItemEntityAccess. If younger '
                         'than the configured item lifespan minus one, the hook rewinds the same loose '
                         'entity via setExtendedLifetime and returns false so native tick continues. '
                         'The one-tick fake item created by the analogous native give path is excluded '
                         'by that age comparison, not by the thrower or recipient.',
            'formal_comparators': {key: rows[key] for key in ('EA-0010', 'EA-0066', 'EA-0088')},
            'dedup': 'The same-batch Forge expiry candidate uses a post-deadline listener to raise the '
                     'lifespan without rewinding age. This implementation renews age before native '
                     'expiry processing so it can keep ordinary update semantics. Leave as supporting '
                     'context if independent review treats both as one time-policy family.',
            'related_forge_expiry_receipt': binding(FORGE_EXPIRY),
            'application': 'World tick duration and stored Age can diverge from the actual item lifetime '
                           'policy. This fixed source has no demonstrated hook on the Dynasty oil item.',
        },
        'native_births': '24/30', 'same_uuid_pickups': '9/10', 'formal_credit_added': 0,
        'native_credit_added': 0, 'game_or_java_starts': 0,
    }
    text = json.dumps(receipt, ensure_ascii=False, indent=2) + '\n'
    if args.verify:
        checked(OUTPUT.read_text() == text, OUTPUT)
    else:
        with OUTPUT.open('x', encoding='utf-8') as handle:
            handle.write(text)
    print('verified pinned AoA in-place toss rewrite and PneumaticCraft pre-tick age rewind')


if __name__ == '__main__':
    main()
