"""Scope the MineColonies tavern arrival scheduler against prior paid recruitment credit."""

import argparse
from hashlib import sha1
import json

from general_ecology_gap_audit_20261129 import AUDIT, ROOT, binding, checked, ranges
from general_ecology_minecolonies_raid_anchor_candidate_20261203 import BASE, REVISION
from general_fixed_ecology_references_20261129 import LEDGER
from general_oil_player_stat_continuity_20261203 import load


OUTPUT = AUDIT / 'general-ecology-minecolonies-tavern-record-before-arrival-candidate-20261203.json'
LEGACY = AUDIT.parent / 'legacy-migration-acceptance/reviewed.jsonl'
OLD_ID = 'a735099a2a989da1dd0d'
TAVERN = 'core/colony/buildings/modules/TavernBuildingModule.java'


def source_binding():
    metadata = BASE / 'additional-source.json'
    commit = BASE / 'official-commit.json'
    tree = BASE / 'official-tree.json'
    meta, revision, index = (load(path) for path in (metadata, commit, tree))
    checked(meta['repo'] == 'ldtteam/minecolonies' and meta['sha'] == revision['sha'] == REVISION
            and meta['git_tree'] == revision['commit']['tree']['sha'] == index['sha']
            and not index['truncated'] and binding(commit)['sha256'] == meta['commit_metadata_sha256']
            and binding(tree)['sha256'] == meta['tree_metadata_sha256'], metadata)
    by_path = {row['path']: row for row in index['tree'] if row['type'] == 'blob'}
    members = {
        TAVERN: [(148, 168), (179, 242), (244, 273), (306, 313), (403, 417)],
        'core/colony/Colony.java': [(398, 413), (481, 497), (760, 776)],
        'core/colony/buildings/AbstractBuilding.java': [(733, 739)],
        'core/colony/managers/VisitorManager.java': [(73, 124), (127, 168), (238, 312), (327, 336)],
        'core/colony/VisitorData.java': [(119, 146)],
        'core/colony/managers/CitizenManager.java': [(502, 512), (528, 537)],
        'core/datalistener/RecruitmentItemsListener.java': [(93, 119)],
        'api/util/EntityUtils.java': [(175, 192), (203, 216)],
        'api/util/WorldUtil.java': [(113, 116), (126, 145)],
        'core/entity/visitor/VisitorCitizen.java': [(535, 582)],
        'core/colony/interactionhandling/RecruitmentInteraction.java': [(152, 212)],
    }
    sources = {}
    for name, span in members.items():
        key = f'src/main/java/com/minecolonies/{name}'
        path = BASE / key
        raw = path.read_bytes()
        oid = sha1(f'blob {len(raw)}\0'.encode() + raw).hexdigest()
        checked(by_path[key]['sha'] == oid and by_path[key]['size'] == len(raw)
                and max(end for _, end in span) <= len(raw.splitlines()), key)
        sources[name] = {'file': binding(path), 'tree_git_blob': oid, 'ranges': ranges(raw, span)}
    return {'commit': binding(commit), 'tree': binding(tree), 'retained_provenance': binding(metadata),
            'pinned_revision': REVISION, 'sources': sources}


def old_scope():
    with LEGACY.open('rb') as stream:
        line, raw = next((i, raw) for i, raw in enumerate(stream, 1) if OLD_ID.encode() in raw)
    data = json.loads(raw)
    evidence = data['evidence']
    checked(data['candidate_id'] == OLD_ID and data['status'] == 'accepted' and data['credit'] == 1
            and len(evidence) == 38 and all(not row['path'].endswith(TAVERN) for row in evidence), data['trigger'])
    return {'line': line, 'readback': ranges(raw, [(1, 1)]),
            'existing_candidate_id': OLD_ID, 'previously_read_ranges': [
                {'file': row['path'], 'bounds': [row['start_line'], row['end_line']], 'method': row['method']}
                for row in evidence
            ]}


