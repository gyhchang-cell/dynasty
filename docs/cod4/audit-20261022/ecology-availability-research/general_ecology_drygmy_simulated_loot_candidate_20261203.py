"""Bind the Drygmy's fake-player loot evaluation and destination inventory boundary."""

import argparse
import json
from zipfile import ZipFile

from general_ecology_gap_audit_20261129 import AUDIT, MAPPED, ROOT, binding, checked, ranges
from general_ecology_runtime04_registry_and_tags_20261202 import OUTPUT as REGISTRY
from general_fixed_ecology_references_20261129 import ARCHIVE_DIGESTS, LEDGER, MC, source_ranges
from general_oil_historical_field_join_20261129 import record
from general_oil_player_stat_continuity_20261203 import load


OUTPUT = AUDIT / 'general-ecology-ars-drygmy-live-entity-loot-evaluation-candidate-20261203.json'
FOLDER = 'baileyholl__Ars-Nouveau'
BASE = ROOT / 'tools/cod4/legacy-migration-acceptance/.work/sources' / FOLDER
COPY = ROOT / 'build/cod4-pack-20261022/language-sources' / FOLDER
REVIEWED = AUDIT.parent / 'legacy-migration-acceptance/reviewed.jsonl'
REVISION = '7ee8826269df07cc599a9738d76bcaaea4d8daa7'
PRIOR_CANDIDATE = '9cbb67147f80cc78261b'
COMPARATORS = ('EA-0026', 'EA-0027', 'EA-0048', 'EA-0050', 'EA-0057', 'EA-0065')


def previous_review():
    offset = 0
    needle = PRIOR_CANDIDATE.encode()
    with REVIEWED.open('rb') as stream:
        for n, raw in enumerate(stream, 1):
            if needle in raw:
                row = json.loads(raw)
                if row['candidate_id'] == PRIOR_CANDIDATE:
                    checked(row['status'] == 'accepted'
                            and row['family'] == 'ars-drygmy-earned-production-progress-versus-resource-receipt',
                            row)
                    return {'path': str(REVIEWED.relative_to(ROOT)), 'raw': record(n, offset, raw),
                            'family': row['family'], 'trigger': row['trigger'],
                            'distinct_prior_scope': row['preservation']}
            offset += len(raw)
    raise ValueError('Drygmy legacy review no longer available')


def fixed_source():
    manifest, other = BASE / 'source.json', COPY / 'source.json'
    provenance = load(manifest)
    checked(provenance['repo'] == 'baileyholl/Ars-Nouveau' and provenance['sha'] == REVISION
            and manifest.read_bytes() == other.read_bytes(), manifest)
    sources = {}
    for file, spans in {
        'common/block/tile/DrygmyTile.java': [(56, 83), (86, 108), (133, 149), (151, 219), (223, 243)],
        'common/entity/goal/drygmy/CollectEssenceGoal.java': [(29, 55), (57, 105)],
        'common/block/tile/MobJarTile.java': [(115, 128), (182, 192), (228, 265)],
        'api/ANFakePlayer.java': [(26, 34), (39, 45), (52, 62)],
        'api/util/BlockUtil.java': [(152, 172)],
    }.items():
        suffix = 'src/main/java/com/hollingsworth/arsnouveau/' + file
        path, copy = BASE / suffix, COPY / suffix
        raw = path.read_bytes()
        checked(raw == copy.read_bytes() and spans[-1][1] <= len(raw.splitlines()), path)
        sources[file] = {'file': binding(path), 'same_bytes_frozen_copy': binding(copy), 'spans': ranges(raw, spans)}
    return {'repository': provenance['repo'], 'revision': provenance['sha'], 'manifest': binding(manifest),
            'second_identical_manifest': binding(other), 'sources': sources}


