"""Exercise the separate one-shot offer without a network or a Java process."""

from dataclasses import replace
import unittest

from owned_sweep_attestation import LOOPBACK, Observation, Pair
from sweep_peer_endpoint import MAX_OFFER, SCHEMA, authenticated, issue, verify_offer
from test_owned_sweep_attestation import JAR, KEYS, LISTEN, LISTENER, PLAN, PROCESSES, RUN, make_frame


class PeerEndpointTest(unittest.TestCase):
    def setUp(self):
        self.pair = Pair(run=RUN, plan_sha=PLAN, driver_sha=JAR,
                         processes=PROCESSES, keys=KEYS, started_ns=10)
        self.pair.receive('host', make_frame('host', 0, 'hello'), 11)
        self.pair.receive('peer', make_frame('peer', 0, 'hello'), 12)
        self.pair.receive('host', make_frame('host', 1, 'listen', listen=LISTEN, channel='12-de'), 13)
        self.observed = Observation(PROCESSES['host'], 16, True, (LISTENER,))

    def verify(self, raw, **kwargs):
        arguments = {'binding': self.pair.binding,
                     'peer_pid': PROCESSES['peer'].pid, 'peer_key': KEYS['peer']}
        return verify_offer(raw, **(arguments | kwargs))

    def write_offer(self):
        return issue(self.pair, self.observed, KEYS['peer'], now_ns=17)

    def test_valid_offer_is_bound_to_approved_endpoint_and_once_only(self):
        data = self.write_offer()
        self.assertEqual(self.verify(data), LISTEN)
        with self.assertRaisesRegex(ValueError, 'Endpoint stage not ready'):
            self.write_offer()

    def test_invalid_inventory_refuses_without_consuming_ability_to_issue(self):
        for bad in (replace(self.observed, complete=False),
                    replace(self.observed, process=PROCESSES['peer']),
                    replace(self.observed, sockets=(replace(LISTENER, local=('0.0.0.0', 43175)),))):
            with self.subTest(bad=bad):
                with self.assertRaises(ValueError):
                    issue(self.pair, bad, KEYS['peer'], now_ns=17)
        self.assertEqual(self.verify(self.write_offer()), LISTEN)

    def test_signed_offer_rejects_other_pid_plan_driver_or_attempt(self):
        data = self.write_offer()
        for overrides in ({'peer_pid': PROCESSES['host'].pid},
                          {'binding': ('sweeplb98', PLAN, JAR)},
                          {'binding': (RUN, 'e' * 64, JAR)},
                          {'binding': (RUN, PLAN, 'b' * 64)}):
            with self.subTest(overrides=overrides):
                with self.assertRaisesRegex(ValueError, 'differs from owned peer attempt'):
                    self.verify(data, **overrides)

    def test_tampering_and_cross_role_key_fail(self):
        data = self.write_offer()
        with self.assertRaisesRegex(ValueError, 'authentication failed'):
            self.verify(data.replace(b'43175', b'43176', 1))
        with self.assertRaisesRegex(ValueError, 'authentication failed'):
            self.verify(data, peer_key=KEYS['host'])

    def test_even_signed_out_of_bounds_and_wildcard_fail(self):
        for host, port in ((LOOPBACK, '0'), (LOOPBACK, '65536'),
                           (LOOPBACK, '04317'), ('0.0.0.0', '43175')):
            with self.subTest(host=host, port=port):
                body = '\t'.join((SCHEMA, RUN, PLAN, JAR, str(PROCESSES['peer'].pid), host, port)).encode()
                wire = body + b'\t' + authenticated(body, KEYS['peer']) + b'\n'
                with self.assertRaises(ValueError):
                    self.verify(wire)

    def test_multiple_or_missing_frames_fail(self):
        raw = self.write_offer()
        for data in (b'', raw[:-1], raw + raw, b'0' * MAX_OFFER + b'\n'):
            with self.subTest(length=len(data)):
                with self.assertRaises(ValueError):
                    self.verify(data)


if __name__ == '__main__':
    unittest.main()
