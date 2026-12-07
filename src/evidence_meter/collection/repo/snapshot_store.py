"""Collection tables (0002): snapshots and their transitions, inserted once, never changed.

Rows arrive as text already in canonical form (UTC with Z); this module only stores them.
"""

import sqlite3
from collections.abc import Iterable


def exists(conn: sqlite3.Connection, team: str, period: str, snapshot_hash: str) -> bool:
    """True when this team and period already hold a snapshot with this hash."""
    row = conn.execute(
        "SELECT 1 FROM collection_snapshots WHERE team = ? AND period = ? AND snapshot_hash = ?",
        (team, period, snapshot_hash),
    ).fetchone()
    return row is not None


def insert(
    conn: sqlite3.Connection,
    team: str,
    period: str,
    snapshot_hash: str,
    imported_at: str,
    transitions: Iterable[tuple[str, str | None, str, str]],
) -> None:
    """Insert the snapshot and its transitions in the given order; the caller owns the transaction.

    `transitions` are (issue key, from state, to state, transitioned at); insert order is the
    canonical order (data-model.md).
    """
    cursor = conn.execute(
        "INSERT INTO collection_snapshots (team, period, snapshot_hash, imported_at) "
        "VALUES (?, ?, ?, ?)",
        (team, period, snapshot_hash, imported_at),
    )
    conn.executemany(
        "INSERT INTO collection_issue_transitions "
        "(snapshot_id, issue_key, from_state, to_state, transitioned_at) VALUES (?, ?, ?, ?, ?)",
        ((cursor.lastrowid, *row) for row in transitions),
    )
