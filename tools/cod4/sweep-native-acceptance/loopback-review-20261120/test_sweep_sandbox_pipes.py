"""Inert, no-network sandbox-exec tests of inherited descriptor transport."""

import hashlib
import os
from pathlib import Path
import subprocess
import sys
import unittest


PROJECT = Path(__file__).resolve().parents[4]
SANDBOX = Path('/usr/bin/sandbox-exec')
READ02 = PROJECT / 'tools/cod4/legacy-native-acceptance/current_world_read02.py'
READ02_SHA = '0efcfedb3f92f93452dc87647af926b3cf62b67b29aaa060f59ef500274a5943'
CHALLENGE = b'fixture-nonce'
DIRECT = 'os.write(out, os.read(inp, 64))'
NAMED = ("inp = os.open('/dev/fd/' + str(inp), os.O_RDONLY)\n"
         "out = os.open('/dev/fd/' + str(out), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)\n" + DIRECT)


class SandboxPipeTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        source = READ02.read_bytes()
        if hashlib.sha256(source).hexdigest() != READ02_SHA:
            raise ValueError('Pinned read02 source changed')
        namespace = {'__name__': 'read02_reference', '__file__': str(READ02)}
        exec(compile(source, str(READ02), 'exec'), namespace)
        cls.strict = namespace['file_policy'](
            writable=[], readable_dirs=[Path(sys.base_prefix), Path('/System'), Path('/usr/lib'), Path('/private/etc')],
            readable_files=[Path('/'), SANDBOX],
        ).replace('(allow file-write* )', '') + '\n(deny network*)'

    def observe(self, program, policy):
        inp, send = os.pipe()
        recv, out = os.pipe()
        descriptors = {inp, send, recv, out}
        try:
            os.write(send, CHALLENGE)
            os.close(send)
            descriptors.remove(send)
            child = 'import os,sys\ninp,out = map(int,sys.argv[1:])\n' + program
            command = [str(SANDBOX), '-p', policy, sys.executable, '-I', '-B', '-c', child, str(inp), str(out)]
            result = subprocess.run(command, stdin=subprocess.DEVNULL, capture_output=True,
                                    pass_fds=(inp, out), timeout=5, cwd=PROJECT)
            os.close(out)
            descriptors.remove(out)
            return result, os.read(recv, 64)
        finally:
            for fd in descriptors:
                os.close(fd)

    def test_direct_fd_survives_restricted_wrapper(self):
        result, data = self.observe(DIRECT, self.strict)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(data, CHALLENGE)
        self.assertFalse(result.stdout)

    def test_named_descriptor_open_fails_in_restricted_policy(self):
        result, data = self.observe(NAMED, self.strict)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn(b"PermissionError", result.stderr)
        self.assertIn(b"/dev/fd/", result.stderr)
        self.assertEqual(data, b'')

    def test_named_descriptor_open_works_without_file_restrictions(self):
        result, data = self.observe(NAMED, '(version 1) (allow default) (deny network*)')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(data, CHALLENGE)


if __name__ == '__main__':
    unittest.main()
