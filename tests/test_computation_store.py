"""T7: the measurement store on a migrated temporary database (F1 ADR 0008, 0009; data-model.md).

One test per acceptance criterion of T7; every value is invented.
"""

import dataclasses
import sqlite3
from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path

import pytest

from evidence_meter.computation.domain.measurement import Measurement, MeasurementKey
from evidence_meter.computation.infra.measurement_store import find, insert
from evidence_meter.platform.db import connect
from evidence_meter.platform.migrate import apply
from evidence_meter.shared.period import Period
from evidence_meter.shared.team import Team

MIGRATIONS = Path(__file__).resolve().parents[1] / "migrations"
MAP_A = '{"Doing":"started","Done":"done","Open":"excluded"}'
MAP_B = '{"Doing":"started","Done":"done"}'
KEY = MeasurementKey(
    team=Team("team-alpha"),
    period=Period("2026-10"),
    definition_id="metric-x",
    definition_version=1,
    definition_version_hash="defhash-1",
    snapshot_hash="snaphash-oct",
    state_map_hash="maphash-a",
)
MEASUREMENT = Measurement(
    key=KEY,
    outcome="value",
    value=3.5,
    passes_counted=4,
    issues_excluded=1,
    computed_at=datetime(2026, 11, 2, 9, 30, tzinfo=UTC),
)


@pytest.fixture
def conn(tmp_path: Path) -> Iterator[sqlite3.Connection]:
    db = tmp_path / "t.sqlite3"
    apply(db, MIGRATIONS)
    connection = connect(db)
    yield connection
    connection.close()


def _rows(conn: sqlite3.Connection, table: str) -> list[tuple[object, ...]]:
    return conn.execute(f"SELECT * FROM {table} ORDER BY id").fetchall()


def test_find_returns_none_before_insert_and_the_measurement_after(
    conn: sqlite3.Connection,
) -> None:
    assert find(conn, KEY) is None

    insert(conn, MEASUREMENT, MAP_A)

    assert find(conn, KEY) == MEASUREMENT


def test_second_insert_of_the_same_key_is_rejected_and_the_first_row_kept(
    conn: sqlite3.Connection,
) -> None:
    insert(conn, MEASUREMENT, MAP_A)
    before = _rows(conn, "computation_measurements")
    same_key_other_value = dataclasses.replace(MEASUREMENT, value=9.0)

    with pytest.raises(sqlite3.IntegrityError):
        insert(conn, same_key_other_value, MAP_A)

    assert _rows(conn, "computation_measurements") == before
    assert find(conn, KEY) == MEASUREMENT


def test_a_state_map_is_stored_once_with_its_first_use(conn: sqlite3.Connection) -> None:
    later = dataclasses.replace(
        MEASUREMENT,
        key=dataclasses.replace(KEY, definition_version=2, definition_version_hash="defhash-2"),
        computed_at=datetime(2026, 11, 5, 8, 0, tzinfo=UTC),
    )

    insert(conn, MEASUREMENT, MAP_A)
    insert(conn, later, MAP_A)

    maps = conn.execute(
        "SELECT state_map_hash, canonical_map, recorded_at FROM computation_state_maps"
    ).fetchall()
    assert len(maps) == 1
    state_map_hash, canonical_map, recorded_at = maps[0]
    assert (state_map_hash, canonical_map) == ("maphash-a", MAP_A)
    assert datetime.fromisoformat(recorded_at) == MEASUREMENT.computed_at
    assert find(conn, later.key) == later


def test_no_finished_passes_is_stored_with_an_empty_value(conn: sqlite3.Connection) -> None:
    empty = dataclasses.replace(MEASUREMENT, outcome="no_finished_passes", value=None)

    insert(conn, empty, MAP_A)

    assert find(conn, KEY) == empty
    assert conn.execute("SELECT value FROM computation_measurements").fetchall() == [(None,)]


@pytest.mark.parametrize(
    ("outcome", "value"),
    [
        ("no_finished_passes", 3.5),  # ADR 0009: no pass finished, so there is no value
        ("value", None),  # a value outcome must carry a value
        ("median", 3.5),  # outcome is a closed list
    ],
)
def test_an_outcome_and_value_that_disagree_are_rejected_and_nothing_is_stored(
    conn: sqlite3.Connection, outcome: str, value: float | None
) -> None:
    bad = dataclasses.replace(
        MEASUREMENT,
        key=dataclasses.replace(KEY, state_map_hash="maphash-b"),
        outcome=outcome,
        value=value,
    )

    with pytest.raises(sqlite3.IntegrityError):
        insert(conn, bad, MAP_B)

    assert _rows(conn, "computation_measurements") == []
    assert _rows(conn, "computation_state_maps") == []


def test_an_earlier_period_row_is_unchanged_after_a_later_insert(
    conn: sqlite3.Connection,
) -> None:
    insert(conn, MEASUREMENT, MAP_A)
    october = _rows(conn, "computation_measurements")
    november = dataclasses.replace(
        MEASUREMENT,
        key=dataclasses.replace(KEY, period=Period("2026-11"), snapshot_hash="snaphash-nov"),
        value=5.0,
        computed_at=datetime(2026, 12, 2, 9, 30, tzinfo=UTC),
    )

    insert(conn, november, MAP_A)

    assert _rows(conn, "computation_measurements")[:1] == october
    assert find(conn, KEY) == MEASUREMENT
    assert find(conn, november.key) == november
