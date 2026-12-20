"""A small fixed-cell renderer shared by the terminal and the README preview."""

from __future__ import annotations

from dataclasses import dataclass

from . import __version__
from .model import Monitor, Rate, stamp

INK = "#0b111b"
PANEL = "#111c2b"
RULE = "#27384b"
FOCUS = "#16373d"
TEXT = "#e5eef8"
SUB = "#99aec4"
DIM = "#71879f"
MINT = "#54e4bf"
BLUE = "#90acff"
GOLD = "#f6c26b"
BLACK = "#07171c"

TABS = ("Apps", "Sockets", "First contact", "History", "Usage")
SORTS = ("traffic", "download", "upload", "name")
BLOCKS = "▁▂▃▄▅▆▇█"


def size(value: float | None, rate: bool = False) -> str:
    if value is None:
        return "—"
    for unit in ("B", "KiB", "MiB", "GiB", "TiB"):
        if value < 1024 or unit == "TiB":
            digits = 0 if unit == "B" or value >= 100 else 1 if value >= 10 else 2
            return f"{value:.{digits}f} {unit}" + ("/s" if rate else "")
        value /= 1024
    raise AssertionError("unreachable")


def duration(seconds: float) -> str:
    h, rest = divmod(int(seconds), 3600)
    m, s = divmod(rest, 60)
    return f"{h:02}:{m:02}:{s:02}"


def spark(values: list[float], width: int) -> str:
    values = values[-width:]
    peak = max(values, default=0) or 1
    return "".join(BLOCKS[round(7 * v / peak)] if v else "·" for v in values).rjust(width, " ")


def clip(value: str, width: int) -> str:
    if len(value) <= width:
        return value
    return value[:max(0, width - 1)] + ("…" if width > 0 else "")


@dataclass(frozen=True)
class Span:
    x: int
    text: str
    color: str = TEXT
    bold: bool = False
    back: str | None = None


class Screen:
    def __init__(self, width: int, height: int):
        self.w, self.h = width, height
        self.rows: list[list[Span]] = [[] for _ in range(height)]
        self.backgrounds = [INK] * height

    def put(self, y: int, x: int, value: str, color: str = TEXT,
            bold: bool = False, back: str | None = None) -> None:
        if 0 <= y < self.h and 0 <= x < self.w:
            self.rows[y].append(Span(x, value[:self.w - x], color, bold, back))

    def right(self, y: int, end: int, value: str, color: str = TEXT,
              bold: bool = False) -> None:
        self.put(y, end - len(value), value, color, bold)

    def plain(self) -> str:
        lines = []
        for row in self.rows:
            chars = [" "] * self.w
            for span in row:
                chars[span.x:span.x + len(span.text)] = span.text
            lines.append("".join(chars).rstrip())
        return "\n".join(lines).rstrip()


@dataclass
class Entry:
    key: tuple
    columns: list[str]
    rate: Rate | None
    detail: str


def rate_cols(rate: Rate | None) -> list[str]:
    return [size(rate[i] if rate is not None else None, True) for i in range(2)]


def peer(host: str, port: int) -> str:
    return f"[{host}]:{port}" if ":" in host else f"{host}:{port}"


