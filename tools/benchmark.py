"""Measure an interactive session without retaining any terminal output."""

import argparse
import errno
import fcntl
import os
import platform
import pty
import select
import signal
import struct
import sys
import termios
import time
from pathlib import Path


def measure(seconds, live):
    master, slave = pty.openpty()
    fcntl.ioctl(slave, termios.TIOCSWINSZ, struct.pack("HHHH", 24, 100, 0, 0))
    program = Path(__file__).resolve().parents[1] / "the-watcher"
    args = [sys.executable, "-B", str(program), "--interval", "1"]
    if not live:
        args.append("--demo")
    start = time.monotonic()
    pid = os.fork()
    if not pid:
        try:
            os.close(master)
            for n in (0, 1, 2):
                os.dup2(slave, n)
            os.close(slave)
            os.environ.pop("COLUMNS", None)
            os.environ.pop("LINES", None)
            os.execv(sys.executable, args)
        finally:
            os._exit(127)
    os.close(slave)
    stopped = False
    try:
        while True:
            now = time.monotonic()
            if not stopped and now - start >= seconds:
                os.write(master, b"q")
                stopped = True
            if now - start > seconds + 10:
                raise TimeoutError("dashboard did not exit")
            if select.select([master], [], [], 0.05)[0]:
                try:
                    if not os.read(master, 65536):
                        break
                except OSError as exc:
                    if exc.errno != errno.EIO:  # Linux signals PTY closure with EIO.
                        raise
                    break
    finally:
        os.close(master)
        if not stopped or sys.exc_info()[0] is not None:
            try:
                os.kill(pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
        _, status, usage = os.wait4(pid, 0)
    if status or not stopped:
        raise SystemExit("The dashboard exited unexpectedly.")
    elapsed = time.monotonic() - start
    cpu = 100 * (usage.ru_utime + usage.ru_stime) / elapsed
    print(f"{elapsed:.2f} s    {cpu:.3f}% of one CPU    {usage.ru_maxrss / 1024:.2f} MiB peak RSS",
          flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seconds", type=int, default=60)
    parser.add_argument("--runs", type=int, default=3)
    parser.add_argument("--live", action="store_true", help="read local network metadata instead of demo data")
    options = parser.parse_args()
    if options.seconds < 2 or options.runs < 1:
        parser.error("use at least two seconds per run and at least one run")
    print(f"Python {platform.python_version()} · {platform.system()} {platform.release()} · "
          f"{'live' if options.live else 'synthetic demo'} · 100x24 · 1 s interval", flush=True)
    for _ in range(options.runs):
        measure(options.seconds, options.live)
