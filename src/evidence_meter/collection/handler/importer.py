"""Import one snapshot file for one team and period (sad §6 flow 3; F1 ADR 0003, 0004).

The period check (AC-06) is the caller's, before this runs; dispatching `TrackerSnapshotCollected`
after a new snapshot is the entry point's.
"""

from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from evidence_meter.collection.repo import snapshot_store
from evidence_meter.collection.repo.snapshot_file import SnapshotFileError, read
from evidence_meter.collection.service.snapshot import canonicalize, utc_text
from evidence_meter.platform.db import transaction
from evidence_meter.shared.period import Period
from evidence_meter.shared.refusal import Refusal
from evidence_meter.shared.team import Team

__all__ = ["ImportResult", "import_snapshot"]


@dataclass(frozen=True)
class ImportResult:
    """Counts and hash only, never an issue key. `stored` is False for an identical re-import."""

    snapshot_hash: str
    issues: int
    transitions: int
    stored: bool


def import_snapshot(
    db: Path, snapshot_file: Path, team: Team, period: Period, now: datetime
) -> ImportResult | Refusal:
    """Store the file's allowed fields as a new snapshot in one transaction, or say it is identical.

    An unreadable file, invalid JSON or a file without the snapshot shape is `snapshot_invalid` and
    writes nothing. `now` is the import time, from the caller's clock.
    """
    try:
        snapshot = canonicalize(read(snapshot_file))
    except SnapshotFileError:
        return Refusal(
            "snapshot_invalid", "the file is unreadable or not a snapshot; nothing stored"
        )
    with transaction(db) as conn:
        stored = not snapshot_store.exists(conn, team.id, period.value, snapshot.snapshot_hash)
        if stored:
            snapshot_store.insert(
                conn, team.id, period.value, snapshot.snapshot_hash, utc_text(now), snapshot.rows
            )
    return ImportResult(
        snapshot_hash=snapshot.snapshot_hash,
        issues=snapshot.issues,
        transitions=len(snapshot.rows),
        stored=stored,
    )
