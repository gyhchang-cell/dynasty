"""Review the fixed faction-capture handoff from village control to resident replacement."""

import argparse
from hashlib import sha1
import json

from general_ecology_gap_audit_20261129 import AUDIT, ROOT, binding, checked, ranges
from general_fixed_ecology_references_20261129 import LEDGER
from general_oil_historical_field_join_20261129 import record
from general_oil_player_stat_continuity_20261203 import load


OUTPUT = AUDIT / 'general-ecology-vampirism-control-transition-resident-custody-candidate-20261203.json'
BASE = ROOT / 'tools/cod4/legacy-migration-acceptance/.work/sources/TeamLapen__Vampirism'
BASE_REV = '83c220f47cd030eed4c779c90f5786b261075869'
LEGACY = AUDIT.parent / 'legacy-migration-acceptance/reviewed.jsonl'
OLD_REVIEW = '6281f3f6b0899a35aa64'
COMPARATORS = ('EA-0003', 'EA-0009', 'EA-0020', 'EA-0031', 'EA-0032', 'EA-0046', 'EA-0057')


def fixed_source():
    origin, tree = (BASE / f'{name}.json' for name in ('source', 'tree'))
    meta = load(origin)
    lock = load(tree)
    checked(meta['repo'] == 'TeamLapen/Vampirism' and meta['sha'] == lock['sha'] == BASE_REV
            and lock['truncated'] is False, origin)
    blobs = {entry['path']: entry for entry in lock['tree'] if entry['type'] == 'blob'}
    sources = {}
    for project, relative, spans in (
        ('faction', 'common/world/blockentity/TotemBlockEntity.java',
         [(279, 280), (374, 378), (473, 501), (808, 839), (924, 937), (971, 983), (1022, 1054)]),
        ('faction', 'common/event/FactionEventFactory.java', [(33, 43), (74, 76)]),
        ('faction', 'common/util/SpawnUtil.java', [(19, 26), (28, 72)]),
        ('faction-api', 'api/event/FactionVillageEvent.java', [(62, 103), (338, 373)]),
        ('vampirism', 'common/world/VillageEventHandler.java', [(72, 94), (98, 150), (187, 204)]),
    ):
        package = 'vampirism' if project == 'vampirism' else 'faction'
        name = f'projects/{project}/src/main/java/de/teamlapen/{package}/{relative}'
        path = BASE / name
        raw = path.read_bytes()
        blob = sha1(f'blob {len(raw)}\0'.encode() + raw).hexdigest()
        expected = blobs[name]
        checked(blob == expected['sha'] and len(raw) == expected['size']
                and spans[-1][1] <= len(raw.splitlines()), path)
        sources[relative] = {'file': binding(path), 'git_blob': blob, 'ranges': ranges(raw, spans)}
    return {'source': binding(origin), 'source_tree': binding(tree), 'revision': BASE_REV, 'members': sources}


def earlier_migration():
    pos = 0
    with LEGACY.open('rb') as stream:
        for n, line in enumerate(stream, 1):
            off = pos
            pos += len(line)
            if OLD_REVIEW.encode() not in line:
                continue
            row = json.loads(line)
            if row['candidate_id'] != OLD_REVIEW:
                continue
            checked(row['status'] == 'accepted' and
                    row['family'] == 'vampirism-village-earned-faction-and-inflight-capture-phase-recovery', row)
            return {'file': str(LEGACY.relative_to(ROOT)), 'raw': record(n, off, line), 'family': row['family'],
                    'reviewed_boundary': row['preservation']}
    raise ValueError(OLD_REVIEW)


def build():
    ledger = load(LEDGER)
    rows = {r['id']: r['semantic_key'] for r in ledger['accepted']}
    checked(len(rows) == ledger['independently_accepted'] and len(rows) >= 97, LEDGER)
    return {
        'stage': 'fixed_faction_transition_resident_replacement_and_discard_boundaries',
        'date_asia_shanghai': '2026-12-03',
        'fixed_vampirism_source': fixed_source(), 'previous_migration_owner': earlier_migration(),
        'nearest_formal_comparators_at_97': {key: rows[key] for key in COMPARATORS},
        'phase_sensitive_policy': [
            'A totem builds a village region from POIs and optionally merges a real village start '
            'box. Capture completion first queries the live residents in that area. A pre-event can '
            'disable resident conversion while the rest of the capture completion still proceeds.',
            'The finishing event uses an action map keyed by the actual old entity. An explicit '
            'KILL request overwrites REPLACE; later REPLACE cannot overwrite KILL. Handlers can '
            'also change blood status, infection targets and trainer state while the capture is being resolved.',
            'The owner is set to the capturing faction and capture state cleared before execution '
            'of the action map. A KILL action directly discards. REPLACE asks the new controller '
            'for a new villager; null skips that old actor. If returned, it restores old state, '
            'assigns a new UUID, posts a conversion notification, removes the old entity and '
            'requests addition of the new one without checking the returned admission boolean.',
            'The new-villager factory has an EVENT or CONVERSION reason depending on whether it '
            'is filling a vacancy or replacing an actor. The vampire handler explicitly supplies '
            'a chosen replacement type. The hunter cure branch only applies the poison effect to '
            'a local variable, without explicitly setting that branch as the event output.',
            'During later non-capture operation, the controlling faction can replenish residents '
            'below a count bounded by HOME POIs, and chooses defenders through faction components '
            'and a distinct guard quota. This can populate a site after capture without a native weighted biome draw.',
        ],
        'dedup_and_reuse_limit': [
            'EA-0031 describes ordinary local replenishment and EA-0032 the threat and finite wave. '
            'These remain comparison context. The isolated scope here is ownership transition, '
            'precedence over actions on specific existing actors, and replacement or cancellation.',
            'EA-0020 also precommits removal before a conversion admission, but exposure changes one '
            'species directly. EA-0046 rewrites a selected living actor via an independent service. '
            'The totem can change local control even when its entire conversion map is suppressed.',
            'A previous migration review already owns persistent faction and in-flight phase state. '
            'Include it as prior work, with no new credit for the serialization or patrol stages. '
            'At most one candidate for the live population custody handoff, pending independent review.',
        ],
        'minimum_review_route': 'TotemBlockEntity lines 808–831 and 1022–1035, FactionVillageEvent '
                                'lines 338–373, SpawnUtil lines 21–25, and the event listener.',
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
