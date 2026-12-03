"""Bind the MineColonies directional raid site and environmental event selection."""

import argparse
from hashlib import sha1
import json

from general_ecology_gap_audit_20261129 import AUDIT, ROOT, binding, checked, ranges
from general_fixed_ecology_references_20261129 import LEDGER
from general_oil_player_stat_continuity_20261203 import load


OUTPUT = AUDIT / 'general-ecology-minecolonies-raid-anchor-and-water-routing-candidate-20261203.json'
BASE = ROOT / 'tools/cod4/legacy-migration-acceptance/.work/sources/ldtteam__minecolonies'
REVISION = '61292848b81ee4a7a33443beb52aabdc446355b8'
COMPARATORS = ('EA-0002', 'EA-0003', 'EA-0007', 'EA-0009', 'EA-0032', 'EA-0034', 'EA-0059')


def fixed_source():
    origin = BASE / 'additional-source.json'
    commit = BASE / 'official-commit.json'
    tree = BASE / 'official-tree.json'
    meta, c, t = load(origin), load(commit), load(tree)
    checked(meta['repo'] == 'ldtteam/minecolonies' and meta['sha'] == c['sha'] == REVISION
            and meta['git_tree'] == c['commit']['tree']['sha'] == t['sha']
            and not t['truncated'] and binding(commit)['sha256'] == meta['commit_metadata_sha256']
            and binding(tree)['sha256'] == meta['tree_metadata_sha256'], origin)
    tree_files = {entry['path']: entry for entry in t['tree'] if entry['type'] == 'blob'}
    read = {}
    for name, spans in {
        'api/util/BlockPosUtil.java': [(60, 73), (416, 429), (723, 759), (1035, 1058), (1060, 1122)],
        'api/util/WorldUtil.java': [(113, 128), (138, 145)],
        'core/colony/events/raid/RaidManager.java': [(86, 86), (288, 325), (336, 359), (363, 392),
                                                  (438, 475), (484, 565), (578, 624), (634, 681)],
        'core/colony/events/raid/HordeRaidEvent.java': [(233, 259), (323, 355)],
        'core/colony/events/raid/pirateEvent/DrownedPirateRaidEvent.java': [(47, 47), (71, 109)],
        'core/colony/events/raid/pirateEvent/ShipBasedRaiderUtils.java': [(128, 142), (165, 193), (312, 345)],
        'core/colony/managers/EventManager.java': [(68, 77), (184, 205)],
    }.items():
        rel = 'src/main/java/com/minecolonies/' + name
        path = BASE / rel
        raw = path.read_bytes()
        blob = sha1(f'blob {len(raw)}\0'.encode() + raw).hexdigest()
        indexed = tree_files[rel]
        checked(indexed['sha'] == blob and indexed['size'] == len(raw)
                and all(end <= len(raw.splitlines()) for _, end in spans), path)
        read[name] = {'file': binding(path), 'git_blob_sha1': blob, 'ranges': ranges(raw, spans)}
    return {'revision': REVISION, 'retained_provenance': binding(origin),
            'retained_commit': binding(commit), 'retained_tree': binding(tree), 'verified_blobs': read}


def build():
    ledger = load(LEDGER)
    accepted = {entry['id']: entry['semantic_key'] for entry in ledger['accepted']}
    checked(len(accepted) == ledger['independently_accepted'] and len(accepted) >= 97, LEDGER)
    scoped_baseline = {
        'formal_count_at_research_base': 97,
        'through_entry': 'EA-0098',
        'closest_semantic_keys_from_the_initial_97': {key: accepted[key] for key in COMPARATORS},
    }
    return {
        'stage': 'pinned_candidate_minecolonies_loaded_building_direction_to_event_habitat',
        'date_asia_shanghai': '2026-12-03',
        'fixed_mod': fixed_source(), 'existing_accepted_semantics': scoped_baseline,
        'bounded_policy': [
            'Average positions of buildings with entity ticking. Select a random direction from '
            'that centroid and start the coarse ray from the building closest to the distant direction point. '
            'Each approximately three-chunk step checks the current and next chunk. An unticked '
            'next step stops the ray, keeping any accepted earlier position.',
            'Check the coarse position against other colony ownership and a minimum X+Z '
            'distance from built structures. A level-zero building is exempt. Building role '
            'changes the level multiplier: guard tower 7, living module 4, town hall 8, other 2. '
            'For a level-two guard tower, distance 48 is denied and 49 is not denied by this gate.',
            'Refine the coarse seed through getFloor and an ordered vertical/horizontal predicate '
            'search for solid or liquid with two air cells above. If no such floor is found, '
            'the policy can retain an original seed of literal water, or use the configured two-air '
            'fallback for sky raiders. Which point entered the ray and which reached use are separate observations.',
            'The event dispatcher then checks actual water at the chosen point and below, with '
            'water above or the inclusive <=20 roll on the fallback. The drowned variant can follow '
            'the liquid column upwards before its separate rotating ship-fit/depth test. The test '
            'checks the bounding footprint at 0.85 and a column of liquid for depth 13.',
            'Record the schedule in raid history before the event starts. A land horde can take '
            'a completed path endpoint and rechecks a loaded approach before spawning. The drowned '
            'ship can recheck a different endpoint and can cancel if ship placement fails.',
        ],
        'deduplication': [
            'EA-0032 selects an eligible village threat window and debits finite wave attempts. '
            'The scoped mechanism is the site-selection route from active colony buildings and '
            'role-specific horizontal exclusion to a terrain-refined event, ahead of actual members.',
            'EA-0002 constrains an isolated seeded habitat attempt and records give-up. EA-0034 '
            'selects a patrol near a player and drifts its members. EA-0003 starts from existing '
            'structure boundaries. None includes the active-building centroid and ownership-gated ray.',
            'EA-0007 conjoins habitats for a native entry. EA-0009 derives a local home from a '
            'structure firepit. EA-0059 starts from player warning state. The raid caller and '
            'coarse versus refined block coordinates are distinct observations here.',
            'Retain at most one proposal. The sea, sky and land routes and the delayed endpoint '
            'change are review boundaries within that one mechanism.',
        ],
        'application_to_dynasty': 'At a historical water-positive coordinate, record the effective species '
                                  'choice and final candidate XYZ before attributing rejection to the original '
                                  'proposal. MineColonies event scheduling is neither a Dynasty weighted '
                                  'biome draw nor proof of a Dynasty creature birth.',
        'native_or_formal_credit_added': 0, 'independent_review': 'pending',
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
