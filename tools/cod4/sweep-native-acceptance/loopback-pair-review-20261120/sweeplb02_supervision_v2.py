"""Descriptor and process-group supervision for inert sweep launcher fixtures."""

from contextlib import ExitStack, contextmanager
import json
import os
from pathlib import Path
import re
import signal
import stat
import subprocess
import sys
import time


ROLES = ('host', 'peer')
LEAVES = ('bridge', 'host', 'peer', 'host-evidence', 'peer-evidence',
          'host-native-scratch', 'peer-native-scratch')
DIR_FLAGS = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
NEW_FILE = os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW
WAIT_FLAGS = os.WEXITED | os.WNOWAIT | os.WNOHANG
FIXTURE_BOOTSTRAP = """
import os, sys
directory, gate = map(int, sys.argv[1:3])
os.fchdir(directory)
os.close(directory)
approved = os.read(gate, 1)
os.close(gate)
if approved != b'+':
    raise SystemExit(125)
exec(compile(sys.argv[3], '<inert sweep fixture>', 'exec'))
"""


def require(condition, message):
    if not condition:
        raise ValueError(message)


def identity(info):
    require(stat.S_ISDIR(info.st_mode) and info.st_uid == os.geteuid()
            and not info.st_mode & 0o022, 'Directory not privately controlled')
    return [info.st_dev, info.st_ino]


def directory_ids(root):
    return {name: identity((root / name).lstat()) for name in ('.', *LEAVES)}


@contextmanager
def directories(root, ids, open_read02):
    """Reuse the pinned read02 component-by-component open and retain all fds."""
    with ExitStack() as stack:
        root_fd = stack.enter_context(open_read02(root, ids['.']))
        handles = {'.': root_fd}
        for name in LEAVES:
            fd = os.open(name, DIR_FLAGS, dir_fd=root_fd)
            stack.callback(os.close, fd)
            require(identity(os.fstat(fd)) == ids[name], f'Private directory replaced: {name}')
            handles[name] = fd
        yield handles


def assert_named_directories(root, ids, open_read02):
    with directories(root, ids, open_read02):
        pass


def fresh(directory, name, value):
    with os.fdopen(os.open(name, NEW_FILE, 0o600, dir_fd=directory), 'w') as out:
        out.write(value)


def exists(directory, name):
    try:
        os.stat(name, dir_fd=directory, follow_symlinks=False)
    except FileNotFoundError:
        return False
    return True


def read_record(bridge, name, not_before):
    flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK
    with os.fdopen(os.open(name, flags, dir_fd=bridge), 'rb') as stream:
        info = os.fstat(stream.fileno())
        birth = getattr(info, 'st_birthtime', None)
        require(stat.S_ISREG(info.st_mode) and info.st_nlink == 1 and info.st_uid == os.geteuid()
                and not info.st_mode & 0o022 and info.st_size <= 65536
                and birth is not None and round(birth * 1_000_000_000) >= not_before
                and info.st_mtime_ns >= not_before,
                f'Invalid or stale bridge record: {name}')
        data = stream.read(65537)
        require(len(data) == info.st_size, f'Unstable bridge record: {name}')
        return data


def ready_record(bridge, not_before, run, plan_sha, identities, trusted_sessions,
                 owned_pids, decode, verify):
    """Route to readiness only with PID/session evidence from the owned channels."""
    try:
        require(set(trusted_sessions) == set(owned_pids) == set(ROLES)
                and all(type(p) is int and p > 0 for p in owned_pids.values())
                and len(set(owned_pids.values())) == 2, 'Owned process evidence missing')
        files = ('host-session.json', 'peer-session.json', 'port.json',
                 'host-world-rendered', 'peer-world-rendered', 'connections.json')
        records = {name: decode(read_record(bridge, name, not_before), name) for name in files}
        port_text = read_record(bridge, 'port.txt', not_before).decode('ascii')
        result = verify(identities, run, plan_sha, port_text, records)
        connections = records['connections.json']
        require(connections.get('owned_pids') == owned_pids
                and connections.get('role_sessions') == trusted_sessions
                and type(connections.get('listener_port')) is int
                and connections['listener_port'] == result['listener_port']
                and all(records[f'{role}-session.json']['qa_process_session'] == trusted_sessions[role]
                        for role in ROLES), 'Unbound connections provenance')
    except (OSError, ValueError, KeyError, TypeError):
        return False
    return True


