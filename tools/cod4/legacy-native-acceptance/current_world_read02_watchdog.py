"""External bound for one child created here; never attaches to an existing PID.

The future private-instance launcher must validate its paths, hashes and Java args
before calling run_owned. This module performs no game setup or world loading.
"""
from __future__ import annotations
from contextlib import contextmanager
import json
import os
from pathlib import Path
import signal
import stat
import subprocess
import time


def _fresh(directory: int, name: str, value: str) -> None:
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW
    with os.fdopen(os.open(name, flags, 0o600, dir_fd=directory), 'w', encoding='utf-8') as out:
        out.write(value)


@contextmanager
def open_bound_directory(path: Path, identity: list[int]):
    """Open every path component without following symlinks."""
    if not path.is_absolute() or '..' in path.parts:
        raise ValueError('Canonical absolute directory required')
    flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
    fd = os.open(path.anchor, flags)
    try:
        for part in path.parts[1:]:
            child = os.open(part, flags, dir_fd=fd)
            os.close(fd)
            fd = child
        if directory_identity(os.fstat(fd)) != identity:
            raise ValueError('Reviewed directory identity changed')
        yield fd
    finally:
        os.close(fd)


def directory_identity(info):
    if not stat.S_ISDIR(info.st_mode):
        raise ValueError('Private path is not a directory')
    return [info.st_dev, info.st_ino]


def _exists(directory: int, name: str) -> bool:
    try:
        os.stat(name, dir_fd=directory, follow_symlinks=False)
    except FileNotFoundError:
        return False
    return True


def _controller_record(directory: int):
    flags = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK
    try:
        with os.fdopen(os.open('controller-start.json', flags, dir_fd=directory),
                       'r', encoding='utf-8') as handle:
            info = os.fstat(handle.fileno())
            if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
                raise ValueError('Invalid controller marker file')
            return json.loads(handle.read(65536))
    except (json.JSONDecodeError, FileNotFoundError):
        return None


def controller_ready(marker: object, *, instance: Path, pid: int) -> bool:
    """Only this launch's controller can switch the watchdog to runtime timing."""
    return (isinstance(marker, dict) and marker.get('instance') == str(instance)
            and type(marker.get('pid')) is int and marker['pid'] == pid)


def run_owned(argv: list[str], *, instance: Path, evidence: Path,
              instance_identity: list[int], evidence_identity: list[int],
              startup_seconds: float = 240, runtime_seconds: float = 300,
              absolute_seconds: float = 600, save_grace_seconds: float = 60,
              term_grace_seconds: float = 15, poll_seconds: float = .25) -> dict:
    """Launch exactly one fresh process group and bound even a blocked game tick.

    Evidence must be a fresh leaf created by the validated caller. Normal exit is
    recorded separately from native-save proof, which the later verifier checks.
    """
    with open_bound_directory(instance, instance_identity), open_bound_directory(evidence, evidence_identity) as fd:
        return _run_bound(argv, instance, instance_identity, evidence, evidence_identity, fd,
                          startup_seconds, runtime_seconds, absolute_seconds,
                          save_grace_seconds, term_grace_seconds, poll_seconds)


def _run_bound(argv, instance, instance_identity, evidence, evidence_identity, fd,
               startup_seconds, runtime_seconds, absolute_seconds,
               save_grace_seconds, term_grace_seconds, poll_seconds):
    if not argv or not all(x > 0 for x in (startup_seconds, runtime_seconds,
                                           absolute_seconds, save_grace_seconds,
                                           term_grace_seconds, poll_seconds)):
        raise ValueError('Positive finite budgets and an explicit command required')
    import math
    if not all(math.isfinite(x) for x in (startup_seconds, runtime_seconds,
                                         absolute_seconds, save_grace_seconds,
                                         term_grace_seconds, poll_seconds)):
        raise ValueError('Finite budgets required')
    for name in ('watchdog-start.json', 'watchdog-result.json', 'external-stop-request.txt',
                 'stop-client.txt', 'controller-start.json', 'watchdog-client.log'):
        if _exists(fd, name):
            raise FileExistsError(f'Fresh evidence required: {name}')
    start = time.monotonic()
    ready_at = requested_at = term_at = None
    forced = False
    reason = None
    log_flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW
    with os.fdopen(os.open('watchdog-client.log', log_flags, 0o600, dir_fd=fd), 'wb') as log, \
            open_bound_directory(instance, instance_identity), open_bound_directory(evidence, evidence_identity):
        child = subprocess.Popen(argv, cwd=instance, stdout=log, stderr=subprocess.STDOUT,
                                 stdin=subprocess.DEVNULL, start_new_session=True)
        # start_new_session makes this owned child the new process-group leader.
        # Never accept an external PID, scan processes, or signal user instances.
        def signal_owned(sig: int) -> None:
            if child.poll() is None:
                try:
                    if os.getpgid(child.pid) != child.pid:
                        raise RuntimeError('Owned child group identity changed')
                    os.killpg(child.pid, sig)
                except ProcessLookupError:
                    pass  # The owned child can exit between poll and signal.
        try:
            _fresh(fd, 'watchdog-start.json', json.dumps({
                'pid': child.pid, 'instance': str(instance), 'startup_seconds': startup_seconds,
                'runtime_seconds': runtime_seconds, 'absolute_seconds': absolute_seconds,
                'save_grace_seconds': save_grace_seconds, 'term_grace_seconds': term_grace_seconds,
                'existing_process_attached': False}) + '\n')
            while child.poll() is None:
                now = time.monotonic()
                if ready_at is None:
                    marker = _controller_record(fd)
                    if controller_ready(marker, instance=instance, pid=child.pid):
                        ready_at = now
                if requested_at is None:
                    if now - start >= absolute_seconds:
                        reason = 'absolute_deadline'
                    elif ready_at is None and now - start >= startup_seconds:
                        reason = 'startup_deadline'
                    elif ready_at is not None and now - ready_at >= runtime_seconds:
                        reason = 'runtime_deadline'
                    elif _exists(fd, 'stop-client.txt'):
                        reason = 'internal_controller_stop'
                    if reason:
                        requested_at = now
                        if not _exists(fd, 'external-stop-request.txt'):
                            _fresh(fd, 'external-stop-request.txt', reason + '\n')
                        if not _exists(fd, 'stop-client.txt'):
                            try:
                                _fresh(fd, 'stop-client.txt', 'External normal shutdown request\n')
                            except FileExistsError:
                                pass  # Private controller may create it concurrently.
                elif term_at is None and now - requested_at >= save_grace_seconds:
                    signal_owned(signal.SIGTERM)
                    term_at = now
                    forced = True
                elif term_at is not None and now - term_at >= term_grace_seconds:
                    signal_owned(signal.SIGKILL)
                    forced = True
                    break
                time.sleep(poll_seconds)
            code = child.wait(timeout=max(5, term_grace_seconds))
        except BaseException:
            # Never abandon a child because a marker is malformed or disk I/O fails.
            signal_owned(signal.SIGTERM)
            try:
                child.wait(timeout=term_grace_seconds)
            except subprocess.TimeoutExpired:
                signal_owned(signal.SIGKILL)
                child.wait(timeout=5)
            raise
    result = {'pid': child.pid, 'exit_code': code, 'elapsed_seconds': time.monotonic() - start,
              'stop_reason': reason, 'forced_signal_used': forced,
              'controller_ready_observed': ready_at is not None,
              'normal_exit_without_forced_signal': code == 0 and not forced,
              'native_save_verified': False, 'gameplay_acceptance': False}
    _fresh(fd, 'watchdog-result.json', json.dumps(result, indent=2) + '\n')
    return result
