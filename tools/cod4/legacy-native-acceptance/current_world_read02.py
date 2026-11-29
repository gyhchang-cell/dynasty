"""Bind the read02 private old-world probe to a fresh one-attempt review."""
import argparse
import hashlib
import json
import os
import re
import runpy
import stat
import subprocess
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[3]
TOOLS = Path(__file__).resolve().parent
DOC = ROOT / 'docs/cod4/audit-20261022/legacy-native-acceptance'
BUILD = ROOT / 'build/cod4-legacy-native-20261102'
RUN = BUILD / 'read02-current-candidate'
HOST, EVIDENCE = RUN / 'host', RUN / 'evidence'
REVIEW = DOC / 'independent-read02-execution-review-20261120.json'
REVIEWER = '01a12516-2eaf-73e2-b615-20f8b422158c'
SNAPSHOT = RUN / 'snapshot-read02-v5-not-ready.json'
WATCHDOG = TOOLS / 'current_world_read02_watchdog.py'
SANDBOX = Path('/usr/bin/sandbox-exec')
BUDGETS = dict(startup_seconds=240, runtime_seconds=300, absolute_seconds=600,
               save_grace_seconds=60, term_grace_seconds=15)


def digest(path):
    with path.open('rb') as handle:
        return hashlib.file_digest(handle, 'sha256').hexdigest()


def require(condition, message):
    if not condition:
        raise ValueError(message)


def load_baseline():
    wrapper = TOOLS / 'private_assets_world_read04.py'
    require(digest(wrapper) == 'e2a9f65c5cf437c8867e575bbc072804c2376473a398408b61834da4e40e89d4',
            'Previously reviewed metadata wrapper changed')
    module = runpy.run_path(str(wrapper))
    return module, module['base_tool']()


def require_single_link_files(directory):
    for path in directory.rglob('*'):
        info = path.lstat()
        if stat.S_ISREG(info.st_mode):
            require(info.st_nlink == 1, 'Hard-linked private file: ' + str(path.relative_to(directory)))
        else:
            require(stat.S_ISDIR(info.st_mode), 'Nonregular private file: ' + str(path.relative_to(directory)))


def java_processes(process_bytes):
    processes = []
    for row in os.fsdecode(process_bytes).splitlines():
        parts = row.strip().split(None, 1)
        if len(parts) != 2 or not parts[0].isdigit():
            continue
        if Path(parts[1]).name.casefold() in ('java', 'javaw'):
            processes.append(parts[0])
    return processes


def console_unlocked(registry):
    return re.findall(rb'^\s*"IOConsoleLocked"\s*=\s*(Yes|No)\s*$', registry, re.M) == [b'No']


def require_platform(base):
    base.pair.require_awake()
    require(os.getuid() != 0 and os.stat('/dev/console').st_uid == os.getuid(),
            'Current user does not own the active console')
    registry = subprocess.check_output(['/usr/sbin/ioreg', '-l', '-w0', '-d', '1'], timeout=5)
    require(console_unlocked(registry), 'Console locked or lock state unavailable')
    processes = subprocess.check_output(['/bin/ps', '-axo', 'pid=,comm='], timeout=5)
    require(not java_processes(processes), 'Concurrent Java process present')


def file_policy(*, writable, readable_dirs, readable_files):
    def selectors(kind, paths):
        return ' '.join(f'({kind} {json.dumps(str(p), ensure_ascii=False)})'
                        for p in sorted(set(paths)))

    read_rules = selectors('subpath', [*writable, *readable_dirs])
    read_rules += ' ' + selectors('literal', readable_files)
    write_rules = selectors('subpath', writable)
    return '\n'.join((
        '(version 1)', '(allow default)', '(deny file-read-data)',
        f'(allow file-read-data {read_rules})', '(deny file-write*)',
        f'(allow file-write* {write_rules})',
    ))


