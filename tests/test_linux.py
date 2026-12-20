"""Kernel interface tests plus a loopback-only integration check."""

import os
import shutil
import socket
import struct
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from watcher import linux
from watcher.model import Monitor


def message(kind, body=b"", flags=0):
    return linux.HEADER.pack(len(body) + 16, kind, flags, 1, 0) + body


def body(ip="203.0.113.51", counters=True):
    family = socket.AF_INET6 if ":" in ip else socket.AF_INET
    addr = socket.inet_pton(family, ip)
    data = bytearray(72)
    data[0:2] = bytes([family, 1])
    struct.pack_into("!HH", data, 4, 5123, 443)
    data[24:24 + len(addr)] = addr
    data[44:52] = b"watchers"
    struct.pack_into("=II", data, 64, 111, 1234)
    # An unrelated 5-byte attribute padded to the next 4-byte boundary.
    data.extend(struct.pack("=HHB3x", 5, 8, 1))
    if counters:
        data.extend(struct.pack("=HH120xQQ", 140, linux.INET_DIAG_INFO, 42, 2**35))
    return bytes(data)


def proc_fields(ip):
    family = socket.AF_INET6 if ":" in ip else socket.AF_INET
    raw = socket.inet_pton(family, ip)
    return "".join(f"{v[0]:08X}" for v in struct.iter_unpack("=I", raw))


def proc_line(ip, uid, inode=1111, port=443):
    return (f" 0: {proc_fields('192.0.2.1')}:AB12 {proc_fields(ip)}:{port:04X} "
            f"01 00:00 00:00 0000 {uid} 0 {inode} 1 2 3 4\n")


