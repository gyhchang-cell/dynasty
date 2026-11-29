"""Reproduce the reviewed gaps with project-local synthetic Python processes."""

from contextlib import redirect_stderr
from io import StringIO
import json
import os
from pathlib import Path
import select
import signal
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import Mock, patch

import launch_sweeplb02_v2 as entry


guard = entry.pinned(entry.HERE / 'sweeplb02_supervision_v2.py')
verify = entry.pinned(entry.HERE / 'verify_connection_evidence.py')
read02 = entry.pinned(entry.LEGACY / 'current_world_read02.py')
dirfd = entry.pinned(entry.LEGACY / 'current_world_read02_watchdog.py')['open_bound_directory']
FIXTURES = entry.PROJECT / 'build/cod4-sweep-loopback-preflight-20261120'
RUN, PLAN_SHA = 'sweeplb99', 'f' * 64
IDS = {'host': '6c3ab68c-2707-3e49-bca5-7e82a37ca29f', 'peer': 'ca2fb277-2f95-3b5d-a212-139f545d2321'}
SESSIONS = {'host': '3ad8c709-8567-4525-9182-9dbca58df67a', 'peer': '6bf0bfe5-2082-4906-91fb-d7bb8f989ab1'}
PIDS = {'host': 10456, 'peer': 10457}


class SupervisionTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(dir=FIXTURES, prefix='supervision-v2-fixture-')
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        for name in guard['LEAVES']:
            (self.root / name).mkdir()
        (self.root / 'bridge/plan.json').write_text('{}')
        self.ids = guard['directory_ids'](self.root)

    def supervise(self, *, programs=None, **kwargs):
        return guard['run_inert_pair'](
            programs or {role: "import time; time.sleep(5)" for role in guard['ROLES']},
            root=self.root, fixture_parent=FIXTURES, ids=self.ids, open_read02=dirfd, **kwargs)

    def test_v2_run_refuses_without_snapshot_marker_or_spawn(self):
        with patch.object(entry, 'planned_snapshot') as plan, redirect_stderr(StringIO()) as error:
            self.assertEqual(entry.main(['sweeplb02', '--mode', 'run']), 2)
        plan.assert_not_called()
        self.assertIn('REFUSED BEFORE CLAIM', error.getvalue())

    def test_root_substitution_routes_watchdog_result_to_retained_inode(self):
        # Keep both names under the fixture parent throughout the test.
        parent = self.root
        bound = parent / 'supervision-v2-fixture-inner'
        bound.mkdir()
        for p in list(parent.iterdir()):
            if p != bound:
                p.rename(bound / p.name)
        original = parent / 'original'
        ids = guard['directory_ids'](bound)

        def swap(role):
            self.assertEqual(role, 'host')
            bound.rename(original)
            bound.mkdir()
            for name in guard['LEAVES']:
                (bound / name).mkdir()

        result = guard['run_inert_pair'](
            {role: "open('escaped', 'w').close()" for role in guard['ROLES']},
            root=bound, fixture_parent=parent, ids=ids, open_read02=dirfd, before_release=swap)
        self.assertIn('Reviewed directory identity changed', result['failure'])
        self.assertFalse((bound / 'pair-watchdog-result.json').exists())
        self.assertFalse((bound / 'host-watchdog.log').exists())
        self.assertTrue((original / 'pair-watchdog-result.json').is_file())
        self.assertFalse((bound / 'host/escaped').exists())
        self.assertFalse(result['unresolved_roles'])

    def test_peer_replaced_after_host_spawn_never_releases_peer(self):
        def swap(role):
            if role == 'peer':
                (self.root / role).rename(self.root / 'actual-peer')
                (self.root / role).mkdir()

        result = self.supervise(
            programs={'host': 'import time; time.sleep(5)', 'peer': "open('escaped', 'w').close()"},
            before_release=swap)
        self.assertIn('Private directory replaced: peer', result['failure'])
        self.assertFalse((self.root / 'peer/escaped').exists())
        self.assertFalse((self.root / 'actual-peer/escaped').exists())
        self.assertFalse(result['unresolved_roles'])

    def test_leaf_symlink_refused_before_spawns(self):
        (self.root / 'host-native-scratch').rename(self.root / 'scratch-moved')
        (self.root / 'host-native-scratch').symlink_to(self.root / 'scratch-moved')
        with self.assertRaises(OSError):
            self.supervise()
        self.assertFalse((self.root / 'host-watchdog.log').exists())

    def test_read02_path_policy_reproduces_absolute_path_substitution(self):
        anchor = self.root / 'host'
        policy = read02['file_policy'](writable=[anchor], readable_dirs=[Path('/')], readable_files=[])
        code = ("import sys,pathlib; print('ready',flush=True); sys.stdin.readline(); "
                "pathlib.Path(sys.argv[1]).write_text('synthetic')")
        candidate = [str(entry.SANDBOX), '-p', policy, sys.executable, '-I', '-B', '-c',
                     code, str(anchor / 'write')]
        with subprocess.Popen(candidate, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                              stderr=subprocess.PIPE, text=True) as child:
            try:
                readable, _, _ = select.select([child.stdout], [], [], 4)
                self.assertTrue(readable)
                self.assertEqual(child.stdout.readline().strip(), 'ready')
                anchor.rename(self.root / 'actual-host')
                anchor.mkdir()
                _, errors = child.communicate('\n', timeout=4)
                self.assertEqual(child.returncode, 0, errors)
            finally:
                if child.poll() is None:
                    child.kill()
                    child.wait(timeout=4)
        self.assertFalse((self.root / 'actual-host/write').exists())
        self.assertEqual((anchor / 'write').read_text(), 'synthetic')

    def test_late_environment_override_does_not_reach_either_child(self):
        source = ("import os, json; from pathlib import Path; Path('env.json').write_text("
                  "json.dumps(dict(os.environ)))")

        def mutate(role):
            os.environ['JAVA_TOOL_OPTIONS'] = 'synthetic late value'
            # Ensure the first fixture finishes its environment write before a
            # peer exit could cause the supervisor to request group shutdown.
            if role == 'peer':
                for _ in range(60):
                    if (self.root / 'host/env.json').exists():
                        break
                    time.sleep(.01)

        programs = {role: source + '; import time; time.sleep(.25)' for role in guard['ROLES']}
        with patch.dict(os.environ, {'JDK_JAVA_OPTIONS': 'external', 'UNRELATED_SECRET': 'never copy'}):
            result = self.supervise(programs=programs, before_release=mutate)
        self.assertFalse(result['unresolved_roles'])
        for role in guard['ROLES']:
            data = json.loads((self.root / role / 'env.json').read_bytes())
            self.assertEqual(data['HOME'], str(self.root / f'{role}-native-scratch'))
            self.assertNotIn('JAVA_TOOL_OPTIONS', data)
            self.assertNotIn('JDK_JAVA_OPTIONS', data)
            self.assertNotIn('UNRELATED_SECRET', data)

    def test_leader_exit_does_not_leave_same_group_descendant(self):
        member = ("import os, signal, time; from pathlib import Path; "
                  "signal.signal(signal.SIGTERM, signal.SIG_IGN); "
                  "Path('member.pid').write_text(str(os.getpid())); time.sleep(4)")
        host = ("import subprocess, sys, time; from pathlib import Path; "
                f"subprocess.Popen([sys.executable, '-I', '-B', '-c', {member!r}]);\n"
                "for _ in range(120):\n"
                " if Path('member.pid').exists(): break\n"
                " time.sleep(.01)\n")
        result = self.supervise(programs={'host': host, 'peer': 'import time;time.sleep(4)'},
                                startup_seconds=2, absolute_seconds=3, term_seconds=.25)
        self.assertEqual(result['stop_reason'], 'owned_leader_exited')
        self.assertFalse(result['cleanup_errors'])
        self.assertFalse(result['unresolved_roles'])
        host_pid = result['roles']['host']['pid']
        member_pid = int((self.root / 'host/member.pid').read_text())
        self.assertNotEqual(member_pid, host_pid)
        self.assertNotIn(member_pid, guard['live_group_members'](host_pid))
        status = subprocess.run(['/bin/ps', '-o', 'stat=', '-p', str(member_pid)], capture_output=True).stdout.strip()
        self.assertTrue(not status or status.startswith(b'Z'), status)

    def test_group_identity_failure_still_cleans_other_role(self):
        bad = Mock(group_proved=True)
        bad.send.side_effect = RuntimeError('group identity fixture failure')
        bad.live_members.side_effect = RuntimeError('unknown group state')
        bad.reap.return_value = None
        other = Mock(group_proved=True)
        other.live_members.return_value = set()
        other.reap.return_value = 0
        errors, remaining = guard['cleanup']({'host': bad, 'peer': other}, .02, .005)
        self.assertEqual(list(remaining), ['host'])
        self.assertEqual([row['role'] for row in errors], ['host', 'host'])
        self.assertEqual([call.args[0] for call in other.send.call_args_list], [signal.SIGTERM, signal.SIGKILL])
        other.reap.assert_called_once()

    def test_console_requires_exact_unlocked_state_and_owner(self):
        for owner, uid, data in (
            (502, 501, b'"IOConsoleLocked" = No'),
            (501, 501, b'"IOConsoleLocked" = Yes'),
            (501, 501, b'no unambiguous lock flag'),
            (501, 501, b'"IOConsoleLocked" = No\n"IOConsoleLocked" = Yes'),
            (0, 0, b'"IOConsoleLocked" = No'),
        ):
            self.assertFalse(guard['console_unlocked'](owner, uid, data))
        self.assertTrue(guard['console_unlocked'](501, 501, b'"IOConsoleLocked" = No'))

    def test_java_admission_has_no_gradle_exception_and_excludes_only_owned_host(self):
        java = '/Library/JVM with spaces/bin/java'
        listing = f'40 {java}\n41 /tools/gradle/bin/java\n42 /bin/ps\n'.encode()
        # Executable-only ps listing is independent of any Gradle text in argv.
        self.assertEqual(guard['java_blockers'](listing), [40, 41])
        group = Mock(pid=40)
        group.live_leader.return_value = True
        self.assertEqual(guard['java_blockers'](listing, owned_host=group, java_executable=java), [41])
        group.live_leader.return_value = False
        self.assertEqual(guard['java_blockers'](listing, owned_host=group, java_executable=java), [40, 41])

    def records(self, with_provenance=True):
        bridge = self.root / 'bridge'
        for role in guard['ROLES']:
            stamp = {'run': RUN, 'plan_sha256': PLAN_SHA, 'role': role, 'qa_process_session': SESSIONS[role]}
            for name in (f'{role}-session.json', f'{role}-world-rendered'):
                (bridge / name).write_text(json.dumps(stamp))
        port = {'run': RUN, 'plan_sha256': PLAN_SHA, 'role': 'host', 'qa_process_session': SESSIONS['host'],
                'bind_address': '127.0.0.1', 'port': '43175'}
        (bridge / 'port.json').write_text(json.dumps(port))
        (bridge / 'port.txt').write_text('43175')
        players = [{
            'uuid': IDS[role], 'class': 'net.minecraft.server.level.ServerPlayer',
            'remote': 'local:E:fixture' if role == 'host' else '/127.0.0.1:57801',
        } for role in guard['ROLES']]
        data = {'run': RUN, 'plan_sha256': PLAN_SHA, 'players': players}
        if with_provenance:
            data.update(owned_pids=PIDS, role_sessions=SESSIONS, listener_port=43175)
        (bridge / 'connections.json').write_text(json.dumps(data))

    def ready(self, fd, *, since=0, pids=None):
        return guard['ready_record'](fd, since, RUN, PLAN_SHA, IDS, SESSIONS, PIDS if pids is None else pids,
                                     verify['decode_record'], verify['verify_records'])

    def test_current_driver_shaped_markers_do_not_prove_owned_connections(self):
        self.records(with_provenance=False)
        with guard['directories'](self.root, self.ids, dirfd) as handles:
            self.assertFalse(self.ready(handles['bridge']))

    def test_fresh_complete_records_bind_both_owned_processes(self):
        self.records()
        with guard['directories'](self.root, self.ids, dirfd) as handles:
            fd = handles['bridge']
            self.assertTrue(self.ready(fd))
            self.assertFalse(self.ready(fd, pids=PIDS | {'peer': 10458}))
            self.assertFalse(self.ready(fd, since=time.time_ns() + 1000000000))
            mark = self.root / 'bridge/connections.json'
            mark.rename(self.root / 'real-record')
            mark.symlink_to(self.root / 'real-record')
            self.assertFalse(self.ready(fd))

    def test_malformed_connection_file_cannot_extend_startup_deadline(self):
        def publish(role):
            if role == 'peer':
                self.records()
                (self.root / 'bridge/connections.json').write_text('not json')

        result = self.supervise(before_release=publish, startup_seconds=.15, absolute_seconds=1,
                                readiness_check=lambda fd, pids: self.ready(fd, pids=pids))
        self.assertFalse(result['connections_ready'])
        self.assertEqual(result['stop_reason'], 'startup_deadline')
        self.assertFalse(result['unresolved_roles'])


if __name__ == '__main__':
    unittest.main()