class Dashboard:
    def __init__(self, monitor: Monitor, demo: bool = False,
                 reveal: bool = False, bell: bool = False):
        self.m = monitor
        self.demo = demo
        self.reveal = reveal
        self.bell = bell
        self.tab = self.sort = self.index = 0
        self.query = ""
        self.typing = self.help = False
        self.drill: str | None = None
        self.focus: tuple | None = None
        self.notice = ""

    def switch(self, tab: int) -> None:
        self.tab = tab
        self.index = 0
        self.focus = self.drill = None
        self.query = ""
        self.typing = False

    def remote_label(self, ip: str, port: int) -> str:
        country = self.m.country(ip)
        label = peer(self.m.alias(ip, self.reveal), port)
        return f"{country} {label}" if country else label

    def entries(self) -> list[Entry]:
        rows = []
        if self.tab == 0:
            for app in self.m.apps():
                pids = ", ".join(str(pid) for pid in sorted(app.pids)) or "unavailable"
                cols = [app.name, str(len(app.pids) or "—"), str(app.sockets),
                        str(len(app.peers)), *rate_cols(app.rate)]
                rows.append(Entry((app.name,), cols, app.rate, f"{app.name}  ·  PID  {pids}"))
        elif self.tab == 1:
            for reading in self.m.rows:
                f = reading.flow
                if self.drill and f.app != self.drill:
                    continue
                host = self.remote_label(f.remote, f.service)
                cols = [f.app, str(f.pid or "—"), f.proto, host, f.state, *rate_cols(reading.rate)]
                local = peer(f.local, f.port) if self.reveal else f"local:{f.port}"
                detail = f"{f.proto}  {local}  ↔  {host}  ·  {f.state}"
                rows.append(Entry(f.key, cols, reading.rate, detail))
        elif self.tab == 2:
            for e in self.m.events:
                host = self.remote_label(e.remote, e.service)
                cols = [stamp(e.wall), e.app, str(e.pid or "—"), e.proto, host]
                rows.append(Entry((e,), cols, None, f"{e.app}  ·  {e.proto}  ·  {host}"))
        elif self.tab == 4 and not self.drill:
            by_bytes = sorted(self.m.usage.items(), key=lambda item: -sum(item[1].total))
            for name, usage in by_bytes:
                cols = [name, size(usage.total[0]), size(usage.total[1]), size(usage.peak, True)]
                detail = f"{name}  ·  {size(sum(usage.total))} combined  ·  Enter for minute history"
                rows.append(Entry((name,), cols, None, detail))
        else:
            if self.drill:
                record = self.m.usage.get(self.drill)
                history = record.minutes if record else ()
            else:
                history = self.m.history
            for bucket in reversed(history):
                cols = [stamp(bucket.start), size(bucket.total[0]), size(bucket.total[1]),
                        size(bucket.peak, True), str(bucket.contacts)]
                rows.append(Entry((bucket.start,), cols, None,
                                  f"{bucket.duration:.1f}s sampled  ·  Peak combines both directions"))
        if self.query:
            rows = [r for r in rows if self.query.lower() in " ".join(r.columns).lower()]
        if self.tab < 2:
            def sort_key(row: Entry) -> tuple:
                rx, tx = row.rate or (-1, -1)
                return ([-rx - tx, -rx, -tx, 0][self.sort], row.columns[0], row.key)
            rows.sort(key=sort_key)
        return rows

    def select(self, rows: list[Entry]) -> None:
        if self.focus:
            self.index = next((i for i, r in enumerate(rows) if r.key == self.focus), 0)
        self.index = max(0, min(len(rows) - 1, self.index))

    def key(self, key: str) -> bool:
        """Return False to leave the monitor."""
        self.notice = ""
        if self.typing:
            if key == "esc":
                self.query = ""
                self.typing = False
            elif key == "enter":
                self.typing = False
            elif key == "backspace":
                self.query = self.query[:-1]
            elif len(key) == 1 and " " <= key <= "~" and len(self.query) < 48:
                self.query += key
            self.focus, self.index = None, 0
            return True
        if key == "q":
            return False
        if self.help or key == "?":
            self.help = not self.help
        elif key in ("1", "2", "3", "4", "5"):
            self.switch(int(key) - 1)
        elif key in ("tab", "right", "left"):
            self.switch((self.tab + (-1 if key == "left" else 1)) % len(TABS))
        elif key in ("up", "k", "j", "down", "enter"):
            rows = self.entries()
            if rows:
                self.select(rows)
                if key == "enter":
                    if self.tab in (0, 4) and not self.drill:
                        target = rows[self.index].key[0]
                        self.switch(1 if self.tab == 0 else 4)
                        self.drill = target
                    elif self.drill:
                        self.switch(4 if self.tab == 4 else 0)
                else:
                    self.index = max(0, min(len(rows) - 1, self.index + (1 if key in ("j", "down") else -1)))
                    self.focus = rows[self.index].key
        elif key == "esc":
            if self.query:
                self.query = ""
            elif self.drill:
                self.switch(4 if self.tab == 4 else 0)
            self.focus, self.index = None, 0
        elif key == "/":
            self.typing = True
        elif key == "r":
            self.reveal = not self.reveal
            self.query = ""  # avoid leaking a previous IP search
        elif key == "s" and self.tab < 2:
            self.sort = (self.sort + 1) % len(SORTS)
            self.index, self.focus = 0, None
        elif key == "b":
            self.m.reset_baseline()
            self.notice = "Baseline reset  ·  Watching for new app and peer combinations"
        elif key == "n":
            self.bell = not self.bell
            self.notice = "First-contact bell " + ("on" if self.bell else "off")
        return True

    def top(self, s: Screen) -> None:
        m, w = self.m, s.w
        s.backgrounds[0] = PANEL
        s.put(0, 2, "◉  THE WATCHER", MINT, True)
        if w >= 78:
            s.put(0, 18, "v" + __version__, DIM)
        mode = "● DEMO" if self.demo else "● ALL" if m.sample.all_users else "● LIVE"
        s.put(0, w - 41, mode, MINT if mode == "● LIVE" else GOLD, True)
        s.put(0, w - 31, "IPs visible" if self.reveal else "IPs masked", GOLD if self.reveal else SUB)
        s.right(0, w - 2, stamp(m.sample.wall), TEXT, True)
        links = ", ".join(sorted(m.sample.links)) or "no active counters"
        s.put(2, 2, "INTERFACES", SUB, True)
        s.put(2, 15, clip(links, w - 48), TEXT)
        s.right(2, w - 2, "SESSION  " + duration(m.age), SUB)
        for i, (name, color) in enumerate((("↓ Download", MINT), ("↑ Upload", BLUE))):
            y = 3 + i
            s.put(y, 2, name, color, True)
            rate = m.link_rate[i] if m.link_rate is not None else None
            s.right(y, 27, size(rate, True), TEXT, True)
            s.put(y, 30, spark([v[i] for v in m.rates], w - 48), color)
            s.right(y, w - 2, size(m.total[i]) if m.sample.links else "—", color)
        s.backgrounds[6] = PANEL
        x = 1
        for i, name in enumerate(TABS):
            if i == 2 and w < 84:
                name = "Contacts"
            if i == 2 and w >= 84:
                name = f"{name} ({len(m.events)})"
            label = f" {i + 1} {name} "
            s.put(6, x, label, BLACK if self.tab == i else SUB, True,
                  MINT if self.tab == i else None)
            x += len(label) + 1
        if w >= 88:
            s.right(6, w - 2, f"{len(m.rows)} sockets", SUB)

    def layout(self, width: int) -> list[tuple[str, int, str]]:
        # Signed widths indicate left (-) or right (+) alignment.
        if self.tab == 0:
            return [("APPLICATION", -min(22, width - 52), TEXT), ("PIDS", 5, SUB),
                    ("SOCK", 6, SUB), ("PEERS", 7, SUB), ("TCP ↓", 14, MINT),
                    ("TCP ↑", 14, BLUE)]
        if self.tab == 1:
            app = 16 if width >= 90 else 11
            state = 10 if width >= 84 else 0
            up = 13 if width >= 76 else 0
            host = width - (4 + app + 8 + 7 + state + 13 + up + 2)
            return [("PROCESS", -app, TEXT), ("PID", 8, SUB), ("NET", 7, SUB),
                    ("REMOTE PEER", -host, TEXT), ("STATE", state, SUB),
                    ("TCP ↓", 13, MINT), ("TCP ↑", up, BLUE)]
        if self.tab == 2:
            return [("TIME", -11, GOLD), ("APPLICATION", -16, TEXT), ("PID", 8, SUB),
                    ("NET", 7, SUB), ("NEW PEER", -(width - 48), TEXT)]
        if self.tab == 4 and not self.drill:
            return [("APPLICATION", -min(28, width - 48), TEXT), ("TCP RX", 14, MINT),
                    ("TCP TX", 14, BLUE), ("PEAK", 15, TEXT)]
        return [("MINUTE", -10, TEXT), ("RECEIVED", 13, MINT), ("SENT", 13, BLUE),
                ("PEAK", 15, TEXT), ("NEW", 0 if self.drill else 8, GOLD)]

    def table(self, s: Screen, rows: list[Entry], capacity: int, interactive: bool) -> None:
        self.select(rows)
        start = max(0, min(self.index - capacity // 2, len(rows) - capacity))
        layout = self.layout(s.w)
        top = max((sum(r.rate or (0, 0)) for r in rows), default=0) or 1
        for n, entry in enumerate([None, *rows[start:start + capacity]]):
            y = 8 + n
            active = n and interactive and n + start - 1 == self.index
            if active:
                s.backgrounds[y] = FOCUS
                s.put(y, 1, "›", MINT, True)
            x = 4
            for i, (heading, width, color) in enumerate(layout):
                if not width:
                    continue
                val = clip(entry.columns[i] if entry else heading, abs(width) - 1)
                offset = x if width < 0 else x + width - len(val)
                s.put(y, offset, val, color if entry else SUB, bool(active and i == 0))
                x += abs(width)
                if self.tab in (1, 2) and heading == "NET":
                    x += 2
            if self.tab == 0 and s.w - x >= 13:
                x += 3
                if not entry:
                    s.put(y, x, "ACTIVITY", SUB)
                else:
                    scale = s.w - x - 2
                    rx, tx = entry.rate or (0, 0)
                    a, b = round(rx * scale / top), round((rx + tx) * scale / top)
                    s.put(y, x, "━" * a, MINT)
                    s.put(y, x + a, "━" * (b - a), BLUE)
                    s.put(y, x + b, "─" * (scale - b), RULE)
        if not rows:
            empty = ["No connected apps", "No connected sockets",
                     "No new peers since baseline", "Collecting the first interval",
                     "No measured TCP usage yet"][self.tab]
            s.put(9, 4, "No matching rows" if self.query else empty, SUB)

    def render(self, width: int, height: int, interactive: bool = True) -> Screen:
        rows = self.entries()
        if not interactive:
            height = max(1, len(rows)) + 13
        s = Screen(width, height)
        if width < 64 or height < 14:
            s.put(0, 0, "The Watcher · resize to 64 × 14 or larger", GOLD)
            s.put(1, 0, "q  quit", SUB)
            return s
        if self.help:
            return self.guide(s)
        self.top(s)
        self.table(s, rows, height - 13, interactive)
        scope = "All users" if self.m.sample.all_users else "Current user"
        context = [scope + "  ·  measured TCP", scope + "  ·  TCP + connected UDP",
                   "Since " + stamp(self.m.baseline), "Interface totals  ·  up to 120 minutes",
                   scope + "  ·  session TCP totals"][self.tab]
        if self.drill:
            context = self.drill + "  ·  Esc back"
        if self.query or self.typing:
            context = "Find  /" + self.query + ("▏" if self.typing else "")
        order = "sort " + SORTS[self.sort] if self.tab < 2 else "newest first"
        if self.tab == 4 and not self.drill:
            order = "most bytes"
        count = f"{self.index + 1 if rows else 0}/{len(rows)}"
        if not interactive:
            count = str(len(rows)) + " rows"
        status = f"{order}   {count}"
        s.put(7, 2, clip(context, width - len(status) - 6), MINT if self.typing else DIM)
        s.right(7, width - 2, status, DIM)
        if rows and interactive:
            s.put(height - 4, 2, clip(rows[self.index].detail, width - 4), SUB)
        s.put(height - 3, 0, "─" * width, RULE)
        note, color = "Listening for first contacts  ·  b reset baseline", DIM
        if self.m.events:
            e = self.m.events[0]
            host = self.remote_label(e.remote, e.service)
            note, color = f"+  {stamp(e.wall)}   {e.app}  ·  {e.proto}  ·  {host}   first seen", GOLD
        if self.m.sample.warnings:
            note, color = " ! " + "  ·  ".join(self.m.sample.warnings), GOLD
        if self.notice:
            note, color = self.notice, MINT
        if not interactive and not self.m.sample.warnings:
            note, color = "Interface totals cover all users. App rates cover sampled TCP only.", SUB
        if self.bell and interactive:
            s.right(height - 2, width - 2, "BELL ON", MINT)
            note = clip(note, width - 13)
        s.put(height - 2, 2, clip(note, width - 4), color)
        if interactive:
            s.backgrounds[-1] = PANEL
            hints = "↑↓ select    / find    s sort    r IPs    ? help    q quit"
            if width >= 90:
                hints = "↑↓ select    ↵ inspect    / find    s sort    b baseline    r IPs    ? help    q quit"
            if self.typing:
                hints = "Enter  apply filter      Esc  clear filter"
            s.put(height - 1, 2, hints, SUB)
        return s

    def guide(self, s: Screen) -> Screen:
        guide = (
            ("1–5 / Tab", "Change views    ↑ ↓ or j k    Select"),
            ("Enter / Esc", "Inspect an app in Apps or Usage / return"),
            ("/", "Find a row. Enter applies, Esc clears"),
            ("s", "Sort by total rate, download, upload, name"),
            ("b", "Use current peers as a fresh baseline"),
            ("n", "First-contact bell  " + ("on" if self.bell else "off")),
            ("r", "Show or hide IPs on screen"),
            ("? / q", "Close help / quit"),
            ("", ""),
            ("Top graph", "All users, both directions scaled separately"),
            ("App rates", "Only sampled TCP. A dash means unavailable"),
            ("First contact", "New app, protocol, remote IP or port"),
            ("History", "Session only. NEW counts first contacts"),
            ("Usage", "TCP bytes by app, including closed apps"),
        )
        s.put(0, 2, "◉  THE WATCHER    /    KEYS & SCOPE", MINT, True, PANEL)
        for y, (key, label) in enumerate(guide, 2):
            s.put(y, 3, key, MINT, True)
            s.put(y, 20, label, TEXT)
        return s
