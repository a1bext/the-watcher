"""Command-line entry point."""

from __future__ import annotations

import argparse
import csv
import json
import os
import shutil
import sys
import time
import zlib
from pathlib import Path

from . import __version__
from .demo import DemoSource
from .extras import Countries, Notifier
from .linux import LinuxSource
from .model import Monitor
from .terminal import run
from .ui import Dashboard

VIEWS = ["apps", "sockets", "contacts", "history", "usage"]


def parse_args(argv=None):
    parser = argparse.ArgumentParser(
        prog="the-watcher",
        description="Watch your Linux network connections locally. IPs are masked by default.",
    )
    parser.add_argument("-V", "--version", action="version", version=f"%(prog)s {__version__}")
    parser.add_argument("--demo", action="store_true", help="use synthetic data only")
    output = parser.add_mutually_exclusive_group()
    output.add_argument("--once", action="store_true", help="print a text snapshot and exit")
    output.add_argument("--json", action="store_true", help="print a socket snapshot as JSON and exit")
    parser.add_argument("-i", "--interval", type=float, default=1, metavar="SEC",
                        help="sample every 0.25 to 60 seconds (default 1)")
    parser.add_argument("--view", choices=VIEWS, default="apps", help="initial dashboard view")
    parser.add_argument("--loopback", action="store_true", help="include loopback peers and lo")
    parser.add_argument("--reveal", action="store_true", help="include raw IP addresses in output")
    parser.add_argument("--bell", action="store_true", help="ring the terminal bell at first contact")
    parser.add_argument("--no-color", action="store_true", help="use monochrome terminal controls")
    parser.add_argument("--all-users", action="store_true",
                        help="include all socket owners in this network namespace (requires root)")
    parser.add_argument("--notify", action="store_true",
                        help="send first-contact counts to the desktop using notify-send")
    parser.add_argument("--geoip", type=Path, metavar="CSV",
                        help="look up country codes in a local DB-IP format CSV or CSV.gz")
    args = parser.parse_args(argv)
    if args.all_users and args.demo:
        parser.error("--demo uses synthetic user data. Omit --all-users.")
    if args.notify and (args.once or args.json):
        parser.error("--notify needs the interactive view")
    if args.notify and os.geteuid() == 0:
        parser.error("--notify is only available without root")
    if not 0.25 <= args.interval <= 60:
        parser.error("interval must be between 0.25 and 60 seconds")
    return args


def main(argv=None) -> int:
    args = parse_args(argv)
    if not sys.platform.startswith("linux") and not args.demo:
        print("Live monitoring requires Linux.", file=sys.stderr)
        return 2
    interactive = sys.stdin.isatty() and sys.stdout.isatty() and not (args.once or args.json)
    notifier = None
    if args.notify:
        command = shutil.which("notify-send")
        if not interactive or not command:
            print("--notify requires a terminal and notify-send.", file=sys.stderr)
            return 2
        notifier = Notifier(command, args.demo)
    try:
        countries = Countries(args.geoip) if args.geoip else None
    except (OSError, ValueError, csv.Error, EOFError, zlib.error) as exc:
        print(f"Cannot load --geoip database ({type(exc).__name__}). "
              "Supply a readable CSV with start IP, end IP and country code.", file=sys.stderr)
        return 2
    try:
        if args.demo:
            source = DemoSource(args.interval)
            monitor = source.warm()
        else:
            try:
                source = LinuxSource(loopback=args.loopback, all_users=args.all_users)
            except PermissionError as exc:
                print(str(exc), file=sys.stderr)
                return 2
            monitor = Monitor(source.read())
            if not interactive:
                time.sleep(args.interval)
                monitor.update(source.read())
        monitor.countries = countries
        if args.json:
            print(json.dumps(monitor.snapshot(args.reveal, args.demo), indent=2))
        else:
            ui = Dashboard(monitor, args.demo, args.reveal, args.bell)
            ui.switch(VIEWS.index(args.view))
            if interactive:
                run(ui, source, args.interval, not args.no_color and "NO_COLOR" not in os.environ,
                    notifier=notifier)
            else:
                print(ui.render(120, 24, interactive=False).plain())
    except (KeyboardInterrupt, BrokenPipeError):
        return 0
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
