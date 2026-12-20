"""Read local socket metadata, process owners and interface byte counters."""

from __future__ import annotations

import ipaddress
import os
import socket
import struct
import sys
import time
from dataclasses import dataclass, replace
from pathlib import Path

# Linux UAPI: netlink.h, sock_diag.h, inet_diag.h and tcp.h.
NETLINK_SOCK_DIAG = 4
SOCK_DIAG_BY_FAMILY = 20
INET_DIAG_INFO = 2
NLM_F_REQUEST_DUMP = 0x301
NLM_F_DUMP_INTR = 0x10
NLMSG_ERROR, NLMSG_DONE, NLMSG_OVERRUN = 2, 3, 4
HEADER = struct.Struct("=IHHII")
TCP_STATES = {
    1: "ESTAB", 2: "SYN-SENT", 3: "SYN-RECV", 4: "FIN-W1", 5: "FIN-W2",
    6: "TIME-WAIT", 7: "CLOSED", 8: "CLOSE-W", 9: "LAST-ACK",
    10: "LISTEN", 11: "CLOSING", 12: "NEW-SYN",
}
Pair = tuple[int, int]  # receive, transmit


@dataclass(frozen=True)
class Flow:
    proto: str
    local: str
    port: int
    remote: str
    service: int
    state: str
    uid: int
    inode: int
    counters: Pair | None = None
    cookie: bytes = b""
    app: str = "unknown"
    pid: int | None = None

    @property
    def key(self) -> tuple:
        return (self.uid, self.inode, self.cookie, self.proto, self.local,
                self.port, self.remote, self.service)

    @property
    def contact(self) -> tuple:
        return self.uid, self.app, self.proto, self.remote, self.service


@dataclass
class Sample:
    now: float  # monotonic clock for rate calculations
    wall: float  # display only
    links: dict[str, Pair]
    flows: list[Flow]
    warnings: tuple[str, ...] = ()
    all_users: bool = False


def safe_name(value: str) -> str:
    # Never send terminal control sequences or bidi controls from /proc to a TTY.
    return "".join(c if " " <= c <= "~" else "?" for c in value)


def interfaces(data: str) -> dict[str, Pair]:
    links = {}
    for line in data.splitlines():
        name, sep, fields = line.rpartition(":")
        parts = fields.split()
        if sep and len(parts) >= 16:
            try:
                links[safe_name(name.strip())] = int(parts[0]), int(parts[8])
            except ValueError:
                continue
    return links


def address(raw: bytes) -> str:
    ip = ipaddress.ip_address(raw)
    if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped:
        return str(ip.ipv4_mapped)
    return str(ip)


def proc_endpoint(field: str) -> tuple[str, int]:
    host, port = field.split(":")
    if len(host) not in (8, 32):
        raise ValueError("Invalid address length")
    # procfs prints the native-endian 32-bit words of an in-memory address.
    raw = b"".join(int(host[i:i + 8], 16).to_bytes(4, sys.byteorder)
                   for i in range(0, len(host), 8))
    return address(raw), int(port, 16)


def proc_flows(data: str, proto: str, uid: int | None) -> list[Flow]:
    result = []
    for line in data.splitlines()[1:]:
        fields = line.split()
        try:
            owner = int(fields[7])
            if uid is not None and owner != uid:
                continue
            remote, service = proc_endpoint(fields[2])
            inode = int(fields[9])
            if not service or not inode:
                continue  # listeners, unconnected UDP and orphaned sockets
            local, port = proc_endpoint(fields[1])
            state = TCP_STATES.get(int(fields[3], 16), "?") if proto == "TCP" else "PEER"
            result.append(Flow(proto, local, port, remote, service, state, owner, inode))
        except (IndexError, ValueError, OverflowError):
            continue
    return result


def diag_flow(body: bytes, uid: int | None) -> Flow | None:
    """Decode one inet_diag_msg and its aligned attributes."""
    if len(body) < 72:
        raise OSError("Short inet_diag_msg")
    family, state = body[0:2]
    owner, inode = struct.unpack_from("=II", body, 64)
    port, service = struct.unpack_from("!HH", body, 4)
    if (uid is not None and owner != uid) or not inode or not service:
        return None
    width = {socket.AF_INET: 4, socket.AF_INET6: 16}.get(family)
    if not width:
        return None
    counters = None
    offset = 72
    while offset + 4 <= len(body):
        size, kind = struct.unpack_from("=HH", body, offset)
        if size < 4 or offset + size > len(body):
            raise OSError("Invalid inet_diag attribute")
        # struct tcp_info may be shorter on older kernels. Use acknowledged
        # outgoing bytes, so retransmissions do not inflate application rates.
        if kind == INET_DIAG_INFO and size >= 4 + 136:
            tx, rx = struct.unpack_from("=QQ", body, offset + 4 + 120)
            counters = rx, tx
        offset += (size + 3) & ~3
    return Flow("TCP", address(body[8:8 + width]), port,
                address(body[24:24 + width]), service, TCP_STATES.get(state, "?"),
                owner, inode, counters, body[44:52])


