"""Entry for `entrypoints`: import one team's snapshot file for one period (SAD flow 3).

The file is JSON in the snapshot shape (F1 ADR 0003):

    {"issues": [
        {"key": "PRJ-DEMO-1",
         "transitions": [{"from": null, "to": "Open", "at": "2026-10-01T09:00:00Z"}, ...],
         ...any other field...},
        ...
    ]}

Only issue key, from state, to state and the timestamp are kept (F1 ADR 0004); every other field,
person fields included, is dropped before anything is hashed or stored. `at` must carry a UTC
offset and is stored in UTC with `Z`. The canonical form of the kept fields (keys sorted, UTC
timestamps) is hashed with SHA-256. A snapshot with the same team, period and hash already stored
is a no-op; any other is inserted with its transitions in one transaction.

The caller checks that the period is closed before calling (flow 3); this entry does not.
A file that is unreadable, not JSON or not the snapshot shape gives `Refusal("snapshot_invalid")`
and writes nothing.
"""

import json
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from evidence_meter.collection.repo.snapshot_store import store
from evidence_meter.collection.service.snapshot import SnapshotInvalid, parse
from evidence_meter.shared.period import Period
from evidence_meter.shared.refusal import Refusal
from evidence_meter.shared.team import Team

__all__ = ["ImportResult", "import_snapshot"]


@dataclass(frozen=True)
class ImportResult:
    """What an import did: `stored` is False when an identical snapshot was already stored."""

    snapshot_hash: str
    issues: int
    transitions: int
    stored: bool


def import_snapshot(
    db: Path, file: Path, team: Team, period: Period, now: datetime
) -> ImportResult | Refusal:
    """Import the snapshot `file` for `team` and `period` into the database at `db`.

    `now` is the injected clock; it becomes `imported_at` (UTC, `Z`) of a new snapshot.
    """
    try:
        document = json.loads(file.read_text())
        snapshot = parse(document)
    except SnapshotInvalid as error:
        return _invalid(str(error))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as error:
        return _invalid(type(error).__name__)
    stored = store(
        db,
        team.id,
        period.value,
        snapshot.snapshot_hash,
        now.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
        [(t.issue_key, t.from_state, t.to_state, t.at) for t in snapshot.transitions],
    )
    return ImportResult(snapshot.snapshot_hash, snapshot.issues, len(snapshot.transitions), stored)


def _invalid(reason: str) -> Refusal:
    return Refusal("snapshot_invalid", f"snapshot file is not valid: {reason}")
