"""Verify the pinned Ice and Fire Death Worm virtual persistence policy."""

import argparse
from hashlib import sha1
import json
from zipfile import ZipFile

from general_ecology_gap_audit_20261129 import AUDIT, MAPPED, ROOT, binding, checked
from general_ecology_observed_phase_boundaries_20261202 import DATE, load, source
from general_fixed_ecology_references_20261129 import ARCHIVE_DIGESTS, LEDGER, MC, source_ranges


SNAPSHOT = ROOT / 'tools/cod4/legacy-migration-acceptance/.work/sources/AlexModGuy__Ice_and_Fire'
OUTPUT = AUDIT / 'general-ice-and-fire-death-worm-virtual-persistence-20261202.json'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--verify', action='store_true')
    args = parser.parse_args()
    meta_path, tree_path = SNAPSHOT / 'source.json', SNAPSHOT / 'tree.json'
    meta, tree = load(meta_path), load(tree_path)
    revision = '02b2922003cbce3c67dad55dfea79acf1721e0db'
    checked(meta['repo'] == 'AlexModGuy/Ice_and_Fire' and meta['sha'] == tree['sha'] == revision
            and tree['truncated'] is False, SNAPSHOT)
    entries = {row['path']: row for row in tree['tree']}
    sources = {}
    for name, spans in {
        'IafConfig.java': [(80, 85), (250, 254)],
        'config/BiomeConfig.java': [(49, 51)],
        'config/DefaultBiomes.java': [(151, 157)],
        'entity/IafEntityRegistry.java': [(49, 53)],
        'entity/EntityDeathWorm.java': [(292, 311), (385, 393), (827, 840)],
        'world/IafWorldRegistry.java': [(165, 167), (196, 203), (265, 265), (312, 316), (455, 458)],
        'world/feature/SpawnDeathWorm.java': [(24, 41)],
    }.items():
        key = 'src/main/java/com/github/alexthe666/iceandfire/' + name
        path = SNAPSHOT / key
        raw = path.read_bytes()
        git_blob = sha1(f'blob {len(raw)}\0'.encode() + raw).hexdigest()
        checked(len(raw) == entries[key]['size'] and git_blob == entries[key]['sha'], key)
        sources[name] = {**source(path, spans), 'git_blob_sha1': git_blob}
    ledger = {row['id']: row['semantic_key'] for row in load(LEDGER)['accepted']}
    base = binding(MAPPED)
    checked(base['sha256'] == ARCHIVE_DIGESTS[MAPPED], MAPPED)
    with ZipFile(MAPPED) as mapped:
        comparisons = source_ranges(mapped, {
            MC + 'world/entity/Mob.java': [(364, 369), (435, 448), (695, 725), (1105, 1107)],
            MC + 'world/level/NaturalSpawner.java': [(69, 81)],
        })
    receipt = {
        'stage': 'PINNED_TYPED_DESPAWN_OVERRIDE_COMPARISON',
        'date_asia_shanghai': DATE, 'repository': meta['repo'], 'revision': revision,
        'source_index': binding(meta_path), 'git_tree': binding(tree_path), 'sources': sources,
        'policy': [
            'The Death Worm is registered CREATURE. Matched configured biomes get a heightmap and biome-filtered '
            'surface Feature. The feature applies its flag, configured distance test and one-in-(rate+1) draw. '
            'This source initializes the explicit CHUNK_GENERATION reason before requesting world add.',
            'The feature ignores the add return and itself returns false. Source reports the fixed coordinate '
            'choice, not an accepted world write. The legacy distance calculation constructs its Z component '
            'from getYSpawn in this revision, so the helper name cannot establish a correct horizontal origin.',
            'Finalization assigns a random variant and scale, including a 1/20 multiplier of four. Its '
            'NBT methods store the variant, scale, age and home independently of the superclass flags.',
            'The entity type overrides isPersistenceRequired to always return true and removeWhenFarAway '
            'to always return false. This policy does not rely on the value of the serialized private field. '
            'It cannot by itself prove an admitted actor was alive or later serialized.',
        ],
        'dynasty_forge_comparison': {
            'mapped_source': base, 'members': comparisons,
            'note': 'Dynasty Forge stores the concrete PersistenceRequired field in Mob NBT. Its '
                    'despawn and spawn-state counting use virtual methods. A saved field value of zero alone '
                    'cannot establish that custom type-level or owner persistence was false.',
            'same_project_contrast': source(ROOT / 'src/main/java/com/dynasty/entity/ImperialSoldier.java', [(107, 118)]),
            'prior_storage_observations': binding(AUDIT / 'general-ecology-saved-actor-despawn-and-storage-20261202.json'),
        },
        'dedup': {
            'formal_neighbors': {key: ledger[key] for key in ('EA-0005', 'EA-0006', 'EA-0039', 'EA-0096')},
            'boundary': 'Treat feature lottery, heightmap and false return as contextual overlap with '
                        'existing worldgen families. Fixed virtual persistence contrasts with the prior '
                        'Mob field-based example. Keep as support for the pending post-admission comparison '
                        'unless independent review accepts distinct lifecycle semantics.',
        },
        'scope_limit': 'The historical Ice and Fire source is a comparator. A matching loaded mod artifact '
                       'and runtime policy are not established by this snapshot.',
        'formal_credit_added': 0, 'native_credit_added': 0, 'game_or_java_starts': 0,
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
