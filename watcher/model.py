"""Rolling session model. All state lives in memory and belongs to one run."""

from __future__ import annotations

from collections import OrderedDict, deque
from dataclasses import dataclass, field
from datetime import datetime
from typing import Iterable

from .extras import Countries
from .linux import Flow, Pair, Sample

Rate = tuple[float, float]
MAX_CONTACTS = 8192
MAX_EVENTS = 256
MAX_APPS = 1024


def stamp(wall: float) -> str:
    return datetime.fromtimestamp(wall).strftime("%H:%M:%S")


def difference(current: Pair, previous: Pair) -> Pair:
    # Link counters can restart at zero when a device is re-created.
    return max(current[0] - previous[0], 0), max(current[1] - previous[1], 0)


def add(pairs: Iterable[Pair]) -> Pair:
    rx = tx = 0
    for a, b in pairs:
        rx += a
        tx += b
    return rx, tx


@dataclass
class Reading:
    flow: Flow
    rate: Rate | None


@dataclass
class Application:
    name: str
    pids: set[int] = field(default_factory=set)
    peers: set[str] = field(default_factory=set)
    sockets: int = 0
    rate: Rate | None = None

    def include(self, row: Reading) -> None:
        if row.flow.pid is not None:
            self.pids.add(row.flow.pid)
        self.peers.add(row.flow.remote)
        self.sockets += 1
        if row.rate is not None:
            a, b = self.rate or (0.0, 0.0)
            self.rate = a + row.rate[0], b + row.rate[1]


@dataclass
class Minute:
    start: float
    duration: float = 0
    total: Pair = (0, 0)
    peak: float = 0
    contacts: int = 0


@dataclass
class Usage:
    total: Pair = (0, 0)
    minutes: deque[Minute] = field(default_factory=lambda: deque(maxlen=120))
    peak: float = 0

    def record(self, start: float, change: Pair, elapsed: float) -> None:
        if not self.minutes or self.minutes[-1].start != start:
            self.minutes.append(Minute(start))
        current = self.minutes[-1]
        current.duration += elapsed
        current.total = add([current.total, change])
        current.peak = max(current.peak, sum(change) / elapsed)
        self.peak = max(self.peak, current.peak)
        self.total = add([self.total, change])


@dataclass(frozen=True)
class Event:
    wall: float
    app: str
    pid: int | None
    proto: str
    remote: str
    service: int


class Monitor:
    def __init__(self, first: Sample):
        self.sample = first
        self.started = first.now
        self.link_rate: Rate | None = None
        self.total = (0, 0)
        self.usage: OrderedDict[str, Usage] = OrderedDict()
        self.countries: Countries | None = None
        self.rates: deque[Rate] = deque(maxlen=120)
        self.history: deque[Minute] = deque(maxlen=120)
        self.events: deque[Event] = deque(maxlen=MAX_EVENTS)
        self.seen: OrderedDict[tuple, None] = OrderedDict()
        self.aliases: OrderedDict[str, str] = OrderedDict()
        self.next_alias = 1
        self.rows = [Reading(flow, None) for flow in first.flows]
        self.reset_baseline()

    @property
    def age(self) -> float:
        return self.sample.now - self.started

    def country(self, ip: str) -> str | None:
        return self.countries.lookup(ip) if self.countries else None

    def alias(self, ip: str, reveal: bool = False) -> str:
        if reveal:
            return ip
        if ip not in self.aliases:
            self.aliases[ip] = f"peer-{self.next_alias:03d}"
            self.next_alias += 1
            if len(self.aliases) > MAX_CONTACTS:
                self.aliases.popitem(last=False)
        self.aliases.move_to_end(ip)
        return self.aliases[ip]

    def reset_baseline(self) -> None:
        self.baseline = self.sample.wall
        self.events.clear()
        self.seen.clear()
        self._observe(self.sample, quiet=True)

    def _observe(self, sample: Sample, quiet: bool = False) -> int:
        new = 0
        for f in sample.flows:
            self.alias(f.remote)
            if f.contact in self.seen:
                self.seen.move_to_end(f.contact)
                continue
            self.seen[f.contact] = None
            if len(self.seen) > MAX_CONTACTS:
                self.seen.popitem(last=False)
            if not quiet:
                self.events.appendleft(Event(sample.wall, f.app, f.pid,
                                             f.proto, f.remote, f.service))
                new += 1
        return new

    def update(self, sample: Sample) -> int:
        old = self.sample
        elapsed = sample.now - old.now
        if elapsed <= 0:
            return 0
        self.sample = sample
        common = sample.links.keys() & old.links.keys()
        delta = add(difference(sample.links[k], old.links[k]) for k in common)
        self.link_rate = (delta[0] / elapsed, delta[1] / elapsed) if common else None
        self.total = add([self.total, delta])
        if self.link_rate is not None:
            self.rates.append(self.link_rate)

        old_counts = {f.key: f.counters for f in old.flows}
        self.rows = []
        changes: dict[str, Pair] = {}
        for flow in sample.flows:
            before = old_counts.get(flow.key)
            rate = None
            if before is not None and flow.counters is not None:
                rx, tx = difference(flow.counters, before)
                rate = rx / elapsed, tx / elapsed
                changes[flow.app] = add([changes.get(flow.app, (0, 0)), (rx, tx)])
            self.rows.append(Reading(flow, rate))
        new = self._observe(sample)
        # Assign a sample to the wall-clock minute in which it ended.
        start = sample.wall // 60 * 60
        for name, change in changes.items():
            if name not in self.usage:
                self.usage[name] = Usage()
            self.usage[name].record(start, change, elapsed)
            self.usage.move_to_end(name)
            if len(self.usage) > MAX_APPS:
                self.usage.popitem(last=False)
        if not self.history or self.history[-1].start != start:
            self.history.append(Minute(start))
        bucket = self.history[-1]
        bucket.duration += elapsed
        bucket.total = add([bucket.total, delta])
        bucket.contacts += new
        bucket.peak = max(bucket.peak, sum(self.link_rate or (0, 0)))
        return new

    def apps(self) -> list[Application]:
        apps: dict[str, Application] = {}
        for row in self.rows:
            name = row.flow.app
            if name not in apps:
                apps[name] = Application(name)
            apps[name].include(row)
        return list(apps.values())

    def snapshot(self, reveal: bool = False, demo: bool = False) -> dict:
        """Use an explicit allowlist so private fields stay private by default."""
        rows = []
        for row in self.rows:
            f = row.flow
            rows.append({
                "app": f.app, "pid": f.pid, "protocol": f.proto, "state": f.state,
                "local_port": f.port, "peer": self.alias(f.remote, reveal),
                "peer_port": f.service, "uid": f.uid,
                "country": self.country(f.remote),
                "tcp_rx_Bps": row.rate[0] if row.rate else None,
                "tcp_tx_Bps": row.rate[1] if row.rate else None,
            })
        return {
            "demo": demo, "ips_masked": not reveal,
            "time": datetime.fromtimestamp(self.sample.wall).astimezone().isoformat(),
            "interfaces": sorted(self.sample.links),
            "rx_Bps": self.link_rate[0] if self.link_rate else None,
            "tx_Bps": self.link_rate[1] if self.link_rate else None,
            "sockets": rows, "warnings": list(self.sample.warnings),
            "all_users": self.sample.all_users,
            "tcp_usage": [
                {"app": name, "rx_bytes": record.total[0], "tx_bytes": record.total[1],
                 "peak_Bps": record.peak}
                for name, record in self.usage.items()
            ],
        }
