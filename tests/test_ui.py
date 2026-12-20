import json
import os
import pty
import select
import struct
import subprocess
import sys
import termios
import time
import unittest
from fcntl import ioctl

from watcher.demo import DemoSource
from watcher.terminal import frame, keys
from watcher.ui import Dashboard


class DashboardTests(unittest.TestCase):
    def setUp(self):
        self.source = DemoSource()
        self.ui = Dashboard(self.source.warm(), demo=True)

    def test_no_ip_leak_and_no_overlapping_cells(self):
        for tab in range(4):
            self.ui.switch(tab)
            for width in (64, 72, 79, 80, 90, 104, 132):
                view = self.ui.render(width, 24)
                rendered = frame(view, True)
                for row in self.ui.m.rows:
                    self.assertNotIn(row.flow.remote, rendered)
                    self.assertNotIn(row.flow.local, rendered)
                for spans in view.rows:
                    used = set()
                    for span in spans:
                        cells = set(range(span.x, span.x + len(span.text)))
                        self.assertFalse(cells & used, (width, tab, span))
                        used.update(cells)
                self.assertNotIn("[38;2", frame(view, False))
        self.assertIn("resize", self.ui.render(50, 12).plain())

    def test_inspect_filter_and_reveal(self):
        self.ui.key("enter")
        self.assertEqual(self.ui.drill, "firefox")
        self.assertEqual(len(self.ui.entries()), 5)
        for key in ("/", "u", "d", "p", "enter"):
            self.ui.key(key)
        self.assertEqual(len(self.ui.entries()), 1)
        self.ui.key("r")
        self.assertIn("2001:db8::8", self.ui.render(110, 25).plain())
        self.ui.key("r")
        self.assertNotIn("2001:db8::8", self.ui.render(110, 25).plain())
        self.ui.key("esc")
        self.assertEqual(self.ui.tab, 0)

    def test_controls(self):
        self.assertEqual(list(keys(b"\033[A\033[B\t\r\x7f")), ["up", "down", "tab", "enter", "backspace"])
        self.ui.key("s")
        self.assertEqual(self.ui.sort, 1)
        self.ui.key("b")
        self.assertFalse(self.ui.m.events)
        self.ui.key("n")
        self.assertTrue(self.ui.bell)
        self.ui.key("?")
        self.assertIn("Close help", self.ui.render(96, 22).plain())
        self.ui.key("esc")
        self.assertFalse(self.ui.key("q"))

    def test_snapshot_cli(self):
        cli = [sys.executable, "-B", "-m", "watcher", "--demo"]
        masked = subprocess.check_output([*cli, "--json"], text=True)
        self.assertTrue(json.loads(masked)["ips_masked"])
        self.assertNotIn("203.0.113.", masked)
        self.assertIn("203.0.113.", subprocess.check_output([*cli, "--json", "--reveal"], text=True))
        plain = subprocess.check_output([*cli, "--once"], text=True)
        self.assertIn("firefox", plain)
        self.assertNotIn("\033", plain)
        result = subprocess.run([*cli, "--interval", "nan"], capture_output=True)
        self.assertEqual(result.returncode, 2)

    def test_terminal_restores_on_quit(self):
        master, slave = pty.openpty()

        def wait_for(token):
            buffer = b""
            deadline = time.monotonic() + 5
            while token not in buffer and time.monotonic() < deadline:
                if select.select([master], [], [], 0.1)[0]:
                    buffer += os.read(master, 65536)
            self.assertIn(token, buffer)

        try:
            ioctl(slave, termios.TIOCSWINSZ, struct.pack("HHHH", 24, 100, 0, 0))
            old = termios.tcgetattr(slave)
            process = subprocess.Popen([sys.executable, "-B", "-m", "watcher", "--demo"],
                                       stdin=slave, stdout=slave, stderr=slave)
            try:
                wait_for(b"firefox")
                os.write(master, b"2r")
                wait_for(b"203.0.113.")
                os.write(master, b"r3")
                wait_for(b"NEW PEER")
                os.write(master, b"q")
                wait_for(b"\033[?1049l")
                self.assertEqual(process.wait(timeout=3), 0)
                self.assertEqual(termios.tcgetattr(slave), old)
            finally:
                if process.poll() is None:
                    process.kill()
                    process.wait()
        finally:
            os.close(master)
            os.close(slave)
