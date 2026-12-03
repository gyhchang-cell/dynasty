"""Separate plain item destruction from a damaged container releasing fresh item IDs."""

import argparse
import json
import re
from zipfile import ZipFile

from general_ecology_gap_audit_20261129 import AUDIT, MAPPED, ROOT, binding, checked, ranges
from general_ecology_private_jar_birth_inputs_20261202 import JAR_RELATIVE, LAUNCH, PRIVATE
from general_ecology_runtime04_join_veto_boundaries_20261202 import inspect
from general_ecology_runtime04_six_candidate_trace_20261202 import OLD
from general_fixed_ecology_references_20261129 import ARCHIVE_DIGESTS, FORGE, LEDGER, MC, source_ranges
from general_oil_player_stat_continuity_20261203 import OUTPUT as STATS, load


OUTPUT = AUDIT / 'general-ecology-item-damage-and-container-release-origin-candidate-20261204.json'
AGE_POLICY = AUDIT / 'general-ecology-item-expiry-same-uuid-and-saved-age-candidate-20261203.json'
INV = AUDIT / 'general-lantern-oil-retained-holder-inventory-20261203.json'


def history():
    observer = ROOT / 'tools/cod4/ecology-acceptance/src/EcologyLiveAcceptance.java'
    manifest = OLD.with_name('phase8-inputs-before.json')
    pin = binding(observer)
    checked(load(manifest)[pin['path']] == pin['sha256'], observer)
    body = observer.read_bytes()
    subscribers = sorted(m.decode() for m in re.findall(rb'@SubscribeEvent[^\n]*?\bvoid (\w+)\(', body))
    checked(subscribers == ['drops', 'finalizeSpawn', 'join', 'login', 'pickup', 'start', 'tick'], subscribers)
    stats = load(STATS)
    checked(len(stats['real_original_unit_drops']) == 9
            and stats['oil_pickup_event_matching_either_original_uuid_or_item_count'] == 0
            and stats['matching_original_oil_receiver'] is None and stats['matching_original_oil_slot'] is None, STATS)
    return {'phase8_inputs': binding(manifest), 'observer_source': pin, 'subscribers': subscribers,
            'tracked_fields_and_event_sources': ranges(body, [(42, 50), (75, 79), (88, 90)]),
            'original_uuids_and_stats_existing_receipt': binding(STATS),
            'recorded_empty_holder_evidence_previous_receipt': binding(INV),
            'exact_historical_destruction_or_child_release_event_identified': False}


def build():
    archive = binding(MAPPED)
    checked(archive['sha256'] == ARCHIVE_DIGESTS[MAPPED], MAPPED)
    with ZipFile(MAPPED) as sources:
        selected = source_ranges(sources, {
            MC + 'world/entity/Entity.java': [(220, 225), (444, 492), (523, 531), (556, 559), (2427, 2428)],
            MC + 'world/entity/item/ItemEntity.java': [(37, 66), (172, 183), (272, 302), (316, 325), (343, 363)],
            MC + 'world/item/Item.java': [(89, 96), (115, 120), (377, 379), (460, 465)],
            MC + 'world/item/BundleItem.java': [(214, 222), (233, 236)],
            MC + 'world/item/BlockItem.java': [(223, 238)],
            MC + 'world/item/ItemUtils.java': [(45, 52)],
            FORGE + 'common/extensions/IForgeItemStack.java': [(545, 554)],
            FORGE + 'common/extensions/IForgeItem.java': [(733, 743)],
        })
    jar = PRIVATE / JAR_RELATIVE
    frozen = binding(jar)
    checked(frozen['sha256'] == load(LAUNCH)['final_private_files_sha256'][JAR_RELATIVE], jar)
    with ZipFile(jar) as deployed:
        class_name = 'com/dynasty/expansion/ExpansionContent'
        material = [
            inspect(deployed, class_name, '<clinit>', (37, 39, 41),
                    {37: 'lantern_oil', 39: 'locust_dust', 41: 'of'}),
            inspect(deployed, class_name, 'lambda$static$0', (6, 16, 19, 23, 27, 30),
                    {1: 'locust_dust', 9: 'com/dynasty/expansion/CropDust', 19: 'net/minecraft/world/item/Item',
                     23: 'net/minecraft/world/item/Item$Properties', 27: '<init>', 30: '<init>'}),
        ]
    ledger = load(LEDGER)
    keys = {row['id']: row['semantic_key'] for row in ledger['accepted']}
    checked(len(keys) >= 97 and len(keys) == ledger['independently_accepted'], LEDGER)
    return {
        'stage': 'pinned_damage_destroy_before_discard_and_optional_container_child_release',
        'fixed_vanilla_forge': {'archive': archive, 'members': selected},
        'private_release_material_factory': {'jar': frozen, 'methods': material},
        'historical_observer': history(),
        'deduplication': {
            'formal_count_base': 97,
            'comparing': {k: keys[k] for k in ('EA-0036', 'EA-0057', 'EA-0065', 'EA-0066', 'EA-0088', 'EA-0098')},
            'earlier_same_uuid_expiry_candidate': binding(AGE_POLICY),
            'scope': 'Only the lethal non-living damage callback dispatching the loose container '
                     'payload to fresh item identities is proposed. Bundle and Shulker Box are two '
                     'consumers of ItemUtils.onContainerDestroyed and count together at most once. '
                     'The standalone lifespan, transfer, merge, pickup and fire/void causes are '
                     'related differences or controls and take no separate credit here.',
        },
        'findings': [
            'The original default ItemEntity has five health and saves Health, Age and PickupDelay '
            'separately. A recognized server damage source can decrement health and run the stack '
            'destruction hook before the entity is discarded. Generic expiry and below-world '
            'routes directly discard, bypassing this payload hook.',
            'Forge relays the source-sensitive stack destruction to the item hook and then, by '
            'default, to the legacy override. A loose shulker box reads BlockEntityTag.Items, '
            'while a loose bundle reads its Items list. Both decode the stacks and request one '
            'fresh entity per decoded stack at the destroyed container location. The helper neither '
            'copies the parent UUID nor assigns it as a pickup owner, and ignores the admission result.',
            'In the pinned later Dynasty jar lantern oil creates a plain Item with default '
            'Properties, separately from custom crop dust. Ordinary direct damage to the '
            'loose oil has no container payload to emit. Finding a visually identical oil stack '
            'near a destroyed container could establish neither the original loose item UUID '
            'nor which player had placed it in that container.',
            'The pinned last old observer logs LivingDropsEvent, NATURAL-provenance joins and '
            'an exact QA-player pickup event. Ordinary item damage/removal and the child '
            'container-stack admission are not among the subscribed historical event channels. '
            'The old nine originals therefore remain unresolved by this reference.',
        ],
        'new_native_or_formal_credit': 0, 'no_game_or_java': True,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--verify', action='store_true')
    args = parser.parse_args()
    content = json.dumps(build(), indent=2, ensure_ascii=False) + '\n'
    if args.verify:
        checked(OUTPUT.read_text() == content, OUTPUT)
    else:
        with OUTPUT.open('x', encoding='utf-8') as stream:
            stream.write(content)
    print(OUTPUT.relative_to(ROOT))


if __name__ == '__main__':
    main()
