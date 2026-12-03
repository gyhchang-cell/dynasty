"""Verify same-object expiry extension and its separate merge and persisted-age boundaries."""

import argparse
from collections import Counter
from hashlib import sha256
import importlib.util
import json
from zipfile import ZipFile

from general_ecology_gap_audit_20261129 import AUDIT, MAPPED, ROOT, binding, checked
from general_ecology_private_jar_birth_inputs_20261202 import OUTPUT as PRIVATE_JAR
from general_ecology_runtime04_release_habitat_branches_20261202 import switch_decoder
from general_ecology_saved_origin_join_20261202 import NBT_READER, PRIVATE, WORK, base_actors, region_records
from general_fixed_ecology_references_20261129 import ARCHIVE_DIGESTS, FORGE, LEDGER, MC, source_ranges
from general_oil_player_stat_continuity_20261203 import LAST, load
from general_oil_runtime04_pickup_relays_20261203 import OUTPUT as RELAYS


OUTPUT = AUDIT / 'general-ecology-item-expiry-same-uuid-and-saved-age-candidate-20261203.json'
COMPARATORS = {
    'EA-0010': 'A colony serializes live actors and creates fresh release attempts using its stored supply. '
               'This event mutates the lifespan of the same still-loose entity.',
    'EA-0035': 'A travel projectile later creates a temporary encounter. It does not control loose-item '
               'merge eligibility or its persistent age field.',
    'EA-0066': 'Existing loose object enters Allay custody and is released through its route. The expiry '
               'event changes no holder and performs no item transfer.',
    'EA-0088': 'The dimension portal reconstructs the loose object while preserving UUID and can request a '
               'merge. Expiry cancellation adds a budget on the current object without reconstructing it.',
}


def fixed_mechanism():
    mapped = binding(MAPPED)
    checked(mapped['sha256'] == ARCHIVE_DIGESTS[MAPPED], MAPPED)
    with ZipFile(MAPPED) as archive:
        native = source_ranges(archive, {
            MC + 'world/entity/item/ItemEntity.java': [(32, 48), (60, 66), (102, 110), (154, 184), (218, 222),
                                                        (262, 268), (298, 335), (343, 364), (416, 447)],
            FORGE + 'event/ForgeEventFactory.java': [(483, 496)],
            FORGE + 'event/entity/item/ItemExpireEvent.java': [(11, 43)],
            FORGE + 'common/extensions/IForgeItem.java': [(258, 269), (303, 314)],
            FORGE + 'common/extensions/IForgeItemStack.java': [(261, 281)],
        })
    archive = load(PRIVATE_JAR)['exact_private_jar']
    path = ROOT / archive['path']
    checked(binding(path) == archive, path)
    member = 'com/dynasty/expansion/ExpansionContent.class'
    with ZipFile(path) as z:
        raw = z.read(member)
    decoded = {m['name']: m['instructions'] for m in switch_decoder()(
        raw, {'<clinit>', 'lambda$static$0'})['selected_methods']}
    init = {row['pc']: row for row in decoded['<clinit>']}
    checked(init[37]['resolved'] == 'lantern_oil' and init[78]['resolved']['bootstrap_args'][1]['target']['name'] ==
            'lambda$static$0', init[37])
    factory = decoded['lambda$static$0']
    checked('locust_dust' in [r.get('resolved') for r in factory] and
            {r.get('resolved') for r in factory if r['opcode'] == 'new'} >=
            {'net/minecraft/world/item/Item', 'net/minecraft/world/item/Item$Properties'}, factory)
    return {'mapped_archive': mapped, 'source_spans': native, 'sealed_lantern_oil_factory': {
        'outer_jar': archive, 'member': member, 'member_sha256': sha256(raw).hexdigest(),
        'initializer_key_and_supplier': [init[37], init[78]], 'supplier_body': factory,
    }}


