"""Run and inspect a synthetic earnings example."""

import argparse
import json
from pathlib import Path
import sqlite3

from .core import Estimate, Snapshot
from .store import inspect, run


def example(scenario: str) -> Snapshot:
    question = "Will fictional Acme report Q3 revenue above $1 billion?"
    cutoff = 1_800_000_000
    estimates = (
        Estimate("morning", question, cutoff - 900, cutoff - 840, 6200),
        Estimate("revision", question, cutoff - 120, cutoff + 180, 9100),
        Estimate("other", "Will Acme raise guidance?", cutoff - 60, cutoff - 60, 7700),
    )
    if scenario == "missing":
        estimates = estimates[1:]
    age = 300 if scenario == "stale" else 60
    return Snapshot(question, cutoff, estimates, cutoff - age, 5600)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", type=Path, default=Path(".marketharness/runs.db"))
    commands = parser.add_subparsers(dest="command", required=True)
    create = commands.add_parser("run", help="Record one offline decision")
    create.add_argument("id")
    create.add_argument("--scenario", choices=["base", "stale", "missing"], default="base")
    show = commands.add_parser("inspect", help="Read a saved run without executing it")
    show.add_argument("id")
    args = parser.parse_args()
    try:
        if args.command == "run":
            receipt = run(args.db, args.id, example(args.scenario))
        else:
            receipt = inspect(args.db, args.id)
    except KeyError:
        parser.error(f"No saved run named {args.id!r}")
    except (ValueError, OSError, sqlite3.Error) as exc:
        parser.error(str(exc))
    print(json.dumps(receipt, indent=2))


if __name__ == "__main__":
    main()
