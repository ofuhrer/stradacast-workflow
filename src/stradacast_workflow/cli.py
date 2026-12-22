"""Local, single-writer workflow commands."""

import argparse
import fcntl
import logging
import time
from datetime import UTC, datetime
from pathlib import Path

from stradacast.geography import CANTONS
from stradacast.ogd import AcquisitionError

from .pipelines.local import Local
from .publication.viewer import entries
from .scheduling.cycles import available, due, latest_cycle, update


def cycle(text):
    t = datetime.fromisoformat(text)
    if (
        t.tzinfo is None
        or t.utcoffset() != UTC.utcoffset(None)
        or t.minute
        or t.second
        or t.microsecond
    ):
        raise argparse.ArgumentTypeError(
            "Use an exact UTC hour, e.g. 2026-12-22T12:00Z"
        )
    return t


def parser():
    cli = argparse.ArgumentParser(prog="stradacast-workflow")
    commands = cli.add_subparsers(dest="command", required=True)
    for name, help_text in (
        ("run", "Advance through one issue time and publish matching forecasts"),
        ("watch", "Poll OGD, advance hourly and retry recent releases"),
        ("serve", "Serve the built viewer and published files on loopback"),
        ("status", "List local publications"),
    ):
        sub = commands.add_parser(name, help=help_text)
        sub.add_argument(
            "--root",
            type=Path,
            required=True,
            help="Single network and analysis history",
        )
        sub.add_argument("--mode", choices=("light", "full"), default="light")
        if name != "status":
            sub.add_argument(
                "--frontend", type=Path, default=Path("../stradacast-frontend")
            )
        if name == "serve":
            sub.add_argument("--port", type=int, default=5180)
        if name not in ("run", "watch"):
            continue
        sub.add_argument(
            "--config",
            type=Path,
            required=True,
            help="Core TOML, e.g. configs/basel.toml",
        )
        sub.add_argument(
            "--canton",
            type=str.upper,
            choices=CANTONS,
            help="Override the TOML canton selection",
        )
        sub.add_argument(
            "--history-hours",
            type=int,
            default=2,
            help="Initial history length before the first cycle",
        )
        sub.add_argument(
            "--hours",
            type=int,
            help="Cap forecast hours per model (default: native horizons)",
        )
        sub.add_argument(
            "--models", nargs="+", choices=("ch1", "ch2"), default=["ch1", "ch2"]
        )
        if name == "run":
            sub.add_argument(
                "--cycle",
                type=cycle,
                help="Explicit UTC issue time (default: latest shared cycle with KENDA)",
            )
        else:
            sub.add_argument(
                "--interval",
                type=int,
                default=300,
                help="Seconds between polls (minimum 60)",
            )
    return cli


def main(argv=None):
    cli = parser()
    args = cli.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
    root = args.root.resolve()
    feed = root / "published" / args.mode
    if args.command == "status":
        for r in entries(feed):
            print(
                r["cycle"],
                r["model"],
                args.mode,
                r["trajectoryCount"],
                "trajectories",
                len(r["times"]),
                "frames",
            )
        return 0
    frontend = args.frontend.resolve()
    if args.command == "serve":
        from .publication.server import serve

        serve(frontend / "dist", feed, args.port)
        return 0
    if not (frontend / "tools/publish.py").is_file():
        cli.error(
            "Set --frontend to a StradaCast viewer checkout containing tools/publish.py"
        )
    watch = args.command == "watch"
    if args.history_hours < 1 or args.hours is not None and not 1 <= args.hours <= 120:
        cli.error(
            "Use positive history hours and a forecast cap between 1 and 120 hours"
        )
    if watch and args.interval < 60:
        cli.error("Poll at intervals of at least 60 seconds")
    if not watch and args.cycle and not due(args.cycle, args.models):
        cli.error(
            "No selected model issues at this hour. CH1 runs every 3 hours and CH2 every 6."
        )
    root.mkdir(exist_ok=True, parents=True)
    with (root / ".writer.lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            cli.error(f"Another writer is using {root}")
        job = None
        while True:
            try:
                if not watch and args.cycle:
                    first = end = args.cycle
                else:
                    latest = available(datetime.now(UTC))
                    first = latest_cycle(latest, args.models)
                    end = latest if watch else first
                if job is None:
                    job = Local(
                        root, args.config, first, args.history_hours, args.canton
                    )
                update(job, frontend, args.mode, end, args.models, args.hours, watch)
                logging.info("Published %s", feed / "catalog.json")
            except AcquisitionError as exc:
                logging.error("%s", exc)
                if not watch:
                    return 1
            if not watch:
                return 0
            time.sleep(args.interval)
