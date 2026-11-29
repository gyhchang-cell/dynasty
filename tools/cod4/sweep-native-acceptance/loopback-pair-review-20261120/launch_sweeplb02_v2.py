"""Read-only revised sweep plan. Native execution is blocked before any claim."""

import argparse
import hashlib
import json
from pathlib import Path
import sys


HERE = Path(__file__).resolve().parent
PROJECT = HERE.parents[3]
LEGACY = PROJECT / 'tools/cod4/legacy-native-acceptance'
RUN = 'sweeplb02'
PINS = {
    HERE / 'launch_sweeplb02.py': '1766463486c54d5519f3374e070b6a44f7abd596a0623e9092f709f926171eeb',
    HERE / 'sweeplb02_supervision_v2.py': '99e19c9392768ed1ea67f759196c273ff3dc63095ed9cafbda56422ae5336ff5',
    HERE / 'verify_connection_evidence.py': '340f8e7b1827c5812cf5b29609822399a3b2a1eee64f51916674b6c0c5d003bc',
    LEGACY / 'current_world_read02.py': '0efcfedb3f92f93452dc87647af926b3cf62b67b29aaa060f59ef500274a5943',
    LEGACY / 'current_world_read02_watchdog.py': '144a1575042b14709b3580f51d577cc5e7583c48fbe0ed60fffd957832a4b5aa',
}
SANDBOX = Path('/usr/bin/sandbox-exec')
BLOCKERS = (
    'Prepared Java and the driver use absolute paths. The read02 path sandbox admits a renamed substitute.',
    'No separately verified host and peer policy confines native traffic to the dynamic loopback endpoint.',
    'The pinned driver does not bind connections.json to owned PIDs, both process sessions and the listener port.',
)


def pinned(path):
    if path.resolve(strict=True) != path or not path.is_file():
        raise ValueError(f'Canonical source required: {path}')
    raw = path.read_bytes()
    if hashlib.sha256(raw).hexdigest() != PINS[path]:
        raise ValueError(f'Pinned source changed: {path}')
    namespace = {'__name__': '_sweep_review_dependency', '__file__': str(path)}
    exec(compile(raw, str(path), 'exec'), namespace)
    return namespace


def planned_snapshot():
    base = pinned(HERE / 'launch_sweeplb02.py')
    guard = pinned(HERE / 'sweeplb02_supervision_v2.py')
    pinned(HERE / 'verify_connection_evidence.py')
    read02 = pinned(LEGACY / 'current_world_read02.py')
    dirfd = pinned(LEGACY / 'current_world_read02_watchdog.py')
    root = base['run_root'](RUN)
    ids = guard['directory_ids'](root)
    with guard['directories'](root, ids, dirfd['open_bound_directory']):
        legacy = base['load_pinned'](PROJECT / base['TOOLS'] / 'launch_pair.py', base['LEGACY_SHA'])
        prepared = base['snapshot'](root, legacy)
        guard['assert_named_directories'](root, ids, dirfd['open_bound_directory'])
    digest = lambda data: hashlib.sha256(data).hexdigest()
    policies = {}
    for role in guard['ROLES']:
        # Reference-only text. A pathname allowlist cannot anchor Java's I/O.
        policy = read02['file_policy'](
            writable=[root / role, root / 'bridge', root / f'{role}-evidence', root / f'{role}-native-scratch'],
            readable_dirs=[legacy['JHOME'], legacy['MC'] / 'libraries',
                           Path(prepared['argv'][role][prepared['argv'][role].index('--assetsDir') + 1]),
                           Path('/System'), Path('/usr/lib'), Path('/usr/share'), Path('/private/etc')],
            readable_files=[root / 'sweep-driver-private.json', SANDBOX, Path('/dev/null'), Path('/dev/urandom')],
        )
        policies[role] = digest(policy.encode())
    return {
        'schema': 'sweep-loopback-descriptor-review-v2', 'run': RUN,
        'status': 'READ_ONLY_NATIVE_EXECUTION_BLOCKED',
        'v1_snapshot_sha256': base['snapshot_digest'](prepared),
        'prepared_inputs_sha256': prepared['prepared_inputs_sha256'],
        'directory_ids': ids,
        'reference_only_path_policy_sha256': policies,
        'sandbox_exec_sha256': digest(SANDBOX.read_bytes()),
        'pinned_sources_sha256': {str(path.relative_to(PROJECT)): sha for path, sha in PINS.items()},
        'blockers': BLOCKERS, 'game_started': False, 'gameplay_acceptance': False,
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('run', choices=(RUN,))
    parser.add_argument('--mode', choices=('check', 'plan', 'run'), default='check')
    args = parser.parse_args(argv)
    if args.mode == 'run':
        print('REFUSED BEFORE CLAIM: ' + ' '.join(BLOCKERS), file=sys.stderr)
        return 2
    try:
        plan = planned_snapshot()
    except (OSError, ValueError, KeyError, IndexError, TypeError) as error:
        print(f'REFUSED: {error}', file=sys.stderr)
        return 2
    if args.mode == 'check':
        plan = {key: plan[key] for key in ('status', 'run', 'prepared_inputs_sha256', 'blockers', 'game_started')}
    print(json.dumps(plan, indent=2))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