def build():
    ledger = load(LEDGER)
    rows = {r['id']: r['semantic_key'] for r in ledger['accepted']}
    checked(len(rows) == ledger['independently_accepted'] and len(rows) >= 97, LEDGER)
    vanilla = binding(MAPPED)
    checked(vanilla['sha256'] == ARCHIVE_DIGESTS[MAPPED], MAPPED)
    with ZipFile(MAPPED) as archive:
        sources = source_ranges(archive, {
            MC + 'world/level/storage/loot/predicates/LootItemKilledByPlayerCondition.java': [(20, 29)],
            MC + 'world/entity/LivingEntity.java': [(1358, 1389), (1402, 1413)],
        })
    package = load(REGISTRY)
    jar_list = [r['path'].lower() for r in package['exact_outer_private_jars']]
    checked(not any('ars_nouveau' in p or 'ars-nouveau' in p or 'arsnouveau' in p for p in jar_list), REGISTRY)
    return {
        'stage': 'pinned_drygmy_fabricated_loot_context_as_custody_comparator',
        'date_asia_shanghai': '2026-12-03',
        'fixed_mod_evidence': fixed_source(),
        'native_dynasty_version_comparison': {'archive': vanilla, 'source': sources,
                                              'private_jar_inventory': binding(REGISTRY),
                                              'ars_nouveau_in_private_jar_list': False},
        'prior_legacy_review_of_the_same_tile': previous_review(),
        'mechanism': [
            'The collection goal selects an entity from the substrate tile cache and advances '
            'a shared progress counter after a channel. A navigation failure can transition into '
            'channeling. The selected UUID is not stored as a later loot entitlement.',
            'The tile refreshes nearby world actors and reconstructed Mob Jar actors, omits players '
            'and Drygmies, and calculates extra roll budget from unique types plus bounded quantity. '
            'At generation it iterates the then cached participants, checks a blacklist and builds '
            'an entity table context with a fake player as damage source and last damage player; '
            'this path does not invoke their death routine. A jar actor can be an NBT reconstruction '
            'held by the block entity rather than an admitted world actor.',
            'It pools table results and samples copies of those stacks, with replacement. The '
            'attempted whole stack count is added before sending the stack to adjacent item handlers. '
            'The helper returns any remainder, which the tile ignores. A full or absent inventory '
            'does not stop the cycle reset, and one copied stack can overshoot the nominal number '
            'of items. No native loose drop identity or slot-commit receipt is supplied by this call.',
        ],
        'formal_baseline_closest_matches': {key: rows[key] for key in COMPARATORS},
        'deduplication_and_limits': [
            'The previous migration review already covers this tile as a progress/mana persistence '
            'owner. Reuse its file pin and do not credit the refill or progress cycle a second time.',
            'EA-0048, EA-0057 and EA-0065 begin with real damage or death and an actual actor relationship. '
            'EA-0026, EA-0027 and EA-0050 are live resource methods with separate feeding, harvesting '
            'or exchange inputs. The reviewed point here is explicit last-damage-player context '
            'fabrication over intact actors before a combined table evaluation and output attempts.',
            'The mod uses NeoForge APIs from its own fixed snapshot. Minecraft 1.20.1 source confirms '
            'only the comparison: the condition tests presence of LAST_DAMAGE_PLAYER. The source '
            'does not establish observed results for a future pack, or a player slot/custody receipt.',
        ],
        'minimum_crosscheck': 'Read DrygmyTile lines 161–200, BlockUtil lines 152–171 and ANFakePlayer '
                              'lines 39–62. A YAML/JSON loot condition or related item ID cannot establish '
                              'a real player kill or same original ItemEntity pickup.',
        'formal_or_native_credit_added': 0, 'independent_ecology_review': 'pending',
        'game_or_java_started': False,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--verify', action='store_true')
    args = parser.parse_args()
    rendered = json.dumps(build(), indent=2, ensure_ascii=False) + '\n'
    if args.verify:
        checked(OUTPUT.read_text() == rendered, OUTPUT)
    else:
        with OUTPUT.open('x', encoding='utf-8') as stream:
            stream.write(rendered)
    print(OUTPUT.relative_to(ROOT))


if __name__ == '__main__':
    main()
