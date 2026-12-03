"""Verify the Betweenlands reuse boundary for a not-yet-admitted natural group actor."""

import argparse
from hashlib import sha1
import json
from zipfile import ZipFile

from general_ecology_betweenlands_event_and_facing_20261202 import (
    BATCH, CODE, OUTPUT as OLD_BETWEENLANDS, SNAPSHOT, SPAWNING, WORLD,
)
from general_ecology_gap_audit_20261129 import AUDIT, MAPPED, binding, checked
from general_ecology_observed_phase_boundaries_20261202 import source
from general_fixed_ecology_references_20261129 import ARCHIVE_DIGESTS, LEDGER, MC, source_ranges
from general_oil_player_stat_continuity_20261203 import load


OUTPUT = AUDIT / 'general-ecology-betweenlands-preinit-group-actor-reuse-candidate-20261203.json'
DUNGEON = AUDIT / 'general-betweenlands-dungeon-center-floor-and-attempt-occupancy-20261126.json'
COMPARATORS = {
    'EA-0008': 'Existing registered native SpawnerData callback preserves rejection and checks habitat '
               'at the planned position. The Compared actor was already constructed and survives '
               'some rejected attempts of the same Betweenlands group.',
    'EA-0034': 'Patrols place members through a bounded captain-first path; this branch reuses '
               'one uninitialized candidate within a selected biome group after an instance-level refusal.',
    'EA-0039': 'Unacknowledged admission and group caps were already reviewed. The candidate '
               'boundary is Actor object reuse before initialization and irreversible retirement afterward.',
    'EA-0087': 'School variant payload moves between actors; the same unused actor itself is '
               'repositioned on the pre-initialization path here.',
}


def read_fixed_betweenlands():
    manifest = BATCH / 'source-manifest.json'
    pin = load(manifest)[0]
    commit_path = BATCH / 'provenance' / SNAPSHOT / 'commit.json'
    tree_path = commit_path.with_name('tree.json')
    commit, tree = load(commit_path), load(tree_path)
    checked(pin['repo'] == 'Angry-Pixel/The-Betweenlands' and pin['branch'] == '1.12-fixes'
            and pin['commit'] == commit['sha'] == 'eafac1c217cdf304d477b025708e0dadf82b6953'
            and pin['git_tree'] == commit['tree']['sha'] == tree['sha'] and not tree['truncated'], pin['commit'])
    files = {row['path']: row for row in pin['files']}
    blobs = {row['path']: row['sha'] for row in tree['tree'] if row['type'] == 'blob'}
    read = {}
    for relative, spans in {
        'common/TheBetweenlands.java': [(244, 244)],
        WORLD + 'biome/BiomeBetweenlands.java': [(73, 98)],
        WORLD + 'biome/BiomeSwamplands.java': [(81, 98)],
        SPAWNING + 'WorldMobSpawner.java': [(134, 174)],
        SPAWNING + 'AreaMobSpawner.java': [(328, 337), (393, 427), (452, 485), (502, 533), (557, 629), (647, 658)],
        SPAWNING + 'spawners/CaveSpawnEntry.java': [(17, 37), (42, 70)],
        'api/entity/spawning/ICustomSpawnEntry.java': [(187, 202)],
    }.items():
        key = CODE + relative
        path = BATCH / 'sources' / SNAPSHOT / key
        raw = path.read_bytes()
        blob = sha1(f'blob {len(raw)}\0'.encode() + raw).hexdigest()
        summary = source(path, spans)
        checked(summary['sha256'] == files[key]['sourceSha256'] and blob == blobs[key] == files[key]['source_blob'], key)
        read[relative] = {**summary, 'git_blob': blob}
    return {'fixed_revision': {key: pin[key] for key in ('repo', 'branch', 'commit', 'git_tree')},
            'source_manifest': binding(manifest), 'commit': binding(commit_path), 'tree': binding(tree_path),
            'actual_source_files': read}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--verify', action='store_true')
    args = parser.parse_args()
    mapped = binding(MAPPED)
    checked(mapped['sha256'] == ARCHIVE_DIGESTS[MAPPED], mapped)
    with ZipFile(MAPPED) as archive:
        native = source_ranges(archive, {MC + 'world/level/NaturalSpawner.java': [(148, 193), (228, 242)]})
    ledger = load(LEDGER)
    compare = {row['id']: {'semantic_key': row['semantic_key'], 'distinction': COMPARATORS[row['id']]}
               for row in ledger['accepted'] if row['id'] in COMPARATORS}
    checked(compare.keys() == COMPARATORS.keys(), compare)
    receipt = {
        'stage': 'AUTHOR_CANDIDATE_BETWEENLANDS_ACTOR_REUSE_BEFORE_INITIALIZATION',
        'date_asia_shanghai': '2026-12-03', 'fixed_betweenlands_source': read_fixed_betweenlands(),
        'native_1_20_1_comparator': {'mapped_source': mapped, 'source_ranges': native},
        'scope_dedup': {'ledger': binding(LEDGER), 'formal_count': ledger['independently_accepted'],
                        'comparators': compare, 'earlier_weight_and_position_facing': binding(OLD_BETWEENLANDS),
                        'earlier_attempt_budget': binding(DUNGEON)},
        'mechanism': [
            'A four-tick Betweenlands world listener runs two height-biased passes while spawning '
            'is enabled. The Swamplands includes an Olm cave row with wildlife group size 3 to 5 '
            'and permission to place members in water. The inner loop proposes a new offset around '
            'a fixed center, including a bounded vertical offset.',
            'The first habitat-qualified position creates a cached actor. When Forge or the '
            'default instance rule rejects the position before initialization, the actor stays in '
            'the group cache. The next qualified position sets new coordinates/yaw on that object '
            'and evaluates the gates again. There is no per-attempt object reset on this route.',
            'After passing the early gate the code can run initial spawn and receive group data. '
            'If the final collision check fails, it kills the cached actor and clears it. A returned '
            'groupData is still retained by the group loop. If the final collision check passes, '
            'the add is requested and the cache is cleared despite not checking the add Boolean. '
            'At loop exit a still-unused cached actor is killed.',
        ],
        'dynasty_fit': 'The old custom world hook establishes an alternative object lifecycle. The '
                       'fixed Forge 1.20.1 NaturalSpawner path creates a new Mob at each accepted type '
                       'position, before the instance check. The old retry UUID behavior should not '
                       'be assumed for Dynasty. Neither source supplies a live attempt, UUID or '
                       'selection for one of the six missing births.',
        'proposal_boundary': 'One scoped candidate for the unused actor’s lifetime before/after '
                             'initialization. Weight, band scheduling, facing and unchecked '
                             'admission accounting have zero new credit here.',
        'native_births': '24/30', 'same_uuid_pickups': '9/10', 'formal_credit_added': 0,
        'native_credit_added': 0, 'game_or_java_starts': 0,
    }
    encoded = json.dumps(receipt, ensure_ascii=False, indent=2) + '\n'
    if args.verify:
        checked(OUTPUT.read_text() == encoded, OUTPUT)
    else:
        with OUTPUT.open('x', encoding='utf-8') as handle:
            handle.write(encoded)
    print('verified the pinned Betweenlands pre-init object reuse and post-init retirement boundary')


if __name__ == '__main__':
    main()
