"""Store a snapshot and its transitions in the collection tables, in one transaction."""

from collections.abc import Iterable
from pathlib import Path

from evidence_meter.platform.db import transaction

TransitionRow = tuple[str, str | None, str, str]


def store(
    db: Path,
    team: str,
    period: str,
    snapshot_hash: str,
    imported_at: str,
    transitions: Iterable[TransitionRow],
) -> bool:
    """Insert the snapshot unless the same team, period and hash exist; return True if inserted."""
    with transaction(db) as conn:
        existing = conn.execute(
            "SELECT 1 FROM collection_snapshots"
            " WHERE team = ? AND period = ? AND snapshot_hash = ?",
            (team, period, snapshot_hash),
        ).fetchone()
        if existing is not None:
            return False
        cursor = conn.execute(
            "INSERT INTO collection_snapshots (team, period, snapshot_hash, imported_at)"
            " VALUES (?, ?, ?, ?)",
            (team, period, snapshot_hash, imported_at),
        )
        conn.executemany(
            "INSERT INTO collection_issue_transitions"
            " (snapshot_id, issue_key, from_state, to_state, transitioned_at)"
            " VALUES (?, ?, ?, ?, ?)",
            [(cursor.lastrowid, *row) for row in transitions],
        )
        return True
