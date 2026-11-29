"""Synthetic bootstrap records. These tests do not open sockets or read run markers."""

import hashlib
import json
import unittest

from verify_connection_evidence import checked_plan, decode_record, verify_records


RUN = "sweeplb99"
HOST = "6c3ab68c-2707-3e49-bca5-7e82a37ca29f"
PEER = "ca2fb277-2f95-3b5d-a212-139f545d2321"
HOST_SESSION = "3ad8c709-8567-4525-9182-9dbca58df67a"
PEER_SESSION = "6bf0bfe5-2082-4906-91fb-d7bb8f989ab1"
PLAN = json.dumps({"run": RUN, "host_uuid": HOST, "peer_uuid": PEER}).encode()
PLAN_SHA = hashlib.sha256(PLAN).hexdigest()


class ConnectionEvidenceTest(unittest.TestCase):
    def setUp(self):
        self.records = {name: self.stamp(role, session) for role, session in
                        (("host", HOST_SESSION), ("peer", PEER_SESSION))
                        for name in (f"{role}-session.json", f"{role}-world-rendered")}
        self.port = self.stamp("host", HOST_SESSION) | {
            "port": "43175", "bind_address": "127.0.0.1"}
        self.players = [
            {"uuid": PEER, "class": "net.minecraft.server.level.ServerPlayer",
             "remote": "/127.0.0.1:57801"},
            {"uuid": HOST, "class": "net.minecraft.server.level.ServerPlayer",
             "remote": "local:E:13d70e30"},
        ]
        self.records["port.json"] = self.port
        self.records["connections.json"] = {
            "run": RUN, "plan_sha256": PLAN_SHA, "players": self.players}

    def stamp(self, role, session):
        return {"run": RUN, "plan_sha256": PLAN_SHA, "role": role,
                "qa_process_session": session}

    def verify(self, port_text="43175"):
        identities = checked_plan(PLAN, RUN, PLAN_SHA)
        return verify_records(identities, RUN, PLAN_SHA, port_text, self.records)

    def test_valid_pair_allows_different_peer_source_port(self):
        self.assertEqual(self.verify(), {
            "status": "CONSISTENT_BOOTSTRAP_RECORDS_ONLY", "run": RUN,
            "plan_sha256": PLAN_SHA, "listener_port": 43175, "peer_source_port": 57801,
        })

    def test_resolved_loopback_with_hostname(self):
        self.players[0]["remote"] = "localhost/127.0.0.1:65535"
        self.assertEqual(self.verify()["peer_source_port"], 65535)

    def test_modified_plan_digest(self):
        with self.assertRaisesRegex(ValueError, "Plan SHA-256 mismatch"):
            checked_plan(PLAN + b"\n", RUN, PLAN_SHA)

    def test_old_run_prefix(self):
        with self.assertRaisesRegex(ValueError, "Expected loopback run label"):
            checked_plan(PLAN, "sweep01", PLAN_SHA)

    def test_plan_run_mismatch(self):
        with self.assertRaisesRegex(ValueError, "Plan run mismatch"):
            checked_plan(PLAN, "sweeplb98", PLAN_SHA)

    def test_duplicate_json_fields(self):
        with self.assertRaisesRegex(ValueError, "duplicate JSON fields"):
            decode_record(b'{"port":"9","port":"10"}', "port.json")

    def test_missing_rendered_record(self):
        del self.records["peer-world-rendered"]
        with self.assertRaisesRegex(ValueError, "peer-world-rendered: missing"):
            self.verify()

    def test_stale_port_plan(self):
        self.port["plan_sha256"] = "0" * 64
        with self.assertRaisesRegex(ValueError, "port.json: wrong run or plan"):
            self.verify()

    def test_foreign_rendered_session(self):
        self.records["peer-world-rendered"]["qa_process_session"] = HOST_SESSION
        with self.assertRaisesRegex(ValueError, "peer-world-rendered: wrong session"):
            self.verify()

    def test_duplicate_role_sessions(self):
        for name in ("peer-session.json", "peer-world-rendered"):
            self.records[name]["qa_process_session"] = HOST_SESSION
        with self.assertRaisesRegex(ValueError, "process sessions coincide"):
            self.verify()

    def test_port_writer_role(self):
        self.port["role"] = "peer"
        with self.assertRaisesRegex(ValueError, "port.json: wrong role"):
            self.verify()

    def test_port_writer_session(self):
        self.port["qa_process_session"] = PEER_SESSION
        with self.assertRaisesRegex(ValueError, "port.json: wrong session"):
            self.verify()

    def test_non_loopback_bind(self):
        for address in ("0.0.0.0", "::1", "localhost", "127.0.0.2"):
            with self.subTest(address=address):
                self.port["bind_address"] = address
                with self.assertRaisesRegex(ValueError, "listen address"):
                    self.verify()

    def test_invalid_and_mismatched_port(self):
        with self.assertRaisesRegex(ValueError, "listen port"):
            self.verify("43176")
        for port in ("0", "65536", "00431", "+123", "1e1"):
            with self.subTest(port=port):
                self.port["port"] = port
                with self.assertRaisesRegex(ValueError, "listen port"):
                    self.verify(port)

    def test_foreign_connection_record(self):
        self.records["connections.json"]["run"] = "sweeplb98"
        with self.assertRaisesRegex(ValueError, "connections.json: wrong run or plan"):
            self.verify()

    def test_duplicate_player_uuid(self):
        self.players[0]["uuid"] = HOST
        with self.assertRaisesRegex(ValueError, "wrong or duplicate player identity"):
            self.verify()

    def test_fake_player_record(self):
        self.players[0]["class"] = "net.minecraftforge.common.util.FakePlayer"
        with self.assertRaisesRegex(ValueError, "invalid player class"):
            self.verify()

    def test_swapped_transports(self):
        self.players[0]["remote"], self.players[1]["remote"] = (
            self.players[1]["remote"], self.players[0]["remote"])
        with self.assertRaisesRegex(ValueError, "Host did not report a local channel"):
            self.verify()

    def test_peer_source_family_and_port(self):
        for address in ("/192.168.0.1:57801", "localhost/<unresolved>:57801",
                        "/127.0.0.1:0", "/127.0.0.1:65536", "/[::1]:57801"):
            with self.subTest(address=address):
                self.players[0]["remote"] = address
                with self.assertRaisesRegex(ValueError, "IPv4 loopback TCP source"):
                    self.verify()


if __name__ == "__main__":
    unittest.main()
