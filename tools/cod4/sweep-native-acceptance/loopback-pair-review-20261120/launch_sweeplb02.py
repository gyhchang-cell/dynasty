"""Read-only by default. Run the exact reviewed private pair at most once."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import stat
import sys


PROJECT = Path('/Users/a15356015027/Desktop/dynasty')
TOOLS = Path('tools/cod4/sweep-native-acceptance')
DOCS = Path('docs/cod4/audit-20261022/sweep-native-acceptance')
RUN = 'sweeplb02'
RUN_PATH = Path('build/cod4-sweep-loopback-pair-20261120') / RUN
ROLES = ('host', 'peer')
PREPARED_SHA = '9d59bd9d2dc64201e495a5e581c953c31eda04ef145c860b985729902110a0df'
LEGACY_SHA = '800c27cd8005faed73fb790bc49b7165f90f7906e66c309421c2e926c14ba64e'
WATCHDOG_SHA = '189ae3d37becfe76964379d4fbdcaec2211fdce47ae42f34ca88610b490c221e'
SELF = Path(__file__).resolve()
SELF_SHA = hashlib.sha256(SELF.read_bytes()).hexdigest()
READY = 'reviewed-loopback-launch-ready.json'
STARTED = 'execution-started.json'
READY_STATUS = 'READY_FOR_ONE_BOUNDED_SWEEP_LOOPBACK_RUN'
REVIEW_STATUS = 'INDEPENDENT_LOOPBACK_LAUNCH_REVIEW_ACCEPTED'
BUDGETS = dict(startup_seconds=240, absolute_seconds=900, save_seconds=60,
               term_seconds=15, poll_seconds=.25)
PUBLIC_ASSETS = Path('/Users/a15356015027/Public/.minecraft/assets')


def require(ok, message):
    if not ok:
        raise ValueError(message)


def directory(path, *, owned=False):
    info = path.lstat()
    require(path.is_absolute() and path.resolve(strict=True) == path
            and stat.S_ISDIR(info.st_mode), f'Canonical directory required: {path}')
    if owned:
        require(info.st_uid == os.geteuid() and not info.st_mode & 0o022,
                f'Private directory owner/permissions changed: {path}')
    return info


def inode_identity(info):
    return info.st_dev, info.st_ino


def file_bytes(path, *, owned=False):
    require(path.is_absolute() and path.resolve(strict=True) == path,
            f'Canonical input file required: {path}')
    require(not path.is_relative_to(PUBLIC_ASSETS), f'Excluded public asset path: {path}')
    with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), 'rb') as stream:
        info = os.fstat(stream.fileno())
        require(stat.S_ISREG(info.st_mode), f'Regular input required: {path}')
        if owned:
            require(info.st_uid == os.geteuid() and info.st_nlink == 1 and not info.st_mode & 0o022,
                    f'Private file owner/link/permissions changed: {path}')
        return stream.read()


def sha(data):
    return hashlib.sha256(data).hexdigest()


def object_from(data):
    def unique(pairs):
        result = dict(pairs)
        require(len(result) == len(pairs), 'Duplicate JSON keys')
        return result

    result = json.loads(data, object_pairs_hook=unique)
    require(isinstance(result, dict), 'Expected JSON object')
    return result


def bound_file(path, expected, *, owned=False):
    data = file_bytes(path, owned=owned)
    require(sha(data) == expected, f'Input SHA-256 mismatch: {path}')
    return data


def payload(record):
    relative = Path(record['path'])
    require(not relative.is_absolute() and '..' not in relative.parts, 'Expected project-relative binding')
    data = bound_file(PROJECT / relative, record['sha256'])
    require(len(data) == record['bytes'], f'Bound size mismatch: {relative}')
    return data


def load_pinned(path, digest):
    data = bound_file(path, digest)
    code = {'__name__': '_pinned_sweep_dependency', '__file__': str(path)}
    exec(compile(data, str(path), 'exec'), code)
    return code


def argv_digest(argv):
    return sha((json.dumps(argv, ensure_ascii=False, indent=2) + '\n').encode())


def snapshot_digest(observed):
    return sha(json.dumps(observed, sort_keys=True, separators=(',', ':'), allow_nan=False).encode())


def check_environment(legacy):
    legacy['clean_environment']()
    require(not any(key.startswith(('DYLD_', 'LD_')) for key in os.environ),
            'Library-loader environment override')


def run_root(run):
    require(run == RUN, f'This launcher is bound to {RUN}')
    root = PROJECT / RUN_PATH
    directory(root.parent, owned=True)
    directory(root, owned=True)
    return root


def check_pristine(root):
    expected = {'bridge', 'prepared-inputs.json', 'sweep-driver-private.json'}
    expected.update(role + suffix for role in ROLES for suffix in ('', '-evidence', '-native-scratch'))
    entries = {p.name for p in root.iterdir()}
    require(entries - {READY} == expected, 'Unexpected run entry or already consumed marker')
    directory(root / 'bridge', owned=True)
    require({p.name for p in (root / 'bridge').iterdir()} == {'plan.json'}, 'Bridge must contain only plan.json')
    for role in ROLES:
        for suffix in ('-evidence', '-native-scratch'):
            path = root / (role + suffix)
            directory(path, owned=True)
            require(not any(path.iterdir()), f'Nonempty private output: {path}')


def check_private_trees(root, prep, records, legacy):
    require(isinstance(records, list) and len(records) == prep['role_files_total'], 'Wrong inode receipt size')
    recorded = {(row['role'], row['path']): row for row in records}
    require(len(recorded) == len(records), 'Duplicate prepared file identity')
    all_inodes = set()
    seen = set()
    for role in ROLES:
        base = root / role
        directory(base, owned=True)
        expected = prep['private_complete_role_files_sha256'][role]
        expected_dirs = {str(parent) for name in expected for parent in Path(name).parents} - {'.'}
        observed_dirs = set()
        for path in base.rglob('*'):
            name = path.relative_to(base).as_posix()
            info = path.lstat()
            if stat.S_ISDIR(info.st_mode):
                directory(path, owned=True)
                observed_dirs.add(name)
                continue
            require(stat.S_ISREG(info.st_mode) and info.st_uid == os.geteuid()
                    and not info.st_mode & 0o022 and info.st_nlink == 1, f'Nonprivate role file: {path}')
            key = (role, name)
            require(key in recorded and name in expected, f'Extra private file: {path}')
            row = recorded[key]
            inode = inode_identity(info)
            require(inode == (row['device'], row['inode']) and inode not in all_inodes
                    and info.st_size == row['bytes'] and row['links'] == 1, f'Private inode changed: {path}')
            require(legacy['sha'](path) == expected[name] == row['sha256'], f'Private file changed: {path}')
            all_inodes.add(inode)
            seen.add(key)
        require(observed_dirs == expected_dirs, f'Extra or absent directories: {base}')
    require(seen == set(recorded) and len(seen) == sum(
        len(prep['private_complete_role_files_sha256'][role]) for role in ROLES), 'Missing role files')


def check_argv(root, prep, review, plan, legacy):
    for role in ROLES:
        args = prep['argv'][role]
        expected = review['roles'][role]
        require(argv_digest(args) == expected['candidate_argv_sha256'] and len(args) == expected['argc'],
                f'Command differs from reviewed preparation: {role}')
        scratch = str(root / (role + '-native-scratch'))
        require(prep['cwd'][role] == str(root / role) == expected['cwd']
                and prep['native_scratch'][role] == scratch == expected['private_native_scratch'],
                f'Command cwd or scratch mismatch: {role}')
        require(args[0] == str(legacy['JAVA']) and args.count('-XX:-UsePerfData') == 1
                and not any(arg.startswith(('--server', '--port', '@', '-javaagent', '-agentlib', '-agentpath')) for arg in args),
                f'Unsafe executable, endpoint or JVM option: {role}')
        for arg, value in {
            '--gameDir': str(root / role), '--assetsDir': prep['private_asset_input']['root'],
            '--assetIndex': prep['private_asset_input']['index_id'], '--launchTarget': 'forgeclient',
            '--uuid': plan[role + '_uuid'].replace('-', ''), '--accessToken': '0',
        }.items():
            require(args.count(arg) == 1 and args[args.index(arg) + 1] == value, f'Bad {role} {arg}')
        properties = legacy['properties'](root, role) | {
            'java.io.tmpdir': scratch, 'jna.tmpdir': scratch, 'org.lwjgl.system.SharedLibraryExtractPath': scratch,
            'io.netty.native.workdir': scratch, 'apple.awt.UIElement': 'true', 'fml.earlyWindowControl': 'false',
        }
        for name, value in properties.items():
            require([a for a in args if a.startswith(f'-D{name}=')] == [f'-D{name}={value}'],
                    f'Bad {role} property: {name}')
        for flag, key in (('-cp', 'explicit_classpath'), ('-p', 'explicit_modulepath')):
            require(args.count(flag) == 1, f'Duplicate/missing {role} {flag}')
            entries = args[args.index(flag) + 1].split(os.pathsep)
            require(len(entries) == len(set(entries)) and
                    {name: prep['runtime_files_sha256'][name] for name in entries} == expected[key],
                    f'Unbound {role} {flag}')


def check_runtime(prep, review, legacy):
    require(prep['runtime_files_sha256'] == review['runtime_files_without_public_assets']
            and prep['runtime_trees_sha256'] == review['runtime_trees'], 'Runtime binding differs from preparation review')
    manifest = legacy['manifest']
    require(manifest(Path(prep['source_own_world'])) == prep['source_files_sha256'], 'Owned source world changed')
    for name, files in prep['production_source_folders_sha256'].items():
        require(manifest(PROJECT / 'modpack' / name) == files, f'Production input changed: {name}')
    for name, digest in prep['runtime_files_sha256'].items():
        path = Path(name)
        require(not path.is_relative_to(PUBLIC_ASSETS) and legacy['sha'](path) == digest,
                f'Runtime file changed or excluded: {name}')
    for name, files in prep['runtime_trees_sha256'].items():
        path = Path(name)
        require(not path.is_relative_to(PUBLIC_ASSETS) and manifest(path) == files,
                f'Runtime tree changed or excluded: {name}')
    asset = prep['private_asset_input']
    asset_root = PROJECT / asset['root']
    require(asset_root.is_relative_to(PROJECT / 'build') and asset_root != PROJECT / 'build',
            'Expected isolated project asset directory')
    sources = object_from(payload(asset['manifest_receipt']))['files']
    require(manifest(asset_root) == sources == review['read_only_asset_input']['manifest'],
            'Private asset tree changed')
    require(hashlib.sha1(payload(asset['index'])).hexdigest() == asset['index_sha1'],
            'Private asset index changed')


def snapshot(root, legacy):
    root_identity = inode_identity(directory(root, owned=True))
    check_environment(legacy)
    check_pristine(root)
    bound_file(SELF, SELF_SHA)
    bound_file(PROJECT / TOOLS / 'pair_watchdog.py', WATCHDOG_SHA)
    prep = object_from(bound_file(root / 'prepared-inputs.json', PREPARED_SHA, owned=True))
    require(prep['schema'] == 'sweep-loopback-prepared-inputs-v2'
            and prep['status'] == 'PREPARED_ONLY_NOT_REVIEWED_OR_RUNTIME_READY'
            and prep['run'] == RUN and prep['game_started'] is False and prep['runtime_ready'] is False
            and prep['no_hardlinks'] is True and prep['listener_operations'] == 0,
            'Expected pristine v2 prepared inputs')
    review = object_from(payload(prep['v2_snapshot']))
    payload(prep['preparation_source'])
    require(review['virtual_run_root'] == str(root), 'Wrong root in preparation review')
    plan_sha = prep['plan_sha256']
    plan = object_from(bound_file(root / 'bridge/plan.json', plan_sha, owned=True))
    marker = object_from(file_bytes(root / 'sweep-driver-private.json', owned=True))
    require(marker == {'run': RUN, 'plan_sha256': plan_sha}, 'Private root identity changed')
    expected_plan = {'run': RUN, 'private_root': str(root), 'saved_world': 'sweep-world',
                     'bootstrap_existing_world': True}
    for role in ROLES:
        expected_plan.update({role + '_instance': str(root / role), role + '_output': str(root / (role + '-evidence')),
                              role + '_uuid': legacy['identity'](role)})
    expected_plan.update({name + '_sha256': prep['artifact_sha256'][name] for name in ('qa', 'driver', 'production')})
    require(plan == expected_plan, 'Plan differs from prepared role/artifact bindings')
    check_private_trees(root, prep, json.loads(payload(prep['role_file_inode_evidence'])), legacy)
    check_argv(root, prep, review, plan, legacy)
    check_runtime(prep, review, legacy)
    check_pristine(root)
    require(inode_identity(directory(root, owned=True)) == root_identity, 'Private run directory changed')
    return {
        'schema': 'sweep-loopback-launch-inputs-v1', 'run': RUN, 'root': str(root),
        'root_device_inode': root_identity,
        'prepared_inputs_sha256': PREPARED_SHA, 'plan_sha256': plan_sha,
        'preparation_review_sha256': prep['v2_snapshot']['sha256'],
        'role_inode_evidence_sha256': prep['role_file_inode_evidence']['sha256'],
        'launcher_sha256': SELF_SHA, 'legacy_primitives_sha256': LEGACY_SHA,
        'watchdog_sha256': WATCHDOG_SHA, 'argv': prep['argv'],
        'budgets_seconds': BUDGETS, 'gameplay_acceptance': False,
    }


def reviewed(root, observed, ready_bytes):
    value = object_from(ready_bytes)
    reviewer = value['reviewer']
    require(isinstance(reviewer, str) and bool(reviewer.strip()), 'Independent reviewer identity required')
    binding = {'run': RUN, 'one_attempt_only': True, 'reviewer': reviewer,
               'prepared_inputs_sha256': PREPARED_SHA, 'snapshot_sha256': snapshot_digest(observed)}
    require(all(value.get(k) == v for k, v in binding.items())
            and value.get('one_attempt_only') is True and value.get('status') == READY_STATUS,
            'Independent readiness differs from current snapshot')
    relative = Path(value['review_report'])
    require(not relative.is_absolute() and '..' not in relative.parts and relative.is_relative_to(DOCS),
            'Review report must be in sweep evidence directory')
    report = object_from(bound_file(PROJECT / relative, value['review_report_sha256']))
    require(all(report.get(k) == v for k, v in binding.items())
            and report.get('one_attempt_only') is True and report.get('status') == REVIEW_STATUS,
            'Independent report does not accept this exact one-attempt snapshot')
    require(file_bytes(root / READY, owned=True) == ready_bytes, 'Readiness changed during validation')
    return sha(ready_bytes)


def claim_once(root, identity, status):
    root_fd = os.open(root, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        require(inode_identity(os.fstat(root_fd)) == inode_identity(directory(root, owned=True)) == identity,
                'Reviewed run directory changed before marker claim')
        flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW
        with os.fdopen(os.open(STARTED, flags, 0o600, dir_fd=root_fd), 'w') as stream:
            json.dump(status, stream, sort_keys=True)
            stream.write('\n')
            stream.flush()
            os.fsync(stream.fileno())
        require(inode_identity(directory(root, owned=True)) == identity, 'Private run directory moved after claim')
    finally:
        os.close(root_fd)


def execute(root, legacy, ready_bytes):
    observed = snapshot(root, legacy)
    ready_sha = reviewed(root, observed, ready_bytes)
    legacy['require_awake']()
    legacy['require_no_game']()
    again = snapshot(root, legacy)
    require(observed == again, 'Inputs changed during admission')
    require(reviewed(root, again, ready_bytes) == ready_sha, 'Readiness changed during admission')
    watchdog = load_pinned(PROJECT / TOOLS / 'pair_watchdog.py', WATCHDOG_SHA)
    check_environment(legacy)
    legacy['require_awake']()
    legacy['require_no_game']()
    check_pristine(root)
    require(reviewed(root, again, ready_bytes) == ready_sha, 'Readiness changed before marker claim')
    claim_once(root, again['root_device_inode'],
               {'run': RUN, 'one_attempt_only': True, 'existing_pid_attached': False,
                'readiness_sha256': ready_sha, 'snapshot_sha256': snapshot_digest(again)})
    return watchdog['run_owned_pair'](again['argv'], root=root, **BUDGETS)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('run', choices=(RUN,))
    parser.add_argument('--mode', choices=('check', 'plan', 'run'), default='check')
    args = parser.parse_args(argv)
    try:
        root = run_root(args.run)
        ready_path = root / READY
        if args.mode == 'run':
            # Missing approval fails before dependencies, snapshots or platform probes.
            ready_bytes = file_bytes(ready_path, owned=True)
        legacy = load_pinned(PROJECT / TOOLS / 'launch_pair.py', LEGACY_SHA)
        if args.mode == 'run':
            result = execute(root, legacy, ready_bytes)
        else:
            observed = snapshot(root, legacy)
            has_review = os.path.lexists(ready_path)
            if has_review:
                reviewed(root, observed, file_bytes(ready_path, owned=True))
            result = {
                'status': 'INDEPENDENT_REVIEW_BOUND_PLATFORM_UNCHECKED' if has_review
                          else 'INPUTS_CHECKED_NO_READY_NOT_LAUNCHABLE',
                'run': RUN, 'snapshot_sha256': snapshot_digest(observed),
                'independent_ready_present_and_matches': has_review,
                'platform_checked': False, 'game_started': False, 'gameplay_acceptance': False,
            }
            if args.mode == 'plan':
                result['snapshot'] = observed
    except (ValueError, OSError, KeyError, IndexError, TypeError) as error:
        print(f'REFUSED: {error}', file=sys.stderr)
        return 2
    print(json.dumps(result, indent=2))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
