"""Read saved FTB team progress from the private COD4 QA worlds without loading a world."""
from argparse import ArgumentParser
from collections import Counter, deque
from hashlib import sha256
import json
from pathlib import Path
import re
import subprocess

ROOT = Path(__file__).resolve().parents[2]
BOOK = 'docs/quests-remaster/book.json'
QA = ROOT / 'build/cod4-audit-20261022'
FTB_ID = re.compile(r'\bid: "([0-9a-fA-F]{16})"')
LONG_VALUE = re.compile(r'\t\t([\da-fA-F]{16}): (\d+)L')


def pages(book):
    result = {}
    for chapter in book:
        for quest in chapter['quests']:
            if quest['id'] in result:
                raise ValueError(f"Duplicate quest ID {quest['id']}")
            result[quest['id']] = quest
    return result


def requires_all(quest):
    return (not quest.get('min_required_dependencies', 0)
            and quest.get('dependency_requirement', 'all_completed') == 'all_completed')


def previous_required_route(book, previous, entrance):
    queue = deque([[parent] for parent in previous['deps']])
    visited = {previous['id']}
    while queue:
        path = queue.popleft()
        key = path[-1]
        if key in visited:
            continue
        visited.add(key)
        if key == entrance:
            return path
        if requires_all(book[key]):
            queue.extend(path + [parent] for parent in book[key]['deps'])
    raise ValueError(f"{entrance} was not a mandatory prerequisite of {previous['id']}")


def compare_books(before, after):
    if before.keys() != after.keys():
        raise ValueError('Quest identities changed')
    changes = {}
    for key, current in after.items():
        previous = before[key]
        if any(previous[k] != current[k] for k in ('tasks', 'rewards')):
            raise ValueError(f'Saved detector or reward differs for {key}')
        if previous['deps'] == current['deps']:
            continue
        if not (requires_all(current) and requires_all(previous)):
            raise ValueError(f'Review dependency mode for {key}')
        if current['rewards'] != '[]':
            raise ValueError(f'Review reward eligibility on widened route {key}')
        if not current['deps']:
            # Only the optional practice pages may gain direct access. A saved
            # rewarded route must not become reachable through these helpers.
            if (current.get('journey_operation') != 'target_material'
                    or previous.get('journey_operation') != 'target_material'
                    or any(key in q['deps'] for q in after.values())):
                raise ValueError(f'Review newly ungated quest {key}')
            changes[key] = {'removed_prerequisites': previous['deps']}
            continue
        routes = [previous_required_route(before, previous, entrance) for entrance in current['deps']]
        changes[key] = routes[0] if len(routes) == 1 else dict(zip(current['deps'], routes))
    return changes


def saved_longs(text, field):
    if f'\n\t{field}: {{ }}\n' in text:
        return {}
    match = re.search(r'^\t' + field + r': \{\n(.*?)^\t\}$', text, re.M | re.S)
    if not match:
        raise ValueError(f'Cannot read saved {field}')
    result = {}
    for line in match[1].splitlines():
        item = LONG_VALUE.fullmatch(line)
        if not item or item[1].lower() in result:
            raise ValueError(f'Unexpected row in saved {field}')
        result[item[1].lower()] = int(item[2])
    return result


def read_archive(before_revision):
    before_bytes = subprocess.check_output(['git', 'show', f'{before_revision}:{BOOK}'], cwd=ROOT)
    current_bytes = (ROOT / BOOK).read_bytes()
    before, after = pages(json.loads(before_bytes)), pages(json.loads(current_bytes))
    changes = compare_books(before, after)
    counts = {key: Counter() for key in changes}
    detector_ids = {k: {x.lower() for x in FTB_ID.findall(after[k]['tasks'])} for k in changes}
    if any(len(ids) != 1 for ids in detector_ids.values()):
        raise ValueError('Expected one saved task ID per changed page')
    files = sorted(QA.glob('**/ftbquests/????????-????-????-????-????????????.snbt'))
    if not files:
        raise ValueError('Archived FTB team files missing')
    seen = set()
    hashes = sha256()
    claims = 0
    for path in files:
        if path.is_symlink() or not path.resolve().is_relative_to(QA.resolve()):
            raise ValueError(f'Unexpected archived file location: {path}')
        data = path.read_bytes()
        digest = sha256(data).hexdigest()
        hashes.update(f'{path.relative_to(QA)}\t{digest}\n'.encode())
        if digest in seen:
            continue
        seen.add(digest)
        text = data.decode()
        if '\n\tversion: 1\n' not in text:
            raise ValueError(f'Unexpected FTB format in {path}')
        completed = saved_longs(text, 'completed')
        progress = saved_longs(text, 'task_progress')
        if '\n\tclaimed_rewards: { }\n' not in text:
            claims += 1
        for key, ids in detector_ids.items():
            if completed.get(key, 0) > 0:
                counts[key]['saved_completion'] += 1
            if any(progress.get(task, 0) > 0 for task in ids):
                counts[key]['positive_detector_progress'] += 1
    return dict(
        baseline=before_revision, current_book_sha256=sha256(current_bytes).hexdigest(),
        quests_with_unchanged_objectives_and_rewards=len(after),
        previous_required_paths_to_new_entrances=changes,
        archive_directory=str(QA.relative_to(ROOT)), archive_files=len(files),
        distinct_file_contents=len(seen), sorted_path_and_content_digest=hashes.hexdigest(),
        archive_counts_after_content_deduplication=counts, nonempty_claim_sections=claims,
        scope='Saved-ID lookup only. A saved completion may have been set as a prerequisite by QA. '
              'Distinct file contents are not independent players. No save writes, live unlock or reward delivery.',
    )


if __name__ == '__main__':
    parser = ArgumentParser(description=__doc__)
    parser.add_argument('--before', required=True, help='Prior local main commit containing the book')
    args = parser.parse_args()
    print(json.dumps(read_archive(args.before), ensure_ascii=False, indent=2))