def parse_dump(packet: bytes, uid: int | None) -> tuple[list[Flow], bool]:
    """Parse a multipart dump datagram. Never use an interrupted dump."""
    result = []
    offset = 0
    while offset + HEADER.size <= len(packet):
        size, kind, flags, seq, _ = HEADER.unpack_from(packet, offset)
        if size < HEADER.size or offset + size > len(packet) or seq != 1:
            raise OSError("Invalid netlink message")
        if flags & NLM_F_DUMP_INTR or kind in (NLMSG_ERROR, NLMSG_OVERRUN):
            raise OSError("Incomplete socket dump")
        body = packet[offset + HEADER.size:offset + size]
        if kind == NLMSG_DONE:
            if len(body) >= 4 and struct.unpack_from("=i", body)[0]:
                raise OSError("Socket dump failed")
            return result, True
        if kind == SOCK_DIAG_BY_FAMILY:
            flow = diag_flow(body, uid)
            if flow:
                result.append(flow)
        offset += (size + 3) & ~3
    if not packet or offset < len(packet):
        raise OSError("Truncated netlink message")
    return result, False


def tcp_dump(family: int, uid: int | None) -> list[Flow]:
    """One read-only request to the local kernel. No IP socket is opened."""
    states = 0xFFFFFFFF & ~(1 << 10) & ~(1 << 6)
    request = struct.pack("=BBBBI48x", family, socket.IPPROTO_TCP,
                          1 << (INET_DIAG_INFO - 1), 0, states)
    header = HEADER.pack(HEADER.size + len(request), SOCK_DIAG_BY_FAMILY,
                         NLM_F_REQUEST_DUMP, 1, 0)
    result = []
    with socket.socket(socket.AF_NETLINK, socket.SOCK_DGRAM, NETLINK_SOCK_DIAG) as sock:
        sock.settimeout(0.35)
        sock.sendto(header + request, (0, 0))
        while True:
            packet, _, flags, sender = sock.recvmsg(1 << 20)
            if sender[0] != 0 or flags & socket.MSG_TRUNC:
                raise OSError("Invalid kernel reply")
            rows, done = parse_dump(packet, uid)
            result.extend(rows)
            if done:
                return result


def owners(root: Path, wanted: set[int], uid: int | None) -> dict[int, tuple[str, int]]:
    """Match visible socket references to the lowest readable PID once."""
    result = {}
    if not wanted:
        return result
    try:
        pids = sorted(int(p) for p in os.listdir(root) if p.isdigit())
    except OSError:
        return result
    for pid in pids:
        path = root / str(pid)
        try:
            if uid is not None and path.stat().st_uid != uid:
                continue
            name = None
            with os.scandir(path / "fd") as fds:
                for fd in fds:
                    try:
                        target = os.readlink(fd.path)
                    except OSError:
                        continue
                    if not target.startswith("socket:["):
                        continue
                    inode = int(target[8:-1])
                    if inode not in wanted or inode in result:
                        continue
                    if name is None:
                        comm = (path / "comm").read_bytes().decode(errors="replace")
                        name = safe_name(comm.rstrip("\n")) or "unknown"
                    result[inode] = name, pid
                    if len(result) == len(wanted):
                        return result
        except (OSError, ValueError):
            continue  # exited, restricted process or racing descriptor
    return result


class LinuxSource:
    def __init__(self, loopback: bool = False, root: Path = Path("/proc"),
                 *, all_users: bool = False):
        if all_users and os.geteuid() != 0:
            raise PermissionError("--all-users requires root. Omit it to watch your own sockets.")
        self.root = root
        self.loopback = loopback
        self.uid = None if all_users else os.getuid()
        self.fallback: set[int] = set()

    def read(self) -> Sample:
        net = self.root / "net"
        warnings = []
        try:
            links = interfaces((net / "dev").read_text(errors="replace"))
        except OSError:
            links = {}
            warnings.append("link counters unavailable")
        if not self.loopback:
            links.pop("lo", None)
        flows = []
        for family, suffix in ((socket.AF_INET, ""), (socket.AF_INET6, "6")):
            for proto in ("tcp", "udp"):
                path = net / (proto + suffix)
                if proto == "tcp" and family not in self.fallback:
                    try:
                        flows.extend(tcp_dump(family, self.uid))
                        continue
                    except OSError:
                        self.fallback.add(family)
                try:
                    data = path.read_text()
                except OSError as exc:
                    if suffix and isinstance(exc, FileNotFoundError):
                        continue
                    warnings.append(f"{proto}{suffix} unavailable")
                else:
                    flows.extend(proc_flows(data, proto.upper(), self.uid))
                    if proto == "tcp":
                        warnings.append(f"TCP{suffix or '4'} rates unavailable")
        if not self.loopback:
            flows = [f for f in flows if not ipaddress.ip_address(f.remote).is_loopback]
        now, wall = time.monotonic(), time.time()
        mapping = owners(self.root, {f.inode for f in flows}, self.uid)
        for i, flow in enumerate(flows):
            app, pid = mapping.get(flow.inode, ("unknown", None))
            if self.uid is None:
                app = f"{app}@{flow.uid}"
            flows[i] = replace(flow, app=app, pid=pid)
        if any(f.proto == "TCP" and f.counters is None for f in flows) and not self.fallback:
            warnings.append("some TCP counters unavailable")
        return Sample(now, wall, links, flows, tuple(warnings), self.uid is None)
