"""Run the two-role wire protocol using only owned inert processes and pipes."""

from contextlib import ExitStack
from dataclasses import replace
import json
import os
from pathlib import Path
import secrets
import select
import subprocess
import sys
import time
import unittest

from owned_sweep_attestation import LOOPBACK, MAX_FRAME, Observation, Pair, Process, Tcp
from sweep_peer_endpoint import issue
import test_sweep_sandbox_pipes as sandbox_fixture


BINDING = ('sweeplb99', 'a' * 64, 'b' * 64)
LISTEN = (LOOPBACK, 43175)
SOURCE = (LOOPBACK, 57801)
SESSIONS = {
    'host': '3ad8c709-8567-4525-9182-9dbca58df67a',
    'peer': '6bf0bfe5-2082-4906-91fb-d7bb8f989ab1',
}

BOOTSTRAP = r'''
import hashlib
import hmac
import os
import sys

from sweep_peer_endpoint import verify_offer

role, run, plan, driver, session, key_fd, report_fd, control_fd = sys.argv[1:]
key_fd, report_fd, control_fd = map(int, (key_fd, report_fd, control_fd))

def read_pipe(fd, limit):
    data = b''
    while len(data) <= limit:
        part = os.read(fd, limit + 1 - len(data))
        if not part:
            os.close(fd)
            return data
        data += part
    raise ValueError('oversized supervisor pipe message')

key = read_pipe(key_fd, 32)
assert len(key) == 32

def report(index, stage, listen=('-', 0), peer=('-', 0), channel='-'):
    fields = ('DSWEEP1', run, plan, driver, role, os.getpid(), session,
              index, stage, *listen, *peer, channel)
    body = '\t'.join(map(str, fields)).encode('ascii')
    frame = body + b'\t' + hmac.digest(key, body, hashlib.sha256).hex().encode('ascii') + b'\n'
    assert os.write(report_fd, frame) == len(frame)

report(0, 'hello')
listen = ('127.0.0.1', 43175)
source = ('127.0.0.1', 57801)
if role == 'host':
    report(1, 'listen', listen, channel='12-de')
    assert read_pipe(control_fd, 16) == b'fixture-joined\n'
    report(2, 'join', listen, source, '12-de')
else:
    offer = read_pipe(control_fd, 384)
    endpoint = verify_offer(offer, binding=(run, plan, driver), peer_pid=os.getpid(), peer_key=key)
    assert endpoint == listen
    report(1, 'join', endpoint, source, 'ff-12')
os.close(report_fd)
'''


def managed_pipe(stack):
    read, write = os.pipe()
    return (stack.enter_context(os.fdopen(read, 'rb', buffering=0)),
            stack.enter_context(os.fdopen(write, 'wb', buffering=0)))


class ReportReader:
    def __init__(self, pipe, child):
        self.pipe = pipe
        self.child = child
        self.pending = b''

    def frame(self):
        deadline = time.monotonic() + 5
        while b'\n' not in self.pending:
            ready, _, _ = select.select([self.pipe], [], [], max(0, deadline - time.monotonic()))
            if not ready:
                raise AssertionError('timed out waiting for one owned child frame')
            if len(self.pending) >= MAX_FRAME:
                raise AssertionError('owned child exceeded the frame limit')
            chunk = self.pipe.read(min(256, MAX_FRAME - len(self.pending)))
            if not chunk:
                _, error = self.child.communicate(timeout=2)
                raise AssertionError(f'owned child output ended early: {error.decode(errors="replace")}')
            self.pending += chunk
        line, _, self.pending = self.pending.partition(b'\n')
        return line + b'\n'


