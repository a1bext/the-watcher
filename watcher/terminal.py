"""TTY input and display. Keep control sequences isolated from data sources."""

from __future__ import annotations

import os
import select
import shutil
import signal
import sys
import termios
import time
import tty
from contextlib import contextmanager
from functools import lru_cache

from .extras import Notifier
from .ui import Dashboard, Screen

RESET = "\033[0m"
ARROWS = {b"A": "up", b"B": "down", b"C": "right", b"D": "left"}
KEYS = {9: "tab", 10: "enter", 13: "enter", 27: "esc", 127: "backspace", 8: "backspace"}


@lru_cache(maxsize=64)
def paint(color: str, backdrop: bool = False) -> str:
    rgb = ";".join(str(int(color[i:i + 2], 16)) for i in (1, 3, 5))
    return f"\033[{48 if backdrop else 38};2;{rgb}m"


def frame(screen: Screen, colors: bool) -> str:
    out = []
    for y, row in enumerate(screen.rows):
        out += [f"\033[{y + 1};1H", RESET]
        if colors:
            out.append(paint(screen.backgrounds[y], True))
        out.append("\033[2K")
        for part in row:
            if not part.text:
                continue
            out += [f"\033[{y + 1};{part.x + 1}H", RESET]
            if colors:
                out += [paint(part.color), paint(part.back or screen.backgrounds[y], True)]
            elif part.back:
                out.append("\033[7m")
            if part.bold:
                out.append("\033[1m")
            out.append(part.text)
    return "".join(out) + RESET


def keys(data: bytes):
    i = 0
    while i < len(data):
        if data[i:i + 2] in (b"\033[", b"\033O"):
            i += 2
            while i < len(data) and not 64 <= data[i] <= 126:
                i += 1
            if data[i:i + 1] in ARROWS:
                yield ARROWS[data[i:i + 1]]
        elif data[i] in KEYS:
            yield KEYS[data[i]]
        elif 32 <= data[i] < 127:
            yield chr(data[i])
        i += 1


@contextmanager
def fullscreen(fd: int):
    old = termios.tcgetattr(fd)
    previous = {}

    def stop(*_):
        raise KeyboardInterrupt

    try:
        for sig in (signal.SIGTERM, signal.SIGHUP, signal.SIGTSTP):
            previous[sig] = signal.signal(sig, stop)
        tty.setcbreak(fd)
        sys.stdout.write("\033[?1049h\033[?25l\033[?7l\033[2J")
        sys.stdout.flush()
        yield
    finally:
        for sig, handler in previous.items():
            signal.signal(sig, handler)
        termios.tcsetattr(fd, termios.TCSANOW, old)
        sys.stdout.write(RESET + "\033[?7h\033[?25h\033[?1049l")
        sys.stdout.flush()


def run(ui: Dashboard, source, interval: float, colors: bool,
        notifier: Notifier | None = None) -> None:
    fd = sys.stdin.fileno()
    deadline = time.monotonic() + interval
    dirty, last_size = True, None
    with fullscreen(fd):
        while True:
            now = time.monotonic()
            if now >= deadline:
                new = ui.m.update(source.read())
                ui.notice = ""
                if notifier and not notifier.tick(now, new):
                    notifier = None
                    ui.notice = "Desktop alerts disabled. Check your notification service."
                if new and ui.bell:
                    sys.stdout.write("\a")
                dirty = True
                deadline = max(deadline + interval, time.monotonic() + 0.02)
            dims = shutil.get_terminal_size((80, 24))
            if dirty or dims != last_size:
                screen = ui.render(*dims)
                sys.stdout.write(frame(screen, colors))
                sys.stdout.flush()
                dirty, last_size = False, dims
            wait = min(0.25, max(0, deadline - time.monotonic()))
            if select.select([fd], [], [], wait)[0]:
                data = os.read(fd, 128)
                if not data:
                    return
                if data.endswith(b"\033") and select.select([fd], [], [], 0.025)[0]:
                    data += os.read(fd, 32)
                for key in keys(data):
                    if notifier and key == "b" and not ui.typing and not ui.help:
                        notifier.pending = 0
                    if not ui.key(key):
                        return
                    dirty = True
