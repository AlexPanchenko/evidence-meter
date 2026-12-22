"""The `evidence-meter` command (`python -m evidence_meter`).

Entry point: parses arguments, calls the context handlers in order and dispatches events
(F1 ADR 0002). Replies and exit codes follow docs/features/metric-computation/contracts/cli.md.
"""

import argparse
import sqlite3
import sys
import traceback
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path

from evidence_meter import __version__
from evidence_meter.collection.handler.importer import import_snapshot
from evidence_meter.entrypoints.dispatch import Dispatcher
from evidence_meter.platform import config
from evidence_meter.shared.events import TrackerSnapshotCollected
from evidence_meter.shared.period import Period
from evidence_meter.shared.refusal import Refusal
from evidence_meter.shared.team import Team

EXIT_OK, EXIT_ERROR, EXIT_REFUSAL = 0, 1, 3


def _team(text: str) -> Team:
    try:
        return Team(text)
    except ValueError as error:
        raise argparse.ArgumentTypeError(str(error)) from error


def _period(text: str) -> Period:
    try:
        return Period(text)
    except ValueError as error:
        raise argparse.ArgumentTypeError(str(error)) from error


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="evidence-meter",
        description="Collect, compute, guard and report team metrics.",
    )
    parser.add_argument("--version", action="version", version=f"evidence-meter {__version__}")
    commands = parser.add_subparsers(dest="command", title="commands")
    imp = commands.add_parser("import", help="store one team's snapshot file for a closed period")
    imp.add_argument("snapshot_file", type=Path, metavar="<snapshot-file>")
    imp.add_argument("--team", required=True, type=_team)
    imp.add_argument("--period", required=True, type=_period, metavar="YYYY-MM")
    return parser


def _refuse(refusal: Refusal) -> int:
    print(f"Refused: {refusal.code}: {refusal.message}.", file=sys.stderr)
    return EXIT_REFUSAL


def _not_set_up(error: sqlite3.OperationalError) -> bool:
    """True when `make migrate` was never run: no database file, or one without the tables."""
    return "no such table" in str(error) or not config.load().db.exists()


def _import(args: argparse.Namespace, now: datetime, dispatcher: Dispatcher) -> int:
    team: Team = args.team
    period: Period = args.period
    # AC-06: the period is checked before the file is read.
    if not period.is_closed(now):
        return _refuse(
            Refusal("period_not_closed", "the period must be closed first; nothing stored")
        )
    result = import_snapshot(config.load().db, args.snapshot_file, team, period, now)
    if isinstance(result, Refusal):
        return _refuse(result)
    if not result.stored:
        print(
            f"Snapshot for {team.id}, {period.value} is identical to the stored one "
            f"({result.snapshot_hash}); nothing stored."
        )
        return EXIT_OK
    print(
        f"Imported snapshot for {team.id}, {period.value}: "
        f"{result.issues} issues, {result.transitions} transitions.\n"
        f"snapshot: {result.snapshot_hash}"
    )
    dispatcher.publish(TrackerSnapshotCollected(team, period, result.snapshot_hash))
    return EXIT_OK


def main(
    argv: list[str] | None = None,
    *,
    now: Callable[[], datetime] = lambda: datetime.now(UTC),
    dispatcher: Dispatcher | None = None,
) -> int:
    """Run one command and return its exit code; `now` and `dispatcher` are injected by tests."""
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.command is None:
        parser.print_help()
        return EXIT_OK
    try:
        return _import(args, now(), dispatcher or Dispatcher())
    except sqlite3.OperationalError as error:
        if _not_set_up(error):
            print(
                "Error: the database is not set up; run `make migrate` first. Nothing stored.",
                file=sys.stderr,
            )
        else:
            traceback.print_exc()
        return EXIT_ERROR
    except Exception:
        traceback.print_exc()
        return EXIT_ERROR
