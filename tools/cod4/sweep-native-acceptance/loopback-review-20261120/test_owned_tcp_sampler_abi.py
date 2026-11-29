"""Test a Darwin sampler in the actual parent process, without creating sockets."""

from ctypes import CDLL, POINTER, Structure, byref, c_char, c_int, c_size_t, c_uint16, c_uint64, get_errno
from dataclasses import replace
import os
from pathlib import Path
import select
import subprocess
import sys
import time
import unittest

from owned_sweep_attestation import Observation, Process, Tcp


class DarwinRow(Structure):
    _fields_ = [
        ('id', c_char * 33), ('family', c_int), ('state', c_int),
        ('local', c_char * 46), ('remote', c_char * 46),
        ('local_port', c_uint16), ('remote_port', c_uint16),
    ]

    def to_tcp(self):
        family = {2: 'IPv4', 30: 'IPv6'}[self.family]
        if not 0 <= self.state <= 10:
            raise ValueError('unknown Darwin TCP state')
        state = {1: 'LISTEN', 4: 'ESTABLISHED'}.get(self.state, 'OTHER')
        remote = self.remote.decode('ascii'), self.remote_port
        if state == 'LISTEN':
            if remote != ({'IPv4': '0.0.0.0', 'IPv6': '::'}[family], 0):
                raise ValueError('listener has a nonempty remote address')
            remote = None
        return Tcp(self.id.decode('ascii'), family, state, (self.local.decode('ascii'), self.local_port), remote)


class ParentSampler:
    def __init__(self, library):
        self.birth = library.sweep_fixture_capture_birth
        self.birth.argtypes = [c_int, POINTER(c_uint64)]
        self.birth.restype = c_int
        self.tcp = library.sweep_observe_owned_tcp
        self.tcp.argtypes = [c_int, c_uint64, c_uint64, POINTER(DarwinRow), c_size_t, POINTER(c_size_t)]
        self.tcp.restype = c_int

    def capture(self, pid):
        birth = (c_uint64 * 2)()
        if self.birth(pid, birth) != 0:
            error = get_errno()
            raise OSError(error, os.strerror(error))
        return Process(pid, tuple(birth))

    def observe(self, process):
        rows = (DarwinRow * 4096)()
        written = c_size_t()
        if self.tcp(process.pid, *process.birth, rows, len(rows), byref(written)) != 0:
            error = get_errno()
            raise OSError(error, os.strerror(error))
        if written.value > len(rows):
            raise ValueError('invalid Darwin socket row count')
        return Observation(process, time.monotonic_ns(), True, tuple(row.to_tcp() for row in rows[:written.value]))


class SamplerTest(unittest.TestCase):
    def test_direct_parent_uses_real_pid_and_birth(self):
        probe = ParentSampler(CDLL(sys.argv[1], use_errno=True))
        cmd = [sys.executable, '-I', '-B', '-c', 'import os; os.write(1, b"+"); os.read(0, 1)']
        with subprocess.Popen(cmd, start_new_session=True, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                              stderr=subprocess.PIPE, cwd=Path(__file__).resolve().parent,
                              env={'PATH': '/usr/bin:/bin'}) as child:
            try:
                assert child.stdin is not None and child.stdout is not None
                self.assertEqual(select.select([child.stdout], [], [], 5)[0], [child.stdout])
                self.assertEqual(child.stdout.read(1), b'+')
                process = probe.capture(child.pid)
                self.assertEqual(process.pid, child.pid)
                self.assertGreater(process.birth[0], 0)
                before = time.monotonic_ns()
                observation = probe.observe(process)
                self.assertEqual(observation.process, process)
                self.assertTrue(observation.complete)
                self.assertGreaterEqual(observation.observed_ns, before)
                self.assertEqual(observation.sockets, ())
                with self.assertRaises(PermissionError):
                    probe.capture(os.getpid())
                with self.assertRaises(PermissionError):
                    probe.observe(replace(process, birth=(process.birth[0] + 1, process.birth[1])))
                child.stdin.close()
                self.assertEqual(child.wait(timeout=5), 0)
                with self.assertRaises(PermissionError):
                    probe.capture(child.pid)
                with self.assertRaises(PermissionError):
                    probe.observe(process)
            finally:
                if child.poll() is None:
                    child.kill()
                    child.wait(timeout=5)

    def test_mapping_preserves_unsuitable_addresses(self):
        wildcard = DarwinRow(b'a123', 2, 1, b'0.0.0.0', b'0.0.0.0', 43175, 0)
        mapped = DarwinRow(b'a124', 30, 4, b'::ffff:127.0.0.1', b'::ffff:127.0.0.1', 43175, 57801)
        self.assertEqual(wildcard.to_tcp(), Tcp('a123', 'IPv4', 'LISTEN', ('0.0.0.0', 43175)))
        self.assertEqual(mapped.to_tcp(), Tcp('a124', 'IPv6', 'ESTABLISHED', ('::ffff:127.0.0.1', 43175),
                                              ('::ffff:127.0.0.1', 57801)))
        wildcard.remote_port = 1
        with self.assertRaisesRegex(ValueError, 'nonempty remote'):
            wildcard.to_tcp()


if __name__ == '__main__':
    if len(sys.argv) != 2:
        raise SystemExit('Expected only a path to the detached fixture library')
    unittest.main(argv=[sys.argv[0], '-v'])
