"""Opt-in local integrations. No DNS queries or remote services."""

from __future__ import annotations

import csv
import gzip
import ipaddress
import subprocess
from bisect import bisect_right
from pathlib import Path


class Countries:
    """Read a DB-IP style IP range CSV. IPv4 and IPv6 have disjoint indexes."""

    def __init__(self, path: Path):
        self.ranges = {4: [], 6: []}
        opener = gzip.open if path.suffix == ".gz" else open
        with opener(path, "rt", encoding="utf-8-sig", newline="") as stream:
            for line, fields in enumerate(csv.reader(stream), 1):
                if not fields or (line == 1 and fields[:2] == ["ip_start", "ip_end"]):
                    continue
                try:
                    lo, hi, cc = fields
                    a, b = ipaddress.ip_address(lo), ipaddress.ip_address(hi)
                    if a.version != b.version or int(b) < int(a):
                        raise ValueError
                    if len(cc) != 2 or not cc.isascii() or not cc.isalpha():
                        raise ValueError
                    self.ranges[a.version].append((int(a), int(b), cc.upper()))
                except ValueError:
                    raise ValueError(f"invalid country range on line {line}") from None
        if not any(self.ranges.values()):
            raise ValueError("empty country database")
        for ranges in self.ranges.values():
            ranges.sort()
            if any(ranges[i - 1][1] >= ranges[i][0] for i in range(1, len(ranges))):
                raise ValueError("overlapping country ranges")

    def lookup(self, address: str) -> str | None:
        ip = ipaddress.ip_address(address)
        ranges = self.ranges[ip.version]
        i = bisect_right(ranges, int(ip), key=lambda r: r[0]) - 1
        if i >= 0 and int(ip) <= ranges[i][1] and ranges[i][2] != "ZZ":
            return ranges[i][2]
        return None


class Notifier:
    """Coalesce bursts. Pass only a count to the desktop notification service."""

    def __init__(self, executable: str, demo: bool = False):
        self.path = executable
        self.title = "The Watcher" + (" · Demo" if demo else "")
        self.pending = 0
        self.next_at = 0.0
        self.process = None

    def tick(self, now: float, new: int) -> bool:
        self.pending += new
        if self.process is not None:
            code = self.process.poll()
            if code is None:
                return True
            self.process = None
            if code:
                return False
        if self.pending and now >= self.next_at:
            msg = f"{self.pending} new contact" + ("s" if self.pending != 1 else "")
            try:
                self.process = subprocess.Popen(
                    [self.path, "--app-name=The Watcher", self.title, msg],
                    stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                )
            except OSError:
                return False
            self.pending = 0
            self.next_at = now + 10
        return True
