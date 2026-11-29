"""Offline verification contract for owned sweep processes and TCP observations."""

from dataclasses import dataclass
import hashlib
import hmac
import re
from uuid import UUID


SCHEMA = 'DSWEEP1'
LOOPBACK = '127.0.0.1'
ROLES = ('host', 'peer')
STAGES = {'host': ('hello', 'listen', 'join'), 'peer': ('hello', 'join')}
MAX_FRAME = 768


def require(ok, message):
    if not ok:
        raise ValueError(message)


def sha256_hex(value):
    return isinstance(value, str) and re.fullmatch(r'[0-9a-f]{64}', value) is not None


def channel_id(value):
    return re.fullmatch(r'[0-9a-f][0-9a-f-]{0,127}', value) is not None


def decimal(value):
    require(re.fullmatch(r'0|[1-9][0-9]{0,9}', value), 'Noncanonical decimal')
    return int(value)


@dataclass(frozen=True)
class Process:
    pid: int
    birth: tuple[int, int]


@dataclass(frozen=True)
class Tcp:
    socket_id: str
    family: str
    state: str
    local: tuple[str, int]
    remote: tuple[str, int] | None = None


@dataclass(frozen=True)
class Observation:
    """Supplied by an independent supervisor-owned OS sampler, never the child pipe."""

    process: Process
    observed_ns: int
    complete: bool
    sockets: tuple[Tcp, ...]


@dataclass(frozen=True)
class Frame:
    session: str
    stage: str
    listen_port: int
    peer_port: int
    channel: str
    received_ns: int