def snapshot(module, base):
    pair = base.pair
    pair.clean_environment()
    directory_ids = {}
    for path in (RUN, HOST, EVIDENCE):
        pair.canonical(path)
        info = path.lstat()
        require(stat.S_ISDIR(info.st_mode), 'Private directory changed')
        directory_ids[str(path)] = [info.st_dev, info.st_ino]
    marker = RUN / 'execution-started.json'
    require(not marker.exists() and not marker.is_symlink(), 'Attempt already consumed')
    require(not any(EVIDENCE.iterdir()), 'Evidence directory must be empty')
    paths = [RUN / 'readiness-inputs-only.json', RUN / 'command-draft-not-ready.json',
             RUN / 'bound-qa/verification.json',
             DOC / 'general-read02-current-bound-qa-independent-review-20261120.json']
    expected = [
        '2c8ef109d15f7c349be9a1940f4f89d487805571dddb4d45ee2989b3a75b0fb3',
        'c68df04f8c9066deb603fec6f88cfb6332b7597720490dccfdb536534463e06e',
        '6378de3f046703131f226437a081413826c917ac02b7e78f535d9a93c330342c',
        'd7289fcbd6ea08c650c47c112b3e1f5b1be20339191720afbe377b825998e5e0',
    ]
    require([digest(pair.canonical(p)) for p in paths] == expected, 'Reviewed read02 inputs changed')
    preparation, command, observer, _ = (base.read(p) for p in paths)
    require_single_link_files(HOST)
    host = pair.manifest(HOST)
    require(host == observer['private_host_mod_manifest'], 'Private host drift')
    require(pair.manifest(HOST / 'saves/legacy-copy') == preparation['copied_owned_world_sha256'],
            'Owned save copy drift')
    require({name: pair.manifest(ROOT / 'modpack' / name) for name in pair.FOLDERS}
            == preparation['current_production_manifests'], 'Current modpack drift')
    assets_prep = module['PREP']
    require(digest(assets_prep) == module['PREP_SHA'], 'Private asset manifest changed')
    assets = module['ASSETS']
    assets_files = pair.manifest(assets)
    require(assets_files == base.read(assets_prep)['files'], 'Private asset files changed')
    base.RUN, base.HOST, base.OUT = RUN, HOST, EVIDENCE
    argv, profile_hash = base.command()
    index = argv.index('--assetsDir') + 1
    require(argv.count('--assetsDir') == 1 and argv[index] == str(pair.MC / 'assets'),
            'Installed metadata asset argument changed')
    argv[index] = str(assets)
    require(argv == command['argv'] and profile_hash == command['recomputed_metadata_sha256'],
            'Regenerated command differs from reviewed draft')
    require(argv.count('--accessToken') == 1 and argv[argv.index('--accessToken') + 1] in ('0', ''),
            'Offline test credential only')
    history = BUILD / 'read01/snapshot-private-assets-not-ready-20261113T211328-623707Z.json'
    require(digest(history) == command['prior_command_snapshot_sha256'], 'Historical tool list drift')
    old = base.read(history)
    require(all(digest(pair.canonical(Path(n))) == h for n, h in old['tools'].items()),
            'Previously reviewed tool bytes changed')
    runtime = pair.bind_files([Path(n) for n in old['runtime_files']])
    require(runtime == old['runtime_files'], 'Launch command dependency changed')
    tree_roots = [pair.JHOME / 'lib', pair.MC / 'libraries', HOST / 'natives']
    extra = [
        Path(__file__), WATCHDOG, module['PREP'], BUILD / 'contract.json', BUILD / 'fields.snbt',
        ROOT / preparation['candidate']['path'],
    ]
    require(digest(BUILD / 'contract.json') == observer['contract_sha256'] and
            digest(BUILD / 'fields.snbt') == observer['fields_sha256'], 'Private typed contract drift')
    require(digest(extra[-1]) == preparation['candidate']['sha256'], 'Uninstalled candidate drift')
    require(not any(arg.startswith('-Djava.io.tmpdir=') for arg in argv),
            'Unexpected Java temporary path in baseline command')
    require(not any('UsePerfData' in arg for arg in argv), 'Unexpected JVM perf-data option')
    sandboxed_java = [argv[0], '-XX:-UsePerfData', '-Djava.io.tmpdir=' + str(HOST / 'natives'), *argv[1:]]
    policy = file_policy(
        writable=[HOST, EVIDENCE],
        readable_dirs=[pair.JHOME, pair.MC / 'libraries', assets, Path('/System'),
                       Path('/usr/lib'), Path('/usr/share'), Path('/private/etc'),
                       Path('/Library/Preferences')],
        readable_files=[Path('/'), SANDBOX, BUILD / 'contract.json', BUILD / 'fields.snbt',
                        *map(Path, runtime), Path('/dev/null'), Path('/dev/urandom'),
                        Path('/dev/random')],
    )
    args_with_sandbox = [str(SANDBOX), '-p', policy, *sandboxed_java]
    return dict(schema='dynasty-legacy-read02-immutable-inputs-v1', root=str(RUN),
                argv=args_with_sandbox, host=host, production=preparation['current_production_manifests'],
                assets_files=assets_files, runtime=runtime,
                runtime_trees={str(p): pair.manifest(p) for p in tree_roots},
                sources=old['tools'] | pair.bind_files([*paths, *extra, SANDBOX]),
                directory_ids=directory_ids, budgets=BUDGETS, native_accepted=False)


