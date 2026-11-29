"""One-shot offline wire contract for the supervisor's verified peer endpoint."""

import hashlib
import hmac

from owned_sweep_attestation import LOOPBACK, decimal, require


SCHEMA = 'DSWEEP1-PEER-ENDPOINT'
MAX_OFFER = 384


def authenticated(body, peer_key):
    require(type(peer_key) is bytes and len(peer_key) == 32, 'Expected the private peer key')
    key = hmac.digest(peer_key, SCHEMA.encode('ascii'), hashlib.sha256)
    return hmac.digest(key, body, hashlib.sha256).hex().encode('ascii')


def issue(pair, host_os, peer_key, *, now_ns):
    """Bind the one-time offer only after the owned host inventory passes."""
    require(type(peer_key) is bytes and len(peer_key) == 32, 'Expected the private peer key')
    address, port = pair.permit_endpoint(host_os, now_ns=now_ns)
    body = '\t'.join((SCHEMA, *pair.binding, str(pair.processes['peer'].pid), address, str(port))).encode('ascii')
    offer = body + b'\t' + authenticated(body, peer_key) + b'\n'
    require(len(offer) <= MAX_OFFER, 'Endpoint offer exceeds limit')
    return offer


def verify_offer(raw, *, binding, peer_pid, peer_key):
    """Validate one complete offer from the separately inherited supervisor pipe."""
    require(type(raw) is bytes and 0 < len(raw) <= MAX_OFFER and raw.endswith(b'\n'), 'Malformed endpoint offer')
    body, tab, tag = raw[:-1].rpartition(b'\t')
    require(tab and hmac.compare_digest(authenticated(body, peer_key), tag), 'Endpoint offer authentication failed')
    fields = body.decode('ascii').split('\t')
    require(len(fields) == 7 and tuple(fields[:5]) == (SCHEMA, *binding, str(peer_pid))
            and fields[5] == LOOPBACK, 'Endpoint offer differs from owned peer attempt')
    port = decimal(fields[6])
    require(0 < port <= 65535, 'Invalid endpoint offer port')
    return LOOPBACK, port