def read_lifetime_scope():
    spec = importlib.util.spec_from_file_location('item_age_scope_nbt', NBT_READER)
    nbt = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(nbt)
    out = {}
    for name, world in (('original', WORK / 'live-run1/world'), ('retained_private', PRIVATE)):
        ages = []
        life = Counter()
        pins = []
        for path in sorted(world.glob('**/entities/r.*.*.mca')):
            region, records = region_records(path, world, nbt.Nbt)
            pins.append(region)
            for _, actors in records:
                for _, actor in base_actors(actors):
                    if actor['id'] == 'minecraft:item':
                        ages.append(actor['Age'])
                        life[actor.get('Lifespan')] += 1
        checked(life == {6000: 94 if name == 'original' else 166} and 0 <= min(ages) <= max(ages) < 6000, life)
        out[name] = {'item_snapshot_count': len(ages), 'age_min_max': [min(ages), max(ages)],
                     'saved_lifespan_counts': life, 'region_bindings': pins}
    inspected = load(RELAYS)
    helper, = inspected['mod_jars_by_symbol']['forge_expiration']
    checked(helper == 'dynasty-ecology-native-acceptance-1.4.0.jar', helper)
    last = load(LAST)['original']
    checked(last['last_positive_item_age_unobserved'] and
            last['last_positive_elapsed_server_ticks_after_drop_capture'] == 6000, last)
    return {'world_snapshots': out, 'fixed_pack_expire_reference_inventory': binding(RELAYS),
            'only_direct_expire_symbol_in_inventory': helper, 'last_original_oil_readpoint': binding(LAST),
            'elapsed_ticks_for_known_original_uuid': 6000, 'known_actual_age_at_readpoint': None}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--verify', action='store_true')
    args = parser.parse_args()
    ledger = load(LEDGER)
    comparisons = {row['id']: {'semantic_key': row['semantic_key'], 'bounded_difference': COMPARATORS[row['id']]}
                   for row in ledger['accepted'] if row['id'] in COMPARATORS}
    checked(comparisons.keys() == COMPARATORS.keys(), comparisons)
    receipt = {
        'stage': 'AUTHOR_CANDIDATE_SAME_OBJECT_EXPIRY_BUDGET_AND_AGE_PERSISTENCE',
        'date_asia_shanghai': '2026-12-03', 'fixed_source': fixed_mechanism(), 'actual_saved_scope': read_lifetime_scope(),
        'dedup': {'ledger': binding(LEDGER), 'formal_count_at_read': ledger['independently_accepted'],
                  'comparisons': comparisons},
        'mechanism': [
            'Native age increments when the loose entity ticks. At its current lifespan, Forge posts '
            'ItemExpireEvent on the same object, whose ordinary uncanceled outcome discards it. '
            'A canceled event returns extraLife. Negative values still discard, zero leaves the same '
            'deadline and a positive value increments lifespan without resetting age or replacing the UUID.',
            'The separate native merge gate still requires age < 6000. The surviving object can stay '
            'eligible for player touch if the ordinary pickup delay, target and inventory conditions permit it. '
            'Lifespan is saved as int, while age is saved as a signed short. For an extension long enough '
            'to reach exactly age 32768, default serialization can re-read that age as -32768, the '
            'infinite-age sentinel. This last boundary is a fixed-source consequence with zero observed cases.',
            'The archived endpoints have only lifespan 6000. The earlier pack reference screen found only '
            'the passive helper directly referencing this event. The helper samples notification state '
            'and does not renew the item. Neither the source scan nor the two endpoints rule out a '
            'modifying listener or expired item outside the captured scope.',
            'The last original oil anchor is 6000 world ticks after the drop capture. Local entity age, '
            'listener outcome, possession and later same-object readback are missing. This reference '
            'cannot attach an expiry, an extension or a pickup to that old oil UUID.',
        ],
        'proposal_boundary': 'One source-only expiry budget reference if independently accepted. The merge cutoff '
                             'and signed age round trip are consequences of prolonging the same loose object.',
        'native_births': '24/30', 'same_uuid_pickups': '9/10', 'formal_credit_added': 0,
        'native_credit_added': 0, 'game_or_java_starts': 0,
    }
    payload = json.dumps(receipt, ensure_ascii=False, indent=2) + '\n'
    if args.verify:
        checked(OUTPUT.read_text() == payload, OUTPUT)
    else:
        with OUTPUT.open('x', encoding='utf-8') as handle:
            handle.write(payload)
    print('verified native item lifetime extension and 260 archived standard-lifetime loose item endpoints')


if __name__ == '__main__':
    main()
