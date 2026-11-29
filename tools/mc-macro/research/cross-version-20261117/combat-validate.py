"""Standalone offline combat checks. No app launch, event posting or game attach.

Usage: python3 research/cross-version-20261117/combat-validate.py [--baseline|--replay]
--baseline captures the current controller ONCE, then reuses that snapshot for
the new regression. Normal mode runs current regression and related suites.
--replay compares saved baseline/current decisions on five historical streams.
All generated sources, logs, compiler caches and temporaries stay in combat-offline.
Common dependencies are captured once so concurrent owners cannot change a
before/after comparison. Receipts record their original paths and captured hashes.
"""
from pathlib import Path
import hashlib
import json
import os
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent
OUT = HERE / 'combat-offline'
FIXTURE = ROOT / '.build/candidates/cline-audit-20261104/combat-fixture.json'
SOURCE = ROOT / 'Sources/Combat.swift'
HARNESS = ROOT / 'Tests/CombatAdaptation/main.swift'
COMMON_NAMES = ('F3Model', 'Sprint', 'Anchor')
SDK = '/Library/Developer/CommandLineTools/SDKs/MacOSX15.5.sdk'


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    baseline = sys.argv[1:] == ['--baseline']
    replay = sys.argv[1:] == ['--replay']
    if sys.argv[1:] and not (baseline or replay):
        raise SystemExit('Only --baseline and --replay are supported')
    for name in ('tmp', 'module-cache', 'clang-cache', 'regression', 'dependencies'):
        (OUT / name).mkdir(parents=True, exist_ok=True)
    common = []
    for name in COMMON_NAMES:
        snapshot = OUT / 'dependencies' / (name + '.swift')
        if not snapshot.exists():
            snapshot.write_bytes((ROOT / 'Sources' / snapshot.name).read_bytes())
        common.append(snapshot)
    env = dict(os.environ, TMPDIR=str(OUT / 'tmp'),
               CLANG_MODULE_CACHE_PATH=str(OUT / 'clang-cache'),
               SWIFT_MODULECACHE_PATH=str(OUT / 'module-cache'))
    swiftc = ['/usr/bin/swiftc', '-sdk', SDK, '-swift-version', '5',
              '-vfsoverlay', str(ROOT / '.build/sdk-overlay.json'),
              '-module-cache-path', str(OUT / 'module-cache')]
    prefix, marker, _ = HARNESS.read_text().partition('let fall:[String:Any]')
    if not marker or 'func rig()' not in prefix:
        raise RuntimeError('Existing CombatAdaptation harness changed; inspect before adapting')
    main_file = OUT / 'regression/main.swift'
    main_file.write_text(prefix + (HERE / 'combat-tests.swift').read_text())
    combat = SOURCE
    if baseline:
        combat = OUT / 'baseline-Combat.swift'
        if not combat.exists():
            combat.write_bytes(SOURCE.read_bytes())
    label = 'replay' if replay else ('before' if baseline else 'after')
    suites = [('pending-movement', common + [combat, main_file], [FIXTURE])]
    if replay:
        streams = [ROOT / 'research/combat-20261102' / (name + '.json') for name in (
            'duel-release1100-stationary', 'duel-release1100-continuous-aim',
            'duel-moving-target', 'duel-falling-critical', 'damage-jump-response-valid')]
        suites = [(name, common + [source, ROOT / 'Tests/CombatReplay/main.swift'], [FIXTURE, *streams])
                  for name, source in [('before', OUT / 'baseline-Combat.swift'), ('after', SOURCE)]]
    elif not baseline:
        suites += [(name, common + [SOURCE, ROOT / f'Tests/{name}/main.swift'], [FIXTURE])
                   for name in ('Combat', 'CombatAdaptation', 'HeldItem', 'RightIndependence')]
        suites += [('ForceSprint', [common[1], ROOT / 'Tests/ForceSprint/main.swift'], [])]
    results = []
    dependencies = set(path for _, files, args in suites for path in [*files, *args])
    dependencies.update([HARNESS, HERE / 'combat-tests.swift', ROOT / '.build/sdk-overlay.json'])
    hashes = {str(path): digest(path) for path in sorted(dependencies)}
    for name, files, args in suites:
        executable = OUT / (label + '-' + name)
        command = swiftc + list(map(str, files)) + ['-o', str(executable)]
        compiled = subprocess.run(command, env=env, text=True, stdout=subprocess.PIPE,
                                  stderr=subprocess.STDOUT, timeout=120)
        (OUT / (label + '-' + name + '-compile.log')).write_text(compiled.stdout)
        if compiled.returncode:
            raise RuntimeError(compiled.stdout)
        ran = subprocess.run([str(executable), *map(str, args)], env=env, text=True,
                             stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=60)
        (OUT / (label + '-' + name + '.log')).write_text(ran.stdout)
        results.append({'suite': name, 'exit_code': ran.returncode, 'output': ran.stdout.strip(),
                        'compile_command': command})
        if not replay:
            print(ran.stdout, end='', flush=True)
    comparisons = []
    if replay:
        before, after = [json.loads(row['output']) for row in results]
        if len(before) != len(after) or len(before) != 5:
            raise RuntimeError('Incomplete historical replay')
        for old, new in zip(before, after):
            summary = {'case': Path(old['file']).stem, 'samples': new['samples'],
                       'identical_decisions': old == new,
                       'before_attack_ticks': [e['tick'] for e in old['events'] if e['event'].startswith('ATTACK ')],
                       'after_attack_ticks': [e['tick'] for e in new['events'] if e['event'].startswith('ATTACK ')]}
            comparisons.append(summary)
            print(json.dumps(summary), flush=True)
    changed = [path for path, sha in hashes.items() if digest(Path(path)) != sha]
    receipt = {'mode': label, 'controller_sha256': digest(combat),
               'fixture': str(FIXTURE), 'fixture_sha256': digest(FIXTURE),
               'harness_sha256': digest(HARNESS), 'tests_sha256': digest(HERE / 'combat-tests.swift'),
               'offline_only': True, 'results': results, 'dependency_sha256': hashes,
               'dependencies_changed_during_run': changed, 'historical_comparison': comparisons,
               'common_dependency_snapshots': {str(ROOT / 'Sources' / path.name): digest(path) for path in common}}
    (OUT / (label + '-results.json')).write_text(json.dumps(receipt, indent=2) + '\n')
    return int(bool(changed) or any(row['exit_code'] for row in results) or
               any(not row['identical_decisions'] for row in comparisons))


if __name__ == '__main__':
    sys.exit(main())