class Pair:
    """No process, socket, file or readiness-marker I/O."""

    def __init__(self, *, run, plan_sha, driver_sha, processes, keys, started_ns):
        require(re.fullmatch(r'sweeplb[0-9]{2,25}', run), 'Invalid run')
        require(sha256_hex(plan_sha) and sha256_hex(driver_sha), 'Invalid plan or driver digest')
        require(set(processes) == set(keys) == set(ROLES), 'Exactly two owned role channels required')
        require(all(type(p.pid) is int and 0 < p.pid < 2**31
                    and len(p.birth) == 2 and all(type(n) is int for n in p.birth)
                    and p.birth[0] > 0 and 0 <= p.birth[1] < 1_000_000 for p in processes.values())
                and processes['host'].pid != processes['peer'].pid, 'Owned PID or birth mismatch')
        require(all(type(k) is bytes and len(k) == 32 for k in keys.values())
                and keys['host'] != keys['peer'], 'Independent channel keys required')
        require(type(started_ns) is int and started_ns >= 0, 'Invalid attempt time')
        self.binding = run, plan_sha, driver_sha
        self.processes = dict(processes)
        self._keys = dict(keys)
        self._frames = {role: [] for role in ROLES}
        self._started_ns = started_ns
        self._listener = None
        self._verified_at = None

    def receive(self, role, line, received_ns):
        """Role comes from the owned pipe, never the claimed frame."""
        require(role in ROLES and type(line) is bytes and 0 < len(line) <= MAX_FRAME
                and line.endswith(b'\n'), 'Invalid role or frame size')
        body, separator, tag = line[:-1].rpartition(b'\t')
        expected = hmac.digest(self._keys[role], body, hashlib.sha256).hex().encode('ascii')
        require(separator and hmac.compare_digest(expected, tag), 'Owned pipe authentication failed')
        fields = body.decode('ascii').split('\t')
        require(len(fields) == 14, 'Unexpected frame field count')
        (schema, run, plan_sha, driver_sha, claimed_role, pid, session, seq, stage,
         listen_addr, listen_port, peer_addr, peer_port, channel) = fields
        require(schema == SCHEMA and (run, plan_sha, driver_sha) == self.binding
                and claimed_role == role and decimal(pid) == self.processes[role].pid,
                'Frame differs from owned process or attempt')
        frames = self._frames[role]
        index = decimal(seq)
        require(index == len(frames) and index < len(STAGES[role]) and STAGES[role][index] == stage,
                'Duplicate or out-of-order frame')
        earlier = max((self._started_ns, *(f.received_ns for f in frames)))
        require(type(received_ns) is int and received_ns >= earlier, 'Frame time is out of order')
        parsed = UUID(session)
        require(str(parsed) == session and parsed.version == 4, 'Invalid process session')
        if frames:
            require(frames[0].session == session, 'Process session changed')
        other = self._frames['peer' if role == 'host' else 'host']
        require(not other or other[0].session != session, 'Roles share a process session')
        listen, peer = decimal(listen_port), decimal(peer_port)
        if stage == 'hello':
            require((listen_addr, listen, peer_addr, peer, channel) == ('-', 0, '-', 0, '-'),
                    'Hello carries an endpoint')
        else:
            require(listen_addr == LOOPBACK and 0 < listen <= 65535 and channel_id(channel),
                    'Invalid native listener endpoint')
            if stage == 'listen':
                require((peer_addr, peer) == ('-', 0), 'Listener declaration carries peer data')
            else:
                require(self._listener is not None and received_ns >= self._verified_at
                        and listen == self._listener.local[1] and peer_addr == LOOPBACK
                        and 0 < peer <= 65535 and peer != listen, 'Join differs from authorised endpoint')
                if role == 'host':
                    require(frames[1].channel == channel, 'Host replaced its native listener')
        frames.append(Frame(session, stage, listen, peer, channel, received_ns))

    def _check_observation(self, role, observed, earliest, now_ns):
        require(observed.complete is True and observed.process == self.processes[role]
                and type(observed.observed_ns) is type(now_ns) is int
                and earliest <= observed.observed_ns <= now_ns, 'Incomplete, stale or foreign OS observation')
        identifiers = [entry.socket_id for entry in observed.sockets]
        require(all(isinstance(s, str) and re.fullmatch(r'[1-9a-f][0-9a-f]{0,31}', s)
                    for s in identifiers) and len(identifiers) == len(set(identifiers)),
                'Missing or ambiguous OS socket identity')

    def permit_endpoint(self, host_os, *, now_ns):
        """Prove an endpoint is observable before the supervisor tells the peer."""
        host, peer = (self._frames[role] for role in ROLES)
        require(len(host) == 2 and len(peer) == 1 and self._listener is None, 'Endpoint stage not ready')
        self._check_observation('host', host_os, max(host[-1].received_ns, peer[-1].received_ns), now_ns)
        listeners = [entry for entry in host_os.sockets if entry.state == 'LISTEN']
        require(len(listeners) == 1 and listeners[0].family == 'IPv4'
                and listeners[0].local == (LOOPBACK, host[-1].listen_port)
                and listeners[0].remote is None, 'Owned listener not independently observed')
        self._listener, self._verified_at = listeners[0], now_ns
        return self._listener.local

    def confirm_join(self, host_before, peer_os, host_after, *, now_ns):
        """Bracket the peer observation with two stable host observations."""
        host, peer = (self._frames[role] for role in ROLES)
        require(len(host) == 3 and len(peer) == 2, 'Both join attestations required')
        after = max(host[-1].received_ns, peer[-1].received_ns)
        self._check_observation('host', host_before, after, now_ns)
        self._check_observation('peer', peer_os, after, now_ns)
        self._check_observation('host', host_after, after, now_ns)
        require(host_before.observed_ns <= peer_os.observed_ns <= host_after.observed_ns, 'Unbracketed peer observation')
        require(all([e for e in view.sockets if e.state == 'LISTEN'] == [self._listener]
                    for view in (host_before, host_after))
                and not any(e.state == 'LISTEN' for e in peer_os.sockets), 'Listener set changed after join')
        listen = self._listener.local
        require(host[-1].peer_port == peer[-1].peer_port, 'Stages disagree on peer source port')
        source = (LOOPBACK, peer[-1].peer_port)

        def matching(observed, local, remote):
            return [e for e in observed.sockets if e.state == 'ESTABLISHED'
                    and e.family == 'IPv4' and e.local == local and e.remote == remote]

        accepted, outgoing = matching(host_before, listen, source), matching(peer_os, source, listen)
        require(len(accepted) == len(outgoing) == 1 and matching(host_after, listen, source) == accepted
                and accepted[0].socket_id != outgoing[0].socket_id
                and outgoing[0].socket_id != self._listener.socket_id, 'Reciprocal owned TCP tuple not established')
        return {
            'status': 'ATTESTED_TCP_TUPLE_ONLY',
            'run': self.binding[0], 'plan_sha256': self.binding[1], 'driver_sha256': self.binding[2],
            'owned_pids': {role: self.processes[role].pid for role in ROLES},
            'role_sessions': {role: self._frames[role][0].session for role in ROLES},
            'listener_port': listen[1], 'peer_source_port': source[1],
            'gameplay_acceptance': False,
        }