class KernelTests(unittest.TestCase):
    def test_interface_fields(self):
        line = " wlan0: 1025 9 0 0 0 0 0 0 2039 0 0 0 0 0 0 0"
        self.assertEqual(linux.interfaces("header\n" + line + "\nbad: xyz"), {"wlan0": (1025, 2039)})

    def test_proc_filters(self):
        fields = ("header\n" + proc_line("203.0.113.7", 2) + proc_line("192.0.2.2", 3)
                  + proc_line("127.0.0.1", 2, port=0) + proc_line("192.0.2.15", 2, 0)
                  + "malformed\n")
        rows = linux.proc_flows(fields, "UDP", 2)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0].remote, "203.0.113.7")
        self.assertEqual(rows[0].state, "PEER")
        self.assertIsNone(rows[0].counters)

    def test_proc_ipv6(self):
        for ip in ("2001:db8::ab:1", "::1", "::ffff:192.0.2.10"):
            host, port = linux.proc_endpoint(proc_fields(ip) + ":01BB")
            self.assertEqual(host, ip.removeprefix("::ffff:"))
            self.assertEqual(port, 443)

    def test_partial_dump_and_uid(self):
        packet = message(20, body()) + message(20, body("2001:db8::1", False))
        rows, done = linux.parse_dump(packet, 111)
        self.assertFalse(done)
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[0].counters, (2**35, 42))
        self.assertEqual((rows[0].port, rows[0].service), (5123, 443))
        self.assertEqual(rows[0].cookie, b"watchers")
        self.assertEqual(rows[1].remote, "2001:db8::1")
        self.assertIsNone(rows[1].counters)
        self.assertEqual(linux.parse_dump(packet + message(3), 222), ([], True))

    def test_bad_netlink_messages(self):
        for packet in (b"", b"bad", message(20, body())[:-1], message(2),
                       message(3, flags=16), message(20, body() + b"\0" * 4),
                       message(3, struct.pack("=i", -1))):
            with self.subTest(size=len(packet)), self.assertRaises(OSError):
                linux.parse_dump(packet, 111)

    def test_requests_go_only_to_kernel(self):
        with patch.object(socket, "socket") as ctor:
            sock = ctor.return_value.__enter__.return_value
            sock.recvmsg.side_effect = [
                (message(20, body()), [], 0, (0, 0)), (message(3), [], 0, (0, 0)),
            ]
            self.assertEqual(len(linux.tcp_dump(socket.AF_INET, 111)), 1)
            ctor.assert_called_once_with(socket.AF_NETLINK, socket.SOCK_DGRAM, 4)
            packet, target = sock.sendto.call_args.args
            self.assertEqual(target, (0, 0))
            self.assertEqual(len(packet), 72)
            self.assertEqual(packet[16:19], bytes([socket.AF_INET, 6, 2]))

    def test_fallback_owners_loopback_and_control_characters(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(linux, "tcp_dump", side_effect=PermissionError):
            root = Path(tmp)
            net = root / "net"
            net.mkdir()
            (net / "dev").write_text("lo: 1000 0 0 0 0 0 0 0 1500 0 0 0 0 0 0 0\n")
            (net / "tcp").write_text("header\n" + proc_line("203.0.113.12", os.getuid())
                                     + proc_line("127.0.0.1", os.getuid(), inode=4444))
            (net / "udp").write_text("header\n")
            for pid in ("11", "22"):
                fd = root / pid / "fd"
                fd.mkdir(parents=True)
                (fd / "4").symlink_to("socket:[1111]")
                (fd.parent / "comm").write_text("fire\033[2Jfox\n")
            sample = linux.LinuxSource(root=root).read()
            self.assertEqual(len(sample.flows), 1)
            self.assertEqual(sample.flows[0].pid, 11)
            self.assertEqual(sample.flows[0].app, "fire?[2Jfox")
            self.assertIsNone(sample.flows[0].counters)
            self.assertIn("TCP4 rates unavailable", sample.warnings)
            self.assertEqual(sample.links, {})
            sample = linux.LinuxSource(True, root).read()
            self.assertEqual(len(sample.flows), 2)
            self.assertEqual(sample.links, {"lo": (1000, 1500)})

    @unittest.skipUnless(shutil.which("cc"), "needs a C compiler and Linux headers")
    def test_native_kernel_layout(self):
        """Create a binary fixture with the host's actual kernel structs."""
        with tempfile.TemporaryDirectory() as tmp:
            binary = Path(tmp) / "fixture"
            subprocess.run(["cc", "tests/fixture.c", "-o", str(binary)], check=True)
            data = subprocess.check_output([binary])
        rows, done = linux.parse_dump(data, 111)
        self.assertTrue(done)
        self.assertEqual(rows[0].remote, "203.0.113.10")
        self.assertEqual(rows[0].port, 5190)
        self.assertEqual(rows[0].service, 443)
        self.assertEqual(rows[0].counters, (54321, 12345))

    def test_live_loopback(self):
        """Only connect to our own ephemeral loopback listener."""
        try:
            listener = socket.socket()
        except PermissionError:
            if os.environ.get("WATCHER_REQUIRE_LIVE"):
                raise
            self.skipTest("sandbox does not permit TCP sockets")
        with listener:
            listener.settimeout(2)
            listener.bind(("127.0.0.1", 0))
            listener.listen(1)
            with socket.create_connection(listener.getsockname(), timeout=2) as client:
                server, _ = listener.accept()
                with server:
                    source = linux.LinuxSource(loopback=True)
                    m = Monitor(source.read())
                    client.sendall(b"x" * 500)
                    server.settimeout(2)
                    self.assertEqual(server.recv(500, socket.MSG_WAITALL), b"x" * 500)
                    m.update(source.read())
                    items = [row for row in m.rows if row.flow.port == listener.getsockname()[1]
                             and row.flow.service == client.getsockname()[1]]
                    self.assertEqual(len(items), 1)
                    self.assertEqual(items[0].flow.pid, os.getpid())
                    self.assertIsNotNone(items[0].rate, m.sample.warnings)
                    self.assertGreater(items[0].rate[0], 0)
                    self.assertGreater(m.link_rate[0], 0)