class OwnedPairProtocolTest(unittest.TestCase):
    def child(self, stack, role, key):
        key_in, key_out = managed_pipe(stack)
        report_in, report_out = managed_pipe(stack)
        control_in, control_out = managed_pipe(stack)
        inherited = tuple(pipe.fileno() for pipe in (key_in, report_out, control_in))
        source = Path(__file__).resolve().parent
        fixtures = ('.', 'sweep_peer_endpoint.py', 'owned_sweep_attestation.py')
        literals = ' '.join(f'(literal {json.dumps(str(source / name))})' for name in fixtures)
        policy = sandbox_fixture.SandboxPipeTest.strict + f'\n(allow file-read-data {literals})'
        program = f'import sys; sys.path.insert(0, {str(source)!r})\n' + BOOTSTRAP
        child = subprocess.Popen(
            [str(sandbox_fixture.SANDBOX), '-p', policy,
             sys.executable, '-I', '-B', '-c', program, role, *BINDING, SESSIONS[role],
             *map(str, inherited)],
            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            pass_fds=inherited, start_new_session=True, cwd=source, env={'PATH': '/usr/bin:/bin'},
        )
        stack.callback(self.reap, child)
        for pipe in (key_in, report_out, control_in):
            pipe.close()
        self.send(key_out, key)
        return child, ReportReader(report_in, child), control_out

    def send(self, pipe, data):
        self.assertEqual(pipe.write(data), len(data))
        pipe.close()

    @staticmethod
    def reap(child):
        if child.poll() is None:
            child.kill()
        child.communicate(timeout=5)
        child.stdout.close()
        child.stderr.close()

    def test_owned_roles_release_and_reciprocal_tuple(self):
        sandbox_fixture.SandboxPipeTest.setUpClass()
        with ExitStack() as stack:
            started = time.monotonic_ns()
            keys = {role: secrets.token_bytes(32) for role in SESSIONS}
            roles = {role: self.child(stack, role, keys[role]) for role in SESSIONS}
            # Only PIDs, signed reports and transport are real in this fixture.
            processes = {role: Process(child.pid, (1760000000, i))
                         for i, (role, (child, _, _)) in enumerate(roles.items())}
            pair = Pair(run=BINDING[0], plan_sha=BINDING[1], driver_sha=BINDING[2],
                        processes=processes, keys=keys, started_ns=started)
            for role, (_, reports, _) in roles.items():
                pair.receive(role, reports.frame(), time.monotonic_ns())
            pair.receive('host', roles['host'][1].frame(), time.monotonic_ns())
            self.assertEqual(select.select([roles['peer'][1].pipe], [], [], 0)[0], [])

            listener = Tcp('1001', 'IPv4', 'LISTEN', LISTEN)
            accepted = Tcp('1002', 'IPv4', 'ESTABLISHED', LISTEN, SOURCE)
            outgoing = Tcp('2001', 'IPv4', 'ESTABLISHED', SOURCE, LISTEN)
            host_before = Observation(processes['host'], time.monotonic_ns(), True, (listener,))
            offer = issue(pair, host_before, keys['peer'], now_ns=time.monotonic_ns())
            self.send(roles['peer'][2], offer)
            pair.receive('peer', roles['peer'][1].frame(), time.monotonic_ns())
            self.send(roles['host'][2], b'fixture-joined\n')
            pair.receive('host', roles['host'][1].frame(), time.monotonic_ns())

            host = Observation(processes['host'], time.monotonic_ns(), True, (listener, accepted))
            peer = Observation(processes['peer'], time.monotonic_ns(), True, (outgoing,))
            host_after = replace(host, observed_ns=time.monotonic_ns())
            now = time.monotonic_ns()
            with self.assertRaisesRegex(ValueError, 'Reciprocal owned TCP tuple'):
                pair.confirm_join(host, replace(peer, sockets=()), host_after, now_ns=now)
            receipt = pair.confirm_join(host, peer, host_after, now_ns=now)
            self.assertEqual(receipt['owned_pids'], {role: info[0].pid for role, info in roles.items()})
            self.assertEqual(receipt['role_sessions'], SESSIONS)
            self.assertEqual((receipt['listener_port'], receipt['peer_source_port']), (LISTEN[1], SOURCE[1]))
            self.assertFalse(receipt['gameplay_acceptance'])
            for child, reports, _ in roles.values():
                output, error = child.communicate(timeout=5)
                self.assertEqual((child.returncode, output, error), (0, b'', b''))
                self.assertEqual(reports.pending, b'')
                self.assertEqual(reports.pipe.read(), b'')


if __name__ == '__main__':
    unittest.main()
