"""Check consistency of exported loopback bootstrap records, entirely offline."""

import argparse
import hashlib
import json
from pathlib import Path
import re
from uuid import UUID


ROLES = ("host", "peer")
JSON_RECORDS = (
    "host-session.json", "peer-session.json", "port.json",
    "host-world-rendered", "peer-world-rendered", "connections.json",
)


def require(condition, message):
    if not condition:
        raise ValueError(message)


def valid_uuid(value, *, version=None):
    if not isinstance(value, str):
        return False
    try:
        parsed = UUID(value)
    except ValueError:
        return False
    return str(parsed) == value and parsed.int != 0 and (
        version is None or parsed.version == version
    )


def valid_port(value):
    return (
        isinstance(value, str)
        and re.fullmatch(r"[1-9][0-9]{0,4}", value) is not None
        and int(value) <= 65535
    )


def decode_record(raw, name):
    def unique_fields(pairs):
        fields = dict(pairs)
        require(len(fields) == len(pairs), f"{name}: duplicate JSON fields")
        return fields

    result = json.loads(raw, object_pairs_hook=unique_fields)
    require(isinstance(result, dict), f"{name}: expected JSON object")
    return result


def checked_plan(raw, expected_run, expected_sha):
    require(re.fullmatch(r"sweeplb[0-9]{2,25}", expected_run), "Expected loopback run label")
    require(hashlib.sha256(raw).hexdigest() == expected_sha, "Plan SHA-256 mismatch")
    plan = decode_record(raw, "plan.json")
    require(plan.get("run") == expected_run, "Plan run mismatch")
    identities = {role: plan.get(f"{role}_uuid") for role in ROLES}
    require(all(valid_uuid(value) for value in identities.values()), "Invalid planned player UUID")
    require(identities["host"] != identities["peer"], "Planned player UUIDs coincide")
    return identities


def verify_records(identities, run, plan_sha, port_text, records):
    def record(name, role=None, session=None):
        data = records.get(name)
        require(isinstance(data, dict), f"{name}: missing or invalid record")
        require(data.get("run") == run and data.get("plan_sha256") == plan_sha,
                f"{name}: wrong run or plan")
        if role is not None:
            require(data.get("role") == role, f"{name}: wrong role")
        if session is not None:
            require(data.get("qa_process_session") == session, f"{name}: wrong session")
        return data

    sessions = {}
    for role in ROLES:
        session = record(f"{role}-session.json", role).get("qa_process_session")
        require(valid_uuid(session, version=4), f"{role}: invalid process session")
        sessions[role] = session
        record(f"{role}-world-rendered", role, session)
    require(sessions["host"] != sessions["peer"], "Host and peer process sessions coincide")

    endpoint = record("port.json", "host", sessions["host"])
    require(endpoint.get("bind_address") == "127.0.0.1", "Unexpected listen address")
    port = port_text.strip()
    require(valid_port(port) and endpoint.get("port") == port, "Invalid or mismatched listen port")

    players = record("connections.json").get("players")
    require(isinstance(players, list) and len(players) == 2
            and all(isinstance(player, dict) for player in players), "Expected two player records")
    resolved = {}
    for role in ROLES:
        matches = [player for player in players if player.get("uuid") == identities[role]]
        require(len(matches) == 1, f"{role}: wrong or duplicate player identity")
        player = matches[0]
        player_class = player.get("class")
        require(isinstance(player_class, str) and player_class.strip()
                and player_class != "net.minecraftforge.common.util.FakePlayer",
                f"{role}: invalid player class record")
        remote = player.get("remote")
        require(isinstance(remote, str), f"{role}: missing remote address")
        resolved[role] = remote

    require(re.fullmatch(r"local:\S+", resolved["host"]), "Host did not report a local channel")
    # The server observes the peer's client source port. It can differ from the listen port.
    peer_remote = re.fullmatch(r"[^/\s]*/127\.0\.0\.1:([0-9]{1,5})", resolved["peer"])
    require(peer_remote is not None and valid_port(peer_remote[1]),
            "Peer did not report an IPv4 loopback TCP source")
    return {
        "status": "CONSISTENT_BOOTSTRAP_RECORDS_ONLY",
        "run": run,
        "plan_sha256": plan_sha,
        "listener_port": int(port),
        "peer_source_port": int(peer_remote[1]),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("bridge", type=Path, help="Explicit bridge directory for the reviewed run")
    parser.add_argument("--run", required=True)
    parser.add_argument("--plan-sha256", required=True)
    args = parser.parse_args()
    try:
        raw = (args.bridge / "plan.json").read_bytes()
        identities = checked_plan(raw, args.run, args.plan_sha256)
        records = {
            name: decode_record((args.bridge / name).read_bytes(), name)
            for name in JSON_RECORDS
        }
        port_text = (args.bridge / "port.txt").read_text(encoding="ascii")
        result = verify_records(identities, args.run, args.plan_sha256, port_text, records)
    except (OSError, ValueError) as error:
        parser.exit(1, f"Bootstrap evidence rejected: {error}\n")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