def child_environment(scratch):
    return {'PATH': '/usr/bin:/bin', 'LANG': 'en_US.UTF-8', 'LC_ALL': 'en_US.UTF-8',
            'HOME': str(scratch), 'TMPDIR': str(scratch), 'TMP': str(scratch), 'TEMP': str(scratch)}


def console_unlocked(owner, uid, registry):
    return uid != 0 and owner == uid and re.findall(
        rb'^\s*"IOConsoleLocked"\s*=\s*(Yes|No)\s*$', registry, re.M) == [b'No']


def java_blockers(processes, *, owned_host=None, java_executable=None):
    blocked = []
    for row in os.fsdecode(processes).splitlines():
        pid, executable = row.strip().split(None, 1)
        require(pid.isascii() and pid.isdigit(), 'Malformed executable process listing')
        if Path(executable).name.casefold() not in ('java', 'javaw'):
            continue
        pid = int(pid)
        if (owned_host is not None and pid == owned_host.pid and executable == str(java_executable)
                and owned_host.live_leader()):
            continue
        blocked.append(pid)
    return blocked


def require_platform(awake, *, owned_host=None, java_executable=None):
    awake()
    registry = subprocess.check_output(['/usr/sbin/ioreg', '-l', '-w0', '-d', '1'], timeout=5)
    require(console_unlocked(os.stat('/dev/console').st_uid, os.getuid(), registry),
            'Active console ownership or unlock state unproven')
    processes = subprocess.check_output(['/bin/ps', '-axo', 'pid=,comm='], timeout=5)
    require(not java_blockers(processes, owned_host=owned_host, java_executable=java_executable),
            'Concurrent Java process present')


def live_group_members(group_id):
    raw = subprocess.check_output(['/bin/ps', '-axo', 'pid=,pgid=,stat='], timeout=2)
    members = set()
    for line in raw.splitlines():
        pid, group, status = line.split()
        if int(group) == group_id and not status.startswith(b'Z'):
            members.add(int(pid))
    return members


class OwnedGroup:
    """Keep the child's PID reserved with WNOWAIT until all group work ends."""

    def __init__(self, child):
        self.child = child
        self.pid = child.pid
        self.group_proved = False
        self.exit_code = None

    def exited(self):
        state = os.waitid(os.P_PID, self.pid, WAIT_FLAGS)
        return state is not None and state.si_pid == self.pid

    def live_leader(self):
        if self.exited():
            return False
        try:
            require(os.getsid(self.pid) == os.getpgid(self.pid) == self.pid,
                    'Owned leader lost its original session or group')
        except ProcessLookupError:
            if self.exited():
                return False
            raise
        return True

    def live_members(self):
        require(self.group_proved, 'Owned process group was never established')
        return live_group_members(self.pid) if self.exited() else {self.pid}

    def send(self, sig):
        require(self.group_proved, 'Owned process group was never established')
        if not self.exited() and self.live_leader():
            os.killpg(self.pid, sig)
        elif self.exited() and live_group_members(self.pid):
            # WNOWAIT retained the PID even after exit, and the original session
            # was confirmed before any target code could create a group member.
            os.killpg(self.pid, sig)

    def reap(self):
        if self.exited() and (not self.group_proved or not live_group_members(self.pid)):
            self.exit_code = self.child.wait(timeout=1)
        return self.exit_code