def review_hash(base, observed):
    ready = base.read(base.pair.canonical(SNAPSHOT))
    require(ready == observed, 'Current inputs differ from the saved plan')
    report_path = base.pair.canonical(REVIEW)
    report_bytes = report_path.read_bytes()
    report = json.loads(report_bytes, object_pairs_hook=base.pair.unique_object)
    require(report['status'] == 'INDEPENDENT_READ02_READY_FOR_ONE_ATTEMPT' and
            report['reviewer_thread'] == REVIEWER and report['private_root'] == str(RUN) and
            report['one_attempt_only'] is True and report['snapshot_file_sha256'] == digest(SNAPSHOT) and
            report['snapshot_sha256'] == base.pair.digest_json(observed), 'Independent execution review mismatch')
    return hashlib.sha256(report_bytes).hexdigest()


def main():
    require(sys.flags.optimize == 0, 'Assertions must stay enabled')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('mode', choices=('plan', 'run'))
    args = parser.parse_args()
    module, base = load_baseline()
    if args.mode == 'run':
        base.pair.canonical(REVIEW)
    observed = snapshot(module, base)
    if args.mode == 'plan':
        base.write(SNAPSHOT, observed)
        print(json.dumps({'status': 'PLAN_NOT_READY', 'snapshot_file_sha256': digest(SNAPSHOT),
                          'snapshot_sha256': base.pair.digest_json(observed)}))
        return
    reviewed = review_hash(base, observed)
    require_platform(base)
    require(snapshot(module, base) == observed and review_hash(base, observed) == reviewed,
            'Input or review changed during admission')
    watchdog = base.pair.load_tool('_legacy_read02_owned_watchdog', WATCHDOG,
                                  observed['sources'][str(WATCHDOG)])
    require_single_link_files(HOST)
    require_platform(base)
    ids = observed['directory_ids']
    marker = {'review_sha256': reviewed, 'snapshot_file_sha256': digest(SNAPSHOT),
              'snapshot_sha256': base.pair.digest_json(observed), 'one_attempt_only': True}
    with watchdog.open_bound_directory(RUN, ids[str(RUN)]) as fd:
        flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW
        with os.fdopen(os.open('execution-started.json', flags, 0o600, dir_fd=fd), 'w') as handle:
            json.dump(marker, handle)
            handle.write('\n')
    result = watchdog.run_owned(observed['argv'], instance=HOST, evidence=EVIDENCE,
                                instance_identity=ids[str(HOST)], evidence_identity=ids[str(EVIDENCE)],
                                **BUDGETS)
    print(json.dumps(result))


if __name__ == '__main__':
    main()
