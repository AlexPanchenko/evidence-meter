"""Measurement store: find by the 7-column key, insert with its state map; rows are never updated.

Tables `computation_measurements` and `computation_state_maps` (migration 0003, data-model.md).
"""

import sqlite3

from evidence_meter.computation.domain.measurement import Measurement, MeasurementKey


def find(conn: sqlite3.Connection, key: MeasurementKey) -> Measurement | None:
    """Return the measurement stored under `key`, or None."""
    raise NotImplementedError


def insert(conn: sqlite3.Connection, measurement: Measurement, canonical_map: str) -> None:
    """Insert `measurement`, and its state map if new, as one unit: both rows or neither.

    `canonical_map` is the canonical JSON whose hash is `measurement.key.state_map_hash`. A second
    measurement with the same key raises `sqlite3.IntegrityError`.
    """
    raise NotImplementedError
