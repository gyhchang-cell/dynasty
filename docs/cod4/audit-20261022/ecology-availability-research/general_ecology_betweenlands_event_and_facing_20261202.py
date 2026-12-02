"""Pin distinct ecology comparisons to the retained Betweenlands 1.12 branch."""

import argparse
from hashlib import sha1
import json

from general_ecology_gap_audit_20261129 import AUDIT, ROOT, binding, checked
from general_ecology_observed_phase_boundaries_20261202 import DATE, load, source
from general_fixed_ecology_references_20261129 import LEDGER


BATCH = ROOT / 'tools/cod4/legacy-migration-acceptance/helpers/halley-migration/batch-053'
SNAPSHOT = 'Angry-Pixel__The-Betweenlands'
CODE = 'src/main/java/thebetweenlands/'
WORLD = 'common/world/'
SPAWNING = WORLD + 'biome/spawning/'
OUTPUT = AUDIT / 'general-betweenlands-event-weight-and-facing-handoff-20261202.json'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--verify', action='store_true')
    args = parser.parse_args()
    manifest = BATCH / 'source-manifest.json'
    pin = load(manifest)[0]
    checked(pin['repo'] == 'Angry-Pixel/The-Betweenlands' and pin['branch'] == '1.12-fixes'
            and pin['commit'] == 'eafac1c217cdf304d477b025708e0dadf82b6953', manifest)
    proof = BATCH / 'provenance' / SNAPSHOT
    commit_path, tree_path = proof / 'commit.json', proof / 'tree.json'
    commit, tree = load(commit_path), load(tree_path)
    checked(commit['sha'] == pin['commit'] and commit['tree']['sha'] == pin['git_tree'] == tree['sha']
            and tree['truncated'] is False, proof)
    inventory = {f['path']: f for f in pin['files']}
    tree_hash = {f['path']: f['sha'] for f in tree['tree'] if f['type'] == 'blob'}
    refs = {}
    for filename, spans in {
        'common/TheBetweenlands.java': [(244, 244)],
        WORLD + 'biome/BiomeBetweenlands.java': [(62, 68), (73, 98)],
        WORLD + 'biome/BiomeSwamplands.java': [(83, 91)],
        WORLD + 'event/BLEnvironmentEventRegistry.java': [(31, 42), (49, 58), (91, 93)],
        WORLD + 'event/BLEnvironmentEvent.java': [(159, 172)],
        WORLD + 'event/EventBloodSky.java': [(14, 16), (36, 49)],
        WORLD + 'event/TimedEnvironmentEvent.java': [(132, 158), (224, 244)],
        SPAWNING + 'WorldMobSpawner.java': [(43, 66), (154, 174)],
        SPAWNING + 'AreaMobSpawner.java': [(178, 212), (425, 473), (502, 528), (562, 610), (620, 626)],
        SPAWNING + 'spawners/ConditionalSpawnEntry.java': [(20, 57), (64, 73)],
        SPAWNING + 'spawners/SurfaceSpawnEntry.java': [(52, 68)],
        SPAWNING + 'spawners/GreeblingSpawnEntry.java': [(16, 47)],
        WORLD + 'storage/BetweenlandsWorldStorage.java': [(256, 298)],
        'common/entity/mobs/EntityGreebling.java': [(81, 89), (106, 112), (157, 169), (221, 223)],
        'util/WeightedList.java': [(35, 60)],
    }.items():
        key = CODE + filename
        path = BATCH / 'sources' / SNAPSHOT / key
        raw = path.read_bytes()
        blob = sha1(f'blob {len(raw)}\0'.encode() + raw).hexdigest()
        meta = inventory[key]
        ref = source(path, spans)
        checked(ref['sha256'] == meta['sourceSha256'] and blob == meta['source_blob'] == tree_hash[key], key)
        refs[filename] = {**ref, 'git_blob_sha1': blob}
    ledger = {row['id']: row['semantic_key'] for row in load(LEDGER)['accepted']}
    dungeon = AUDIT / 'general-betweenlands-dungeon-center-floor-and-attempt-occupancy-20261126.json'
    receipt = {
        'stage': 'TWO_PINNED_SOURCE_COMPARISONS_AWAITING_INDEPENDENT_DEDUP',
        'date_asia_shanghai': DATE,
        'source_revision': {key: pin[key] for key in ('repo', 'branch', 'commit', 'git_tree')},
        'source_manifest': binding(manifest), 'commit_metadata': binding(commit_path),
        'tree_metadata': binding(tree_path), 'file_readbacks': refs,
        'event_weight_comparison': {
            'scope': 'An independently timed and saved environment event changes the live distribution of '
                     'candidate species and their live-versus-base occupancy allowance.',
            'mechanism': [
                'A server tick listener runs the Betweenlands world spawner every fourth world tick with players '
                'and the mob-spawn rule enabled. A named dimension registry exposes Blood Sky active state. '
                'The stored active flag and timer values are separate from any subsequently spawned entity.',
                'The event wrapper computes weight at the chosen group-center position before any candidate type '
                'is drawn. It copies the parent weight when on, otherwise zero. With caller protection against '
                'total weight zero, a zero-weight entry is skipped by the strict-negative weighted draw.',
                'On this wrapper path update does not call parent.update. The inner surface entry height cutoff '
                'is not propagated by the wrapper update. Its candidate placement still delegates the parent '
                'surface rule. Regular and event Firefly rows remain distinct entries for the same entity class.',
                'The world spawner chooses the max of the ceiling-scaled base and effective limits for the '
                'selected entry. Counts are looked up by entity class, while weight shares are entry-specific. '
                'Thus the event affects both whether a row is selectable and its event-dependent share.',
                'The event snapshot is not recomputed in the member offset loop. The parent decides placement, '
                'then actual instance checks and special-spawn hooks run. The saved per-entry interval map is '
                'updated when a group is credited inside the loop, which ignores the world add Boolean.',
                'The wrapped example delegates isSaved to its -1 inner entry, even though the wrapper has '
                'a positive ID. Its interval entry is therefore not emitted by the biome NBT writer. This '
                'does not affect the separate saved timer of the dimension event.',
            ],
            'dedup': {'related_earlier_dungeon_candidate': binding(dungeon),
                      'boundary': 'The center conditional wrapper, weighted selection and unchecked add also occur '
                                  'in the dungeon comparison. Only an independent timed event changing both '
                                  'the distribution and effective occupancy bound is proposed here. Count as '
                                  'support for the existing family if whole-policy review finds overlap.',
                      'formal_neighbors': {key: ledger[key] for key in ('EA-0001', 'EA-0003', 'EA-0039', 'EA-0096')}},
        },
        'greebling_facing_comparison': {
            'scope': 'A placement-specific cardinal ledge direction is retained across the admission request and '
                     'written into the actor payload used for later facing.',
            'mechanism': [
                'The Swamplands row uses group size 1–3, local check radius 64 and group radius 4. It inherits '
                'the surface predicate and its height weight. On a proposed member block it shuffles cardinals '
                'and looks for a loaded horizontal neighbor that is air with air below.',
                'The first suitable direction is stored in the placement entry. After actual instance checks, '
                'normal initialization can choose a random facing. When the scheduler calls world.spawnEntity '
                'it ignores the result, then calls onSpawned synchronously, which overwrites the facing with '
                'the placement direction on that same actor.',
                'The orientation controls yaw in onUpdate and round-trips the integer facing through entity NBT. '
                'This is source support for a potential placement-to-state handoff. No accepted storage event or '
                'per-actor identity trace is supplied by the fixed source.',
            ],
            'dedup': {'boundary': 'The neighbor search is not a world structure orientation. Group phenotype '
                                  'selection is contextual and not included as a second claim. The handoff '
                                  'uses an exact chosen habitat direction consumed into actor state.',
                      'formal_neighbors': {key: ledger[key] for key in ('EA-0007', 'EA-0012', 'EA-0087')}},
        },
        'dynasty_application_boundary': 'Offsets, post-placement state and individual persistence need separate '
                                         'evidence. Forge 1.20.1 Dynasty does not use this 1.12.2 mod spawner.',
        'formal_credit_added': 0, 'native_credit_added': 0, 'game_or_java_starts': 0,
    }
    payload = json.dumps(receipt, indent=2, ensure_ascii=False) + '\n'
    if args.verify:
        checked(OUTPUT.read_text() == payload, OUTPUT)
        print('Verified', OUTPUT.relative_to(ROOT))
    else:
        with OUTPUT.open('x', encoding='utf-8') as stream:
            stream.write(payload)
        print('Wrote', OUTPUT.relative_to(ROOT))


if __name__ == '__main__':
    main()
