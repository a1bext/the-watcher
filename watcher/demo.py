"""Synthetic fixtures for the demo. No system files or sockets are used."""

from __future__ import annotations

import math
from datetime import datetime

from .linux import Flow, Sample
from .model import Monitor

# name, pid, remote port, typical receive and send KiB/s, first sample
APPS = (
    ("firefox", 4218, 443, 1230, 56, 0),
    ("firefox", 4218, 443, 285, 18, 0),
    ("firefox", 4611, 443, 51, 9, 0),
    ("spotify", 5182, 443, 36, 4, 0),
    ("code", 6170, 443, 14, 3, 0),
    ("syncthing", 2198, 22000, 68, 385, 0),
    ("ssh", 7502, 22, 1, 2, 0),
    ("signal", 4477, 443, 23, 7, 9),
    ("dnf", 8121, 443, 415, 25, 27),
    ("firefox", 4611, 80, 2, 1, 44),
    ("podman", 7323, 443, 184, 21, 56),
    ("code", 6170, 443, 96, 12, 67),
    ("git", 8423, 443, 125, 32, 80),
)


class DemoSource:
    def __init__(self, interval: float = 1):
        self.tick = 0
        self.interval = interval
        self.wall = datetime(2026, 12, 20, 14, 30, 0).timestamp()
        self.link = (0, 0)
        self.data = {}

    def read(self) -> Sample:
        t = self.tick
        flows = []
        rx, tx = 32768, 8192
        for i, (app, pid, port, down, up, start) in enumerate(APPS):
            if t < start:
                continue
            weight = 0.85 + 0.5 * math.sin(t * 0.23 + i) + 0.22 * math.sin(t * 1.81 + 2 * i)
            a = round(weight * down * self.interval * 1024)
            b = round(weight * up * self.interval * 1024)
            rx, tx = rx + a, tx + b
            prev = self.data.get(i, (0, 0))
            self.data[i] = prev[0] + a, prev[1] + b
            flows.append(Flow("TCP", "192.0.2.12", 45200 + i, f"203.0.113.{i + 1}",
                              port, "ESTAB", 1000, 120 + i, self.data[i],
                              app=app, pid=pid))
        flows.append(Flow("UDP", "192.0.2.12", 58721, "2001:db8::8", 443,
                          "PEER", 1000, 880, app="firefox", pid=4218))
        # Let users see the first-contact indicator during a short demo.
        if t >= 72:
            flows.append(Flow("UDP", "192.0.2.12", 49801,
                              f"198.51.100.{1 + ((t - 72) // 8) % 250}",
                              443, "PEER", 1000, 881, app="signal", pid=4477))
        self.link = self.link[0] + rx, self.link[1] + tx
        self.tick += 1
        return Sample(t * self.interval, self.wall + t * self.interval,
                      {"wlp2s0": self.link}, flows)

    def warm(self) -> Monitor:
        monitor = Monitor(self.read())
        for _ in range(75):
            monitor.update(self.read())
        return monitor