def build():
    accepted = load(LEDGER)
    keys = {entry['id']: entry['semantic_key'] for entry in accepted['accepted']}
    checked(accepted['independently_accepted'] == len(keys) and len(keys) >= 97, LEDGER)
    comparators = ('EA-0007', 'EA-0009', 'EA-0026', 'EA-0031', 'EA-0032', 'EA-0093')
    return {
        'stage': 'fixed_candidate_tavern_capacity_recovery_under_pre_admission_reservation',
        'fixed_source': source_binding(), 'review_scope': {
            'formal_baseline': 97, 'through': 'EA-0098',
            'closest_formal_keys': {id: keys[id] for id in comparators},
            'minecolonies_legacy_prefix_binding': old_scope(),
        },
        'verified_flow': [
            'The ACTIVE slow colony pass updates existing visitor profiles before its building '
            'tick. The tavern keeps a local visitor-ID list, drops rows whose central ID is absent, '
            'subtracts 500 from a positive delay, and schedules only for level > 0, local ID '
            'count < 3 times tavern level and delay <= 0.',
            'The code may create a negative visitor ID and reserve its tavern slot before an '
            'entity has been admitted. The initial origin order is one selected tagged gatehouse '
            'position or its block center, then tavern, then the manager-appended town hall. '
            'The manager requires a town hall and an entity-ticking seed, and tries for two body '
            'blocks plus a neighboring valid pocket, with walkable support one or two blocks below.',
            'After addFreshEntity the manager only registers against the profile if the entity '
            'reports itself added. An unavailable site, null factory or unadmitted entity leaves '
            'a returned profile. The tavern still increments NEW_VISITORS and keeps that ID if it '
            'reaches those statements. The slow caller recomputes the cooldown on normal return, '
            'even when its spawn attempt returned no new profile.',
            'Saved colony load reads global visitor data before the buildings read their local ID '
            'lists. The tavern restores only IDs resolved by the visitor manager plus the saved '
            'delay. The next visitor-manager pass can recover a profile at an eligible saved '
            'last position (both X and Z nonzero), home or town hall under the profile UUID. '
            'Repeated read of an existing tavern object does not clear the local list in this method.',
            'The quote lookup reads a selected rarity list directly. Missing or empty data can '
            'throw before a profile exists, so a later cooldown write is not unconditional on exception. '
            'The visit-death delay is guarded by a tavern-module type test on the reported home. '
            'Both are boundaries in the same implementation, with no separate credit.',
        ],
        'duplicate_boundary_and_use': [
            'The legacy receipt already covers the visitor quote, paid replacement and profile '
            'UUID plus recovery helper. Those mechanisms are supporting context only. The new '
            'proposal is the tavern producer: a saved local capacity reservation and scheduling '
            'credit can survive zero accepted entity arrivals and can be retried by the existing '
            'visitor profile process. Legacy accepted evidence does not include the tavern producer.',
            'EA-0031 uses home or structure habitat density and an existing timer. EA-0093 '
            'uses persistent escalating attempt chance and player/meeting position. The useful '
            'difference is a producer with a separately serialized list of absent-or-live '
            'logical visitor identities that itself controls whether to attempt an arrival.',
            'For Dynasty distinguish attracted actor, weighted native draw, and later entity '
            'admission when reading a Refugee interaction or Swindler encounter. A pending ID '
            'or a visit statistic is insufficient by itself. For private future evidence record '
            'phase, source, entity instance UUID and same-world successor observation together.',
        ],
        'review_disposition': 'One candidate at most. Independently compare against the old accepted '
                              'scope and EA-0031; merge as support if the reviewer finds equivalence.',
        'native_or_formal_credit_added': 0, 'game_or_java_started': False,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--verify', action='store_true')
    args = parser.parse_args()
    text = json.dumps(build(), indent=2, ensure_ascii=False) + '\n'
    if args.verify:
        checked(OUTPUT.read_text() == text, OUTPUT)
    else:
        with OUTPUT.open('x', encoding='utf-8') as stream:
            stream.write(text)
    print(OUTPUT.relative_to(ROOT))


if __name__ == '__main__':
    main()