def cleanup(groups, term_seconds, poll_seconds):
    unresolved = {}
    errors = []
    for sig in (signal.SIGTERM, signal.SIGKILL):
        for role, group in groups.items():
            try:
                group.send(sig)
            except ProcessLookupError:
                pass
            except Exception as error:
                errors.append({'role': role, 'stage': sig.name, 'message': str(error)})
        end = time.monotonic() + term_seconds
        while time.monotonic() < end:
            quiet = True
            for role, group in groups.items():
                try:
                    quiet = (not group.live_members()) and quiet
                except Exception:
                    quiet = False
            if quiet:
                break
            time.sleep(poll_seconds)
    for role, group in groups.items():
        try:
            if group.reap() is None or not group.group_proved:
                unresolved[role] = 'Group clearance could not be established'
        except Exception as error:
            unresolved[role] = str(error)
    return errors, unresolved


def run_inert_pair(programs, *, root, fixture_parent, ids, open_read02, before_release=None,
                   readiness_check=None, startup_seconds=.4, absolute_seconds=1,
                   term_seconds=.4, poll_seconds=.015):
    """Run only fixed-interpreter Python fixtures under the project's fixture parent."""
    require(root.parent == fixture_parent and root.name.startswith('supervision-v2-fixture-'),
            'Fixture root required')
    require(set(programs) == set(ROLES), 'Two inert fixture programs required')
    require(0 < poll_seconds < term_seconds <= 5 and 0 < startup_seconds <= absolute_seconds <= 10,
            'Bounded fixture timing required')
    groups = {}
    failure = None
    ready = False
    reason = None
    with directories(root, ids, open_read02) as handles:
        bridge = handles['bridge']
        require(os.listdir(bridge) == ['plan.json'], 'Fresh bound bridge required')
        try:
            for role in ROLES:
                assert_named_directories(root, ids, open_read02)
                gate, release = os.pipe()
                try:
                    log = os.open(f'{role}-watchdog.log', NEW_FILE, 0o600, dir_fd=handles['.'])
                    with os.fdopen(log, 'wb') as out:
                        child = subprocess.Popen(
                            [sys.executable, '-I', '-B', '-c', FIXTURE_BOOTSTRAP,
                             str(handles[role]), str(gate), programs[role]],
                            pass_fds=(handles[role], gate), start_new_session=True,
                            stdout=out, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
                            env=child_environment(root / f'{role}-native-scratch'))
                    group = groups[role] = OwnedGroup(child)
                    require(group.live_leader(), 'Owned gate process exited before proof')
                    group.group_proved = True
                    if before_release:
                        before_release(role)
                    assert_named_directories(root, ids, open_read02)
                    os.write(release, b'+')
                finally:
                    os.close(gate)
                    os.close(release)
            started = time.monotonic()
            while True:
                assert_named_directories(root, ids, open_read02)
                if any(group.exited() for group in groups.values()):
                    reason = 'owned_leader_exited'
                    break
                elapsed = time.monotonic() - started
                if elapsed >= absolute_seconds:
                    reason = 'absolute_deadline'
                    break
                if not ready and elapsed >= startup_seconds:
                    reason = 'startup_deadline'
                    break
                if not ready and readiness_check:
                    ready = readiness_check(bridge, {role: group.pid for role, group in groups.items()})
                time.sleep(poll_seconds)
        except BaseException as error:
            failure = error
        errors, unresolved = cleanup(groups, term_seconds, poll_seconds)
        result = {'failure': repr(failure) if failure else None, 'stop_reason': reason,
                  'connections_ready': ready,
                  'roles': {role: {'pid': group.pid, 'exit_code': group.exit_code}
                            for role, group in groups.items()},
                  'cleanup_errors': errors, 'unresolved_roles': unresolved}
        fresh(handles['.'], 'pair-watchdog-result.json', json.dumps(result, sort_keys=True) + '\n')
        if isinstance(failure, (KeyboardInterrupt, SystemExit)):
            raise failure
        return result
