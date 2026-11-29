"""Independent launcher fixtures. The only child processes are inert Python programs."""

from concurrent.futures import ThreadPoolExecutor
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
import json
import os
from pathlib import Path
import signal
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

import launch_sweeplb02 as launcher


class LauncherTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(
            dir=launcher.PROJECT / 'build/cod4-sweep-loopback-preflight-20261120',
            prefix='launcher-offline-')
        self.addCleanup(tmp.cleanup)
        self.project = Path(tmp.name)
        self.root = self.project / launcher.RUN_PATH
        self.root.mkdir(parents=True, mode=0o700)
        project_patch = patch.object(launcher, 'PROJECT', self.project)
        project_patch.start()
        self.addCleanup(project_patch.stop)
        for role in launcher.ROLES:
            for suffix in ('', '-evidence', '-native-scratch'):
                (self.root / (role + suffix)).mkdir()
        (self.root / 'bridge').mkdir()
        for name in ('bridge/plan.json', 'prepared-inputs.json', 'sweep-driver-private.json'):
            (self.root / name).write_text('{}')
        self.identity = launcher.inode_identity(self.root.stat())
        self.observed = {
            'root_device_inode': self.identity,
            'argv': {'host': ['host-inert-fixture'], 'peer': ['peer-inert-fixture']},
        }
        self.legacy = {name: Mock() for name in ('clean_environment', 'require_awake', 'require_no_game')}
        self.report = self.project / launcher.DOCS / 'independent-fixture.json'
        self.report.parent.mkdir(parents=True)

    def review_files(self):
        binding = {
            'run': launcher.RUN, 'one_attempt_only': True, 'reviewer': 'synthetic reviewer',
            'prepared_inputs_sha256': launcher.PREPARED_SHA,
            'snapshot_sha256': launcher.snapshot_digest(self.observed),
        }
        report = json.dumps({'status': launcher.REVIEW_STATUS, **binding}).encode()
        self.report.write_bytes(report)
        ready = json.dumps({
            'status': launcher.READY_STATUS, **binding,
            'review_report': str(self.report.relative_to(self.project)),
            'review_report_sha256': launcher.sha(report),
        }).encode()
        (self.root / launcher.READY).write_bytes(ready)
        return ready

    def test_run_without_ready_refuses_before_dependency_or_platform(self):
        with patch.object(launcher, 'load_pinned') as load, redirect_stderr(StringIO()) as error:
            self.assertEqual(launcher.main([launcher.RUN, '--mode', 'run']), 2)
        self.assertIn(launcher.READY, error.getvalue())
        load.assert_not_called()
        self.assertFalse((self.root / launcher.STARTED).exists())

    def test_default_check_is_offline_and_does_not_create_marker(self):
        with (
            patch.object(launcher, 'load_pinned', return_value=self.legacy),
            patch.object(launcher, 'snapshot', return_value=self.observed),
            redirect_stdout(StringIO()) as output,
        ):
            self.assertEqual(launcher.main([launcher.RUN]), 0)
        result = json.loads(output.getvalue())
        self.assertEqual(result['status'], 'INPUTS_CHECKED_NO_READY_NOT_LAUNCHABLE')
        self.assertFalse(result['platform_checked'])
        self.legacy['require_awake'].assert_not_called()
        self.assertFalse((self.root / launcher.STARTED).exists())

    def test_only_exact_run_root_is_allowed(self):
        with self.assertRaisesRegex(ValueError, 'bound to sweeplb02'):
            launcher.run_root('sweeplb01')

    def test_stale_bridge_and_used_root_are_rejected_without_reading_marker(self):
        for name in ('bridge/port.json', launcher.STARTED, 'host-watchdog.log'):
            with self.subTest(name=name):
                path = self.root / name
                path.symlink_to(self.project / 'inaccessible-fixture')
                with self.assertRaisesRegex(ValueError, 'Bridge must contain|already consumed marker'):
                    launcher.check_pristine(self.root)
                path.unlink()

    def test_nonempty_scratch_refused(self):
        (self.root / 'peer-native-scratch/synthetic').touch()
        with self.assertRaisesRegex(ValueError, 'Nonempty private output'):
            launcher.check_pristine(self.root)

    def test_mutated_preparation_cannot_supply_argv_or_ready(self):
        (self.project / launcher.TOOLS).mkdir(parents=True)
        watchdog = self.project / launcher.TOOLS / 'pair_watchdog.py'
        watchdog.write_bytes(b'# inert watchdog')
        with patch.object(launcher, 'WATCHDOG_SHA', launcher.sha(watchdog.read_bytes())):
            with self.assertRaisesRegex(ValueError, r'Input SHA-256 mismatch: .*prepared-inputs.json'):
                launcher.snapshot(self.root, self.legacy)

    def test_changed_review_report_and_ready_snapshot_refused(self):
        ready = self.review_files()
        self.assertEqual(launcher.reviewed(self.root, self.observed, ready), launcher.sha(ready))
        with self.assertRaisesRegex(ValueError, 'differs from current snapshot'):
            launcher.reviewed(self.root, self.observed | {'changed': True}, ready)
        self.report.write_text('{}')
        with self.assertRaisesRegex(ValueError, 'Input SHA-256 mismatch'):
            launcher.reviewed(self.root, self.observed, ready)

    def test_report_must_explicitly_accept_snapshot(self):
        value = json.loads(self.review_files())
        report = json.loads(self.report.read_bytes())
        report['status'] = 'PENDING'
        self.report.write_text(json.dumps(report))
        value['review_report_sha256'] = launcher.sha(self.report.read_bytes())
        with self.assertRaisesRegex(ValueError, 'report does not accept'):
            launcher.reviewed(self.root, self.observed, json.dumps(value).encode())

    def test_ready_symlink_rejected_before_snapshot(self):
        (self.root / launcher.READY).symlink_to(self.project / 'untrusted')
        with patch.object(launcher, 'load_pinned') as load, redirect_stderr(StringIO()):
            self.assertEqual(launcher.main([launcher.RUN, '--mode', 'run']), 2)
        load.assert_not_called()

    def test_private_role_rejects_hardlinks_and_inode_replacement(self):
        target = self.root / 'host/options.txt'
        target.write_bytes(b'fixture')
        digest = launcher.sha(target.read_bytes())
        prep = {'role_files_total': 1, 'private_complete_role_files_sha256':
                {'host': {'options.txt': digest}, 'peer': {}}}
        info = target.stat()
        records = [{'role': 'host', 'path': 'options.txt', 'sha256': digest,
                    'links': 1, 'bytes': info.st_size, 'device': info.st_dev, 'inode': info.st_ino}]
        old = {'sha': lambda p: launcher.sha(p.read_bytes())}
        launcher.check_private_trees(self.root, prep, records, old)
        alias = self.project / 'alias'
        os.link(target, alias)
        with self.assertRaisesRegex(ValueError, 'Nonprivate role file'):
            launcher.check_private_trees(self.root, prep, records, old)
        alias.unlink()
        moved = self.project / 'moved'
        target.rename(moved)
        target.write_bytes(moved.read_bytes())
        with self.assertRaisesRegex(ValueError, 'Private inode changed'):
            launcher.check_private_trees(self.root, prep, records, old)

    def test_platform_failure_precedes_marker_claim(self):
        for gate in ('require_awake', 'require_no_game'):
            with self.subTest(gate=gate):
                ready = self.review_files()
                self.legacy[gate].side_effect = ValueError('blocked platform fixture')
                with (
                    patch.object(launcher, 'snapshot', return_value=self.observed),
                    patch.object(launcher, 'load_pinned') as load,
                ):
                    with self.assertRaisesRegex(ValueError, 'blocked platform fixture'):
                        launcher.execute(self.root, self.legacy, ready)
                self.assertFalse((self.root / launcher.STARTED).exists())
                load.assert_not_called()
                self.legacy[gate].side_effect = None

    def test_second_snapshot_must_match(self):
        ready = self.review_files()
        with (
            patch.object(launcher, 'snapshot', side_effect=[self.observed, self.observed | {'drift': True}]),
            patch.object(launcher, 'claim_once') as claim,
        ):
            with self.assertRaisesRegex(ValueError, 'changed during admission'):
                launcher.execute(self.root, self.legacy, ready)
        claim.assert_not_called()

    def test_final_approval_recheck_precedes_marker(self):
        ready = self.review_files()
        with (
            patch.object(launcher, 'snapshot', return_value=self.observed),
            patch.object(launcher, 'load_pinned', side_effect=lambda *args: self.report.write_text('{}')),
        ):
            with self.assertRaisesRegex(ValueError, 'Input SHA-256 mismatch'):
                launcher.execute(self.root, self.legacy, ready)
        self.assertFalse((self.root / launcher.STARTED).exists())

    def test_second_attempt_cannot_reclaim_marker_after_watchdog_failure(self):
        ready = self.review_files()
        child = Mock(side_effect=RuntimeError('fixture startup failure'))
        with (
            patch.object(launcher, 'snapshot', return_value=self.observed),
            patch.object(launcher, 'load_pinned', return_value={'run_owned_pair': child}),
        ):
            with self.assertRaisesRegex(RuntimeError, 'fixture startup failure'):
                launcher.execute(self.root, self.legacy, ready)
            with self.assertRaisesRegex(ValueError, 'already consumed marker'):
                launcher.execute(self.root, self.legacy, ready)
        child.assert_called_once_with(self.observed['argv'], root=self.root, **launcher.BUDGETS)
        claim = json.loads((self.root / launcher.STARTED).read_bytes())
        self.assertTrue(claim['one_attempt_only'])
        self.assertEqual(claim['readiness_sha256'], launcher.sha(ready))

    def test_concurrent_marker_claim_has_one_winner(self):
        def contend(candidate):
            try:
                launcher.claim_once(self.root, self.identity, {'winner': candidate})
            except FileExistsError:
                return None
            return candidate

        with ThreadPoolExecutor(max_workers=8) as pool:
            winners = [value for value in pool.map(contend, range(8)) if value is not None]
        self.assertEqual(len(winners), 1)
        marker = self.root / launcher.STARTED
        self.assertEqual(json.loads(marker.read_text()), {'winner': winners[0]})
        self.assertEqual(marker.stat().st_mode & 0o777, 0o600)

    def test_marker_rejects_replaced_root(self):
        with self.assertRaisesRegex(ValueError, 'directory changed'):
            launcher.claim_once(self.root, (0, 0), {'fixture': True})
        self.assertFalse((self.root / launcher.STARTED).exists())

    def test_watchdog_pin_refuses_untrusted_bytes_before_execution(self):
        path = self.project / 'untrusted.py'
        path.write_text('raise AssertionError("must never execute")\n')
        with self.assertRaisesRegex(ValueError, 'Input SHA-256 mismatch'):
            launcher.load_pinned(path, launcher.WATCHDOG_SHA)

    def test_verified_watchdog_with_harmless_child_processes(self):
        watchdog = launcher.load_pinned(launcher.SELF.parents[1] / 'pair_watchdog.py', launcher.WATCHDOG_SHA)
        argv = {
            role: [sys.executable, '-B', '-c', 'import os; print(os.getcwd(), os.getsid(0))']
            for role in launcher.ROLES
        }
        result = watchdog['run_owned_pair'](argv, root=self.root, startup_seconds=3,
                                           absolute_seconds=5, save_seconds=.1, term_seconds=.2,
                                           poll_seconds=.01)
        self.assertEqual(set(result['roles']), set(launcher.ROLES))
        for role, state in result['roles'].items():
            self.assertEqual(state['exit_code'], 0)
            self.assertEqual((self.root / (role + '-watchdog.log')).read_text().strip(),
                             f"{self.root / role} {state['pid']}")
        self.assertFalse(result['gameplay_acceptance'])

    def test_watchdog_reaps_own_host_when_peer_spawn_fails(self):
        watchdog = launcher.load_pinned(launcher.SELF.parents[1] / 'pair_watchdog.py', launcher.WATCHDOG_SHA)
        argv = {
            'host': [sys.executable, '-B', '-c', 'import time; time.sleep(15)'],
            'peer': [str(self.project / 'absent-executable')],
        }
        real_popen = watchdog['subprocess'].Popen
        owned = []

        def record_child(*args, **kwargs):
            child = real_popen(*args, **kwargs)
            owned.append(child)
            return child

        with patch.object(watchdog['subprocess'], 'Popen', side_effect=record_child):
            with self.assertRaises(FileNotFoundError):
                watchdog['run_owned_pair'](argv, root=self.root, term_seconds=.2)
        self.assertEqual(len(owned), 1)
        self.assertEqual(owned[0].poll(), -signal.SIGTERM)


if __name__ == '__main__':
    unittest.main()
