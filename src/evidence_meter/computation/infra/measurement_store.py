"""Measurement store: find by the 7-column key, insert with its state map; rows are never updated.

Tables `computation_measurements` and `computation_state_maps` (migration 0003, data-model.md).
"""

import sqlite3
from datetime import datetime

from evidence_meter.computation.domain.measurement import Measurement, MeasurementKey
from evidence_meter.shared.period import Period
from evidence_meter.shared.team import Team

_KEY_WHERE = (
    "team = ? AND period = ? AND definition_id = ? AND definition_version = ? "
    "AND definition_version_hash = ? AND snapshot_hash = ? AND state_map_hash = ?"
)


def _key_params(key: MeasurementKey) -> tuple[str, str, str, int, str, str, str]:
    return (
        key.team.id,
        key.period.value,
        key.definition_id,
        key.definition_version,
        key.definition_version_hash,
        key.snapshot_hash,
        key.state_map_hash,
    )


def find(conn: sqlite3.Connection, key: MeasurementKey) -> Measurement | None:
    """Return the measurement stored under `key`, or None."""
    row = conn.execute(
        "SELECT outcome, value, passes_counted, issues_excluded, computed_at "
        f"FROM computation_measurements WHERE {_KEY_WHERE}",
        _key_params(key),
    ).fetchone()
    if row is None:
        return None
    outcome, value, passes_counted, issues_excluded, computed_at = row
    return Measurement(
        key=MeasurementKey(
            team=Team(key.team.id),
            period=Period(key.period.value),
            definition_id=key.definition_id,
            definition_version=key.definition_version,
            definition_version_hash=key.definition_version_hash,
            snapshot_hash=key.snapshot_hash,
            state_map_hash=key.state_map_hash,
        ),
        outcome=outcome,
        value=value,
        passes_counted=passes_counted,
        issues_excluded=issues_excluded,
        computed_at=datetime.fromisoformat(computed_at),
    )


def insert(conn: sqlite3.Connection, measurement: Measurement, canonical_map: str) -> None:
    """Insert `measurement`, and its state map if new, as one unit: both rows or neither.

    `canonical_map` is the canonical JSON whose hash is `measurement.key.state_map_hash`. A second
    measurement with the same key raises `sqlite3.IntegrityError`.
    """
    key = measurement.key
    computed_at = measurement.computed_at.isoformat()
    conn.execute("SAVEPOINT computation_insert")
    try:
        conn.execute(
            "INSERT INTO computation_state_maps (state_map_hash, canonical_map, recorded_at) "
            "VALUES (?, ?, ?) ON CONFLICT (state_map_hash) DO NOTHING",
            (key.state_map_hash, canonical_map, computed_at),
        )
        conn.execute(
            "INSERT INTO computation_measurements (team, period, definition_id, "
            "definition_version, definition_version_hash, snapshot_hash, state_map_hash, "
            "outcome, value, passes_counted, issues_excluded, computed_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                *_key_params(key),
                measurement.outcome,
                measurement.value,
                measurement.passes_counted,
                measurement.issues_excluded,
                computed_at,
            ),
        )
    except BaseException:
        conn.execute("ROLLBACK TO computation_insert")
        conn.execute("RELEASE computation_insert")
        raise
    conn.execute("RELEASE computation_insert")
