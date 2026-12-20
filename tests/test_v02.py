"""Privacy, accounting and optional integrations added in v0.2."""

import gzip
import json
import os
import subprocess
import sys
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

from watcher.demo import DemoSource
from watcher.extras import Countries, Notifier
from watcher.linux import Flow, LinuxSource, Sample, diag_flow, proc_flows
from watcher.model import Monitor
from watcher.ui import Dashboard

from test_linux import body, proc_line


class UsageTests(unittest.TestCase):
    def test_aggregate_then_close(self):
        a = Flow("TCP", "192.0.2.9", 1111, "203.0.113.1", 443, "ESTAB", 3, 7,
                 (100, 200), app="browser")
        b = replace(a, port=1112, inode=8)
        m = Monitor(Sample(1, 1, {}, [a, b]))
        later = [replace(a, counters=(200, 400)), replace(b, counters=(150, 250))]
        m.update(Sample(3, 3, {}, later))
        m.update(Sample(4, 4, {}, []))
        self.assertFalse(m.apps())
        row = m.usage["browser"]
        self.assertEqual(row.total, (150, 250))
        self.assertEqual(row.peak, 200)
        self.assertEqual(row.minutes[0].total, (150, 250))
        self.assertEqual(m.snapshot()["tcp_usage"][0]["rx_bytes"], 150)

    def test_minute_history_and_drilldown(self):
        m = DemoSource().warm()
        ui = Dashboard(m, demo=True)
        ui.key("5")
        self.assertIn("firefox", ui.render(100, 24).plain())
        ui.key("enter")
        self.assertEqual(ui.drill, "firefox")
        self.assertEqual(len(ui.entries()), 2)
        self.assertIn("MINUTE", ui.render(100, 24).plain())
        ui.key("esc")
        self.assertIsNone(ui.drill)
        self.assertEqual(ui.tab, 4)
        ui.key("tab")
        self.assertEqual(ui.tab, 0)

    def test_udp_only_has_no_measured_bytes(self):
        a = DemoSource().read()
        udp = [f for f in a.flows if f.proto == "UDP"]
        m = Monitor(replace(a, flows=udp))
        m.update(replace(a, flows=udp, now=1))
        self.assertFalse(m.usage)


class SystemScopeTests(unittest.TestCase):
    def test_root_required(self):
        with patch("os.geteuid", return_value=1000):
            with self.assertRaises(PermissionError):
                LinuxSource(all_users=True)

    def test_uid_preserved_in_all_user_tables(self):
        data = "header\n" + proc_line("203.0.113.6", 112) + proc_line("192.0.2.4", 113)
        self.assertEqual([f.uid for f in proc_flows(data, "TCP", None)], [112, 113])
        self.assertEqual([f.uid for f in proc_flows(data, "TCP", 113)], [113])
        self.assertEqual(diag_flow(body(), None).uid, 111)
        self.assertIsNone(diag_flow(body(), 113))

    def test_same_name_different_uid_separate_and_masked(self):
        a = DemoSource().read().flows[0]
        b = replace(a, inode=900, uid=2000)
        with tempfile.TemporaryDirectory() as tmp, patch("os.geteuid", return_value=0), \
                patch("watcher.linux.tcp_dump", side_effect=[[a, b], []]), \
                patch("watcher.linux.owners", return_value={a.inode: ("app", 50), 900: ("app", 51)}):
            sample = LinuxSource(root=Path(tmp), all_users=True).read()
        m = Monitor(sample)
        self.assertEqual([app.name for app in m.apps()], ["app@1000", "app@2000"])
        self.assertTrue(m.snapshot()["all_users"])
        self.assertNotIn(a.remote, json.dumps(m.snapshot()))
        self.assertIn("All users", Dashboard(m).render(100, 25).plain())


class OptionalIntegrations(unittest.TestCase):
    def test_country_lookup_and_masking(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = Path(tmp) / "countries.csv.gz"
            with gzip.open(db, "wt") as f:
                f.write("ip_start,ip_end,country_code\n2001:db8::,2001:db8::a,IN\n"
                        "203.0.113.1,203.0.113.3,DE\n")
            countries = Countries(db)
            self.assertEqual(countries.lookup("2001:db8::8"), "IN")
            self.assertEqual(countries.lookup("203.0.113.3"), "DE")
            self.assertIsNone(countries.lookup("203.0.113.4"))
            m = DemoSource().warm()
            m.countries = countries
            ui = Dashboard(m, demo=True)
            ui.key("2")
            view = ui.render(110, 32).plain()
            self.assertIn("DE peer-", view)
            self.assertNotIn("203.0.113.", view)
            self.assertEqual(m.snapshot()["sockets"][0]["country"], "DE")

    def test_bad_country_ranges(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = Path(tmp) / "ip.csv"
            for data in ("", "a,b,c", "192.0.2.5,192.0.2.4,US",
                         "192.0.2.3,192.0.2.4,US\n192.0.2.4,192.0.2.6,IN"):
                db.write_text(data)
                with self.assertRaises(ValueError):
                    Countries(db)
            cmd = [sys.executable, "-B", "-m", "watcher", "--demo", "--geoip", str(db)]
            result = subprocess.run(cmd, capture_output=True)
            self.assertEqual(result.returncode, 2)
            self.assertNotIn(b"192.0.2.", result.stderr)

    def test_count_only_notifications(self):
        with patch("watcher.extras.subprocess.Popen") as send:
            send.return_value.poll.return_value = 0
            notifier = Notifier("/usr/bin/notify-send")
            notifier.tick(0, 0)
            send.assert_not_called()
            notifier.tick(1, 1)
            notifier.tick(2, 2)
            notifier.tick(5, 4)
            self.assertEqual(send.call_count, 1)
            notifier.tick(11, 0)
            self.assertEqual(send.call_args.args[0],
                             ["/usr/bin/notify-send", "--app-name=The Watcher", "The Watcher", "6 new contacts"])
            send.return_value.poll.return_value = 1
            self.assertFalse(notifier.tick(12, 0))
