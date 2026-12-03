"""Join verified private-runtime fresh births to exact entity-region NBT records."""

import argparse
from collections import Counter
import importlib.util
import json
from math import dist

from general_ecology_gap_audit_20261129 import AUDIT, ROOT, binding, checked
from general_ecology_observed_phase_boundaries_20261202 import DATE, load
from general_ecology_runtime04_registry_and_tags_20261202 import OUTPUT as REGISTRY
from general_ecology_runtime04_six_candidate_trace_20261202 import OUTPUT as SIX_TRACE
from general_ecology_runtime04_surface_water_controls_20261202 import OUTPUT as SURFACE
from general_ecology_saved_origin_join_20261202 import (
    NBT_READER, PRIVATE, WORK, base_actors, region_records, uid,
)


OUTPUT = AUDIT / 'general-ecology-runtime04-live-to-saved-water-control-uuids-20261202.json'
EARLY = WORK / 'static-handoff-20261024/world'
FORGE = AUDIT / 'general-tropical-fish-forge-redirect-and-birth-proof-20261126.json'
REGIONS = ('r.-5.-3.mca', 'r.-5.-4.mca', 'r.-6.-3.mca', 'r.-6.-4.mca')


def query(world, nbt, target_ids):
    checked(world.resolve() == world, world)
    inputs = []
    results = {}
    for name in REGIONS:
        path = world / 'entities' / name
        if not path.is_file():
            inputs.append({'missing': str(path.relative_to(ROOT))})
            continue
        info, chunks = region_records(path, world, nbt.Nbt)
        inputs.append(info)
        for location, roots in chunks:
            for index, actor in base_actors(roots):
                if 'UUID' not in actor:
                    continue
                identifier = uid(actor['UUID'])
                if identifier not in target_ids:
                    continue
                checked(identifier not in results, (identifier, location))
                results[identifier] = {
                    'entity_type': actor['id'], 'forge_spawn_reason': actor.get('forge:spawn_type'),
                    'persistence_required': actor.get('PersistenceRequired'), 'saved_health': actor.get('Health'),
                    'saved_position': actor['Pos'], 'saved_death_time': actor.get('DeathTime'),
                    'actor_indices': index, 'entity_chunk': location,
                }
    return inputs, results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--verify', action='store_true')
    args = parser.parse_args()
    nbt_spec = importlib.util.spec_from_file_location('runtime04_entity_controls', NBT_READER)
    nbt = importlib.util.module_from_spec(nbt_spec)
    nbt_spec.loader.exec_module(nbt)
    live = {r['uuid']: r for r in load(SURFACE)['same_private_runtime_control_records']}
    zombie, = load(SIX_TRACE)['per_species']['famished_refugee']['same_exact_chunk_independent_native_live_controls']
    zombie_birth = zombie['driver_join']['uuid']
    scope = set(live) | {zombie_birth}
    initial_files, initial = query(EARLY, nbt, scope)
    final_files, final = query(PRIVATE, nbt, scope)
    checked(not initial and final.keys() == live.keys() and len(final) == 26, (initial, final))
    records = []
    counts = Counter()
    for identifier, value in sorted(final.items()):
        observed = live[identifier]
        checked(observed['species'] == value['entity_type'] and value['forge_spawn_reason'] == 'NATURAL'
                and len(value['actor_indices']) == 1 and value['saved_health'] > 0
                and value['saved_death_time'] == 0, identifier)
        counts[value['entity_type']] += 1
        records.append({
            'uuid': identifier, 'original_driver_join': observed['driver_join_raw'],
            'original_native_stack_observer': observed['native_stack_observer_raw'],
            'original_same_object_readback': observed['later_live_raw'],
            'old_join_cell_center_to_later_saved_position_blocks':
                dist([observed['position'][0] + 0.5, observed['position'][1], observed['position'][2] + 0.5],
                     value['saved_position']),
            'later_saved_entity': value,
        })
    checked(counts == {'minecraft:squid': 14, 'minecraft:salmon': 12}, counts)
    registry_end = load(REGISTRY)['active_entity_registry_snapshots']['runtime04_final_saved_copy']
    checked(binding(PRIVATE / 'level.dat') == registry_end['file'], REGISTRY)
    receipt = {
        'stage': 'RUNTIME04_SAME_PRIVATE_LIVE_TO_SAVED_AQUATIC_CONTROL_LINEAGE',
        'date_asia_shanghai': DATE,
        'audited_live_control_records': binding(SURFACE), 'same_habitat_zombie_control': binding(SIX_TRACE),
        'prior_fixed_forge_spawn_redirect_source': binding(FORGE),
        'start_checkpoint_entity_region_inputs': initial_files,
        'later_private_entity_region_inputs': final_files,
        'later_level_checkpoint': registry_end['file'], 'later_checkpoint_world_tick': registry_end['game_tick'],
        'scope_target_uuid_count': len(scope), 'pre_existing_exact_uuid_matches': len(initial),
        'later_saved_same_uuid_counts': dict(sorted(counts.items())),
        'aquatic_spawn_to_saved_records': records,
        'same_chunk_zombie_control': {
            'uuid': zombie_birth, 'live_join': zombie['driver_join']['raw'],
            'later_same_live_object': zombie['later_live_same_entity']['raw'],
            'found_in_four_queried_entity_regions': False,
            'boundary': 'The control was observed admitted to the live level. It is not assigned a death, '
                        'despawn or save result from absence in this bounded storage search.',
        },
        'evidence_boundaries': [
            'Each aquatic control has the observing helper NATURAL stack, a non-disk join, a later exact live '
            'entity and an individually addressed entity-region record with the same UUID and stored NATURAL reason.',
            'The base Forge FinalizeSpawn notification precedes optional initialization and is separate from '
            'spawn cancellation. The later same-object and persisted reason readbacks are separate corroboration, '
            'without attributing what any individual event listener returned.',
            'All aquatic controls are separate native mob categories from the six targets. This strengthens the '
            'recording-path control while leaving the six-species birth denominator and loot denominator unchanged.',
        ],
        'births': [24, 30], 'same_uuid_pickups': [9, 10],
        'new_births': 0, 'formal_credit_added': 0, 'game_or_java_starts': 0,
    }
    text = json.dumps(receipt, indent=2, ensure_ascii=False) + '\n'
    if args.verify:
        checked(OUTPUT.read_text() == text, OUTPUT)
        print('Verified', OUTPUT.relative_to(ROOT))
    else:
        with OUTPUT.open('x', encoding='utf-8') as stream:
            stream.write(text)
        print('Wrote', OUTPUT.relative_to(ROOT))


if __name__ == '__main__':
    main()
