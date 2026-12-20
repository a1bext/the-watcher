import json
import unittest
from dataclasses import replace

from watcher.linux import Flow, Sample
from watcher.model import Monitor

BASE = Flow("TCP", "192.0.2.4", 40300, "203.0.113.3", 443, "ESTAB", 2,
            19, (100, 55), b"cookie", "demo", 33)


def sample(t, *flows, links=None):
    return Sample(t, 3600 + t, {"eth0": (t * 20, t * 15)} if links is None else links,
                  list(flows))


class ModelTests(unittest.TestCase):
    def test_elapsed_and_per_app(self):
        m = Monitor(sample(0, BASE))
        f = replace(BASE, counters=(112, 63))
        m.update(sample(2, f, replace(f, inode=25, pid=40)))
        self.assertEqual(m.link_rate, (20, 15))
        self.assertEqual(m.total, (40, 30))
        self.assertEqual(m.apps()[0].rate, (6, 4))
        self.assertEqual(m.apps()[0].pids, {33, 40})
        self.assertIsNone(m.rows[1].rate)
        self.assertEqual(m.history[0].peak, 35)
        self.assertEqual(m.history[0].total, (40, 30))

    def test_missing_counter_and_reused_socket(self):
        m = Monitor(sample(1, BASE))
        m.update(sample(2, replace(BASE, cookie=b"second", counters=(8000, 90))))
        self.assertIsNone(m.rows[0].rate)
        m.update(sample(3, replace(BASE, counters=None)))
        self.assertIsNone(m.apps()[0].rate)
        self.assertIsNone(m.snapshot()["sockets"][0]["tcp_rx_Bps"])

    def test_counter_reset_and_new_interface(self):
        m = Monitor(sample(7, BASE))
        m.update(sample(8, replace(BASE, counters=(1, 2)),
                        links={"eth0": (3, 9), "vpn": (47000, 1000)}))
        self.assertEqual(m.total, (0, 0))
        self.assertEqual(m.rows[0].rate, (0, 0))
        m.update(sample(8))
        self.assertEqual(m.age, 1)
        m.update(sample(10, links={}))
        self.assertIsNone(m.link_rate)

    def test_first_contact_is_per_application_peer_protocol_and_service(self):
        m = Monitor(sample(1, BASE))
        self.assertFalse(m.events)
        self.assertEqual(m.update(sample(2, replace(BASE, inode=91, pid=9, port=41001))), 0)
        for i, f in enumerate((replace(BASE, service=80), replace(BASE, remote="192.0.2.8"),
                               replace(BASE, app="other"), replace(BASE, proto="UDP")), 3):
            self.assertEqual(m.update(sample(i, f)), 1)
        self.assertEqual(len(m.events), 4)
        m.reset_baseline()
        self.assertFalse(m.events)
        self.assertEqual(m.update(sample(11, replace(BASE, proto="UDP"))), 0)
        self.assertEqual(m.update(sample(12, BASE)), 1)

    def test_session_limits(self):
        m = Monitor(sample(0))
        for i in range(1, 310):
            m.update(sample(i * 60, replace(BASE, service=i)))
        self.assertEqual(len(m.history), 120)
        self.assertEqual(len(m.rates), 120)
        self.assertEqual(len(m.events), 256)
        self.assertEqual(m.events[0].service, 309)

    def test_json_masking(self):
        m = Monitor(sample(0, BASE))
        masked = json.dumps(m.snapshot())
        self.assertNotIn(BASE.remote, masked)
        self.assertNotIn(BASE.local, masked)
        self.assertIn("peer-001", masked)
        self.assertIn(BASE.remote, json.dumps(m.snapshot(reveal=True)))
