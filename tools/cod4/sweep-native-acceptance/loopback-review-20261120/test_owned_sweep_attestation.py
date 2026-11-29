"""Synthetic transcript checks and one inert inherited-pipe round trip."""

from dataclasses import replace
import hashlib
import hmac
import os
import subprocess
import sys
import unittest

from owned_sweep_attestation import LOOPBACK, Observation, Pair, Process, Tcp


RUN, PLAN, JAR = 'sweeplb99', 'f' * 64, 'a' * 64
SESSIONS = {'host': '3ad8c709-8567-4525-9182-9dbca58df67a',
            'peer': '6bf0bfe5-2082-4906-91fb-d7bb8f989ab1'}
KEYS = {'host': b'h' * 32, 'peer': b'p' * 32}
PROCESSES = {'host': Process(8127, (1760000000, 1)), 'peer': Process(8128, (1760000000, 2))}
LISTEN, SOURCE = (LOOPBACK, 43175), (LOOPBACK, 57801)
LISTENER = Tcp('1001', 'IPv4', 'LISTEN', LISTEN)
ACCEPTED = Tcp('1002', 'IPv4', 'ESTABLISHED', LISTEN, SOURCE)
OUTGOING = Tcp('2001', 'IPv4', 'ESTABLISHED', SOURCE, LISTEN)


def make_frame(role, seq, stage, *, key=None, pid=None, plan=PLAN, jar=JAR, session=None,
               listen=('-', 0), peer=('-', 0), channel='-'):
    fields = ('DSWEEP1', RUN, plan, jar, role, pid or PROCESSES[role].pid, session or SESSIONS[role],
              seq, stage, *listen, *peer, channel)
    body = '\t'.join(map(str, fields)).encode()
    tag = hmac.digest(key or KEYS[role], body, hashlib.sha256).hex().encode()
    return body + b'\t' + tag + b'\n'


class AttestationTest(unittest.TestCase):
    def setUp(self):
        self.pair = Pair(run=RUN, plan_sha=PLAN, driver_sha=JAR,
                         processes=PROCESSES, keys=KEYS, started_ns=10)
        self.pre = Observation(PROCESSES['host'], 16, True, (LISTENER,))
        self.host = Observation(PROCESSES['host'], 24, True, (LISTENER, ACCEPTED))
        self.peer = Observation(PROCESSES['peer'], 25, True, (OUTGOING,))
        self.after = replace(self.host, observed_ns=26)

    def hello(self):
        self.pair.receive('host', make_frame('host', 0, 'hello'), 11)
        self.pair.receive('peer', make_frame('peer', 0, 'hello'), 12)

    def listener(self):
        self.hello()
        self.pair.receive('host', make_frame('host', 1, 'listen', listen=LISTEN, channel='12-de'), 13)

    def release_peer(self):
        self.listener()
        self.assertEqual(self.pair.permit_endpoint(self.pre, now_ns=17), LISTEN)

    def joined(self, *, peer=SOURCE):
        self.release_peer()
        self.pair.receive('host', make_frame('host', 2, 'join', listen=LISTEN, peer=SOURCE,
                                            channel='12-de'), 20)
        self.pair.receive('peer', make_frame('peer', 1, 'join', listen=LISTEN, peer=peer,
                                            channel='ff-12'), 21)

    def test_full_provenance_with_two_ended_kernel_tuple(self):
        self.joined()
        receipt = self.pair.confirm_join(self.host, self.peer, self.after, now_ns=27)
        self.assertEqual(receipt['status'], 'ATTESTED_TCP_TUPLE_ONLY')
        self.assertEqual(receipt['owned_pids'], {role: p.pid for role, p in PROCESSES.items()})
        self.assertEqual(receipt['role_sessions'], SESSIONS)
        self.assertEqual((receipt['listener_port'], receipt['peer_source_port']), (43175, 57801))
        self.assertFalse(receipt['gameplay_acceptance'])

    def test_frame_cannot_cross_roles_or_replay_under_rotated_attempt_key(self):
        host_hello = make_frame('host', 0, 'hello')
        with self.assertRaisesRegex(ValueError, 'authentication failed'):
            self.pair.receive('peer', host_hello, 11)
        rotated = Pair(run=RUN, plan_sha=PLAN, driver_sha=JAR, processes=PROCESSES,
                       keys=KEYS | {'host': b's' * 32}, started_ns=10)
        with self.assertRaisesRegex(ValueError, 'authentication failed'):
            rotated.receive('host', host_hello, 11)
        with self.assertRaisesRegex(ValueError, 'authentication failed'):
            self.pair.receive('host', host_hello.replace(b'sweeplb99', b'sweeplb98'), 11)

    def test_wrong_pid_plan_or_artifact_even_with_valid_authenticator(self):
        for override in ({'pid': 8129}, {'plan': '2' * 64}, {'jar': '9' * 64}):
            with self.subTest(override=override):
                with self.assertRaisesRegex(ValueError, 'differs from owned process or attempt'):
                    self.pair.receive('host', make_frame('host', 0, 'hello', **override), 11)

    def test_duplicate_stale_or_oversize_frame(self):
        for raw, when, error in (
            (make_frame('host', 0, 'hello'), 9, 'Frame time'),
            (b'a' * 780 + b'\n', 11, 'frame size'),
            (make_frame('host', 0, 'hello')[:-1], 11, 'frame size'),
        ):
            with self.subTest(error=error):
                with self.assertRaisesRegex(ValueError, error):
                    self.pair.receive('host', raw, when)
        self.hello()
        with self.assertRaisesRegex(ValueError, 'Duplicate or out-of-order'):
            self.pair.receive('host', make_frame('host', 0, 'hello'), 13)

    def test_session_cannot_change_or_be_shared(self):
        self.pair.receive('host', make_frame('host', 0, 'hello'), 11)
        with self.assertRaisesRegex(ValueError, 'share a process session'):
            self.pair.receive('peer', make_frame('peer', 0, 'hello', session=SESSIONS['host']), 12)
        with self.assertRaisesRegex(ValueError, 'Process session changed'):
            self.pair.receive('host', make_frame('host', 1, 'listen', session=SESSIONS['peer'],
                                                listen=LISTEN, channel='aa'), 13)

    def test_own_process_and_fresh_complete_listing_required_before_release(self):
        self.listener()
        for sample in (
            replace(self.pre, process=PROCESSES['peer']),
            replace(self.pre, process=replace(PROCESSES['host'], birth=(1760000000, 4))),
            replace(self.pre, observed_ns=12),
            replace(self.pre, observed_ns=18),
            replace(self.pre, complete=False),
        ):
            with self.subTest(sample=sample):
                with self.assertRaisesRegex(ValueError, 'Incomplete, stale or foreign'):
                    self.pair.permit_endpoint(sample, now_ns=17)

    def test_no_zero_wildcard_ipv6_or_multiple_listener(self):
        self.listener()
        for socket_rows in (
            (), (replace(LISTENER, local=('0.0.0.0', 43175)),),
            (replace(LISTENER, local=(LOOPBACK, 0)),),
            (replace(LISTENER, family='IPv6', local=('::1', 43175)),),
            (LISTENER, replace(LISTENER, socket_id='1003', local=(LOOPBACK, 43176))),
        ):
            with self.subTest(rows=socket_rows):
                with self.assertRaisesRegex(ValueError, 'Owned listener not independently observed'):
                    self.pair.permit_endpoint(replace(self.pre, sockets=socket_rows), now_ns=17)

    def test_join_requires_supervisor_release_and_same_host_channel(self):
        self.listener()
        frame = make_frame('host', 2, 'join', listen=LISTEN, peer=SOURCE, channel='aa')
        with self.assertRaisesRegex(ValueError, 'Join differs from authorised endpoint'):
            self.pair.receive('host', frame, 20)
        self.pair.permit_endpoint(self.pre, now_ns=17)
        with self.assertRaisesRegex(ValueError, 'Host replaced its native listener'):
            self.pair.receive('host', frame, 20)

    def test_reused_listener_id_at_same_port_fails_continuity(self):
        self.joined()
        swapped = replace(self.after, sockets=(replace(LISTENER, socket_id='9999'), ACCEPTED))
        with self.assertRaisesRegex(ValueError, 'Listener set changed'):
            self.pair.confirm_join(self.host, self.peer, swapped, now_ns=27)

    def test_missing_wrong_or_replaced_connection_fails_reciprocal_tuple(self):
        self.joined()
        for sample in (replace(self.peer, sockets=()),
                       replace(self.peer, sockets=(replace(OUTGOING, remote=(LOOPBACK, 43176)),)),
                       replace(self.peer, sockets=(replace(OUTGOING, socket_id=ACCEPTED.socket_id),))):
            with self.subTest(sample=sample):
                with self.assertRaisesRegex(ValueError, 'Reciprocal owned TCP tuple'):
                    self.pair.confirm_join(self.host, sample, self.after, now_ns=27)
        swapped = replace(self.after, sockets=(LISTENER, replace(ACCEPTED, socket_id='1009')))
        with self.assertRaisesRegex(ValueError, 'Reciprocal owned TCP tuple'):
            self.pair.confirm_join(self.host, self.peer, swapped, now_ns=27)

    def test_disagreeing_peer_source_and_unbracketed_samples(self):
        self.joined(peer=(LOOPBACK, 57802))
        with self.assertRaisesRegex(ValueError, 'source port'):
            self.pair.confirm_join(self.host, self.peer, self.after, now_ns=27)
        with self.assertRaisesRegex(ValueError, 'Unbracketed peer observation'):
            self.pair.confirm_join(self.host, replace(self.peer, observed_ns=27), self.after, now_ns=28)

    def test_inert_child_uses_only_passed_descriptors_and_own_pid(self):
        challenge, write_challenge = os.pipe()
        read_report, report = os.pipe()
        child_code = r"""
import hashlib,hmac,os,sys
rd,wr = map(int,sys.argv[1:3])
with open('/dev/fd/'+str(rd),'rb') as pipe: key=pipe.read()
assert len(key)==32
run,plan,jar,session=sys.argv[3:]
fields=('DSWEEP1',run,plan,jar,'host',str(os.getpid()),session,'0','hello','-','0','-','0','-')
body='\t'.join(fields).encode()
out=os.open('/dev/fd/'+str(wr),os.O_WRONLY|os.O_CREAT|os.O_TRUNC,0o600)
os.write(out,body+b'\t'+hmac.digest(key,body,hashlib.sha256).hex().encode()+b'\n')
os.close(out)
"""
        try:
            with subprocess.Popen([sys.executable, '-I', '-B', '-c', child_code, str(challenge),
                                   str(report), RUN, PLAN, JAR, SESSIONS['host']],
                                  pass_fds=(challenge, report), stdin=subprocess.DEVNULL,
                                  stdout=subprocess.PIPE, stderr=subprocess.PIPE) as child:
                os.write(write_challenge, KEYS['host'])
                os.close(write_challenge)
                write_challenge = None
                try:
                    output, error = child.communicate(timeout=4)
                except subprocess.TimeoutExpired:
                    child.kill()
                    child.wait()
                    raise
                self.assertEqual(child.returncode, 0, error.decode())
                self.assertEqual(output, b'')
                data = os.read(read_report, 768)
                attach = PROCESSES | {'host': replace(PROCESSES['host'], pid=child.pid),
                                      'peer': replace(PROCESSES['peer'], pid=child.pid + 1)}
                pair = Pair(run=RUN, plan_sha=PLAN, driver_sha=JAR,
                            processes=attach, keys=KEYS, started_ns=10)
                pair.receive('host', data, 11)
                self.assertNotIn(KEYS['host'], data)
                self.assertNotIn(KEYS['host'].hex().encode(), data)
        finally:
            for fd in (challenge, write_challenge, read_report, report):
                if fd is not None:
                    os.close(fd)


if __name__ == '__main__':
    unittest.main()
