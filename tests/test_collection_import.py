"""T5: import a snapshot file into immutable collection tables (PRD AC-07 precondition, AC-12;
F1 ADR 0003, 0004; data-model.md collection tables; sad.md flow 3).

Integration tests on a migrated temporary database. The synthetic fixture is
`tests/fixtures/snapshots/team-alpha-2026-10.json`: two issues, five transitions, and person
fields (`assignee`, `reporter`, `author`) whose values all contain `person-`.
Every value is invented.
"""

import copy
import json
import re
import sqlite3
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest

from evidence_meter.collection.handler.snapshot_import import ImportResult, import_snapshot
from evidence_meter.platform.migrate import apply
from evidence_meter.shared.period import Period
from evidence_meter.shared.refusal import Refusal
from evidence_meter.shared.team import Team

ROOT = Path(__file__).resolve().parents[1]
MIGRATIONS = ROOT / "migrations"
FIXTURE = ROOT / "tests" / "fixtures" / "snapshots" / "team-alpha-2026-10.json"
TEAM = Team("team-alpha")
PERIOD = Period("2026-10")
NOW = datetime(2026, 11, 2, 9, 30, tzinfo=UTC)
LATER = datetime(2026, 11, 3, 10, 0, tzinfo=UTC)
PERSON_MARK = "person-"

# The fixture's transitions as they must be stored: allowed fields only, in file order.
EXPECTED_TRANSITIONS = [
    ("PRJ-DEMO-1", None, "Open", "2026-09-28T08:00:00Z"),
    ("PRJ-DEMO-1", "Open", "Doing", "2026-10-01T09:00:00Z"),
    ("PRJ-DEMO-1", "Doing", "Done", "2026-10-03T21:00:00Z"),
    ("PRJ-DEMO-2", None, "Open", "2026-10-05T10:00:00Z"),
    ("PRJ-DEMO-2", "Open", "Doing", "2026-10-06T12:30:00Z"),
]


@pytest.fixture
def db(tmp_path: Path) -> Path:
    path = tmp_path / "t.sqlite3"
    apply(path, MIGRATIONS)
    return path


def _document() -> dict[str, Any]:
    return json.loads(FIXTURE.read_text())


def _write(tmp_path: Path, name: str, text: str) -> Path:
    path = tmp_path / name
    path.write_text(text)
    return path


def _reversed_keys(value: Any) -> Any:
    """The same JSON value with every object's keys in reverse order."""
    if isinstance(value, dict):
        return {key: _reversed_keys(value[key]) for key in reversed(list(value))}
    if isinstance(value, list):
        return [_reversed_keys(item) for item in value]
    return value


def _rows(db: Path, sql: str) -> list[tuple[Any, ...]]:
    conn = sqlite3.connect(db)
    try:
        return conn.execute(sql).fetchall()
    finally:
        conn.close()


def _snapshots(db: Path) -> list[tuple[Any, ...]]:
    return _rows(
        db, "SELECT team, period, snapshot_hash, imported_at FROM collection_snapshots ORDER BY id"
    )


def _transitions(db: Path) -> list[tuple[Any, ...]]:
    return _rows(
        db,
        "SELECT issue_key, from_state, to_state, transitioned_at"
        " FROM collection_issue_transitions ORDER BY id",
    )


def _import(db: Path, file: Path, now: datetime = NOW) -> ImportResult:
    result = import_snapshot(db, file, TEAM, PERIOD, now)
    assert isinstance(result, ImportResult), result
    return result


def test_new_snapshot_stores_one_row_and_the_allowed_fields_of_each_transition(db: Path) -> None:
    result = _import(db, FIXTURE)

    assert result.stored is True
    assert (result.issues, result.transitions) == (2, 5)
    assert re.fullmatch(r"[0-9a-f]{64}", result.snapshot_hash)
    assert _snapshots(db) == [
        ("team-alpha", "2026-10", result.snapshot_hash, "2026-11-02T09:30:00Z")
    ]
    assert _transitions(db) == EXPECTED_TRANSITIONS


def test_person_fields_in_the_file_never_reach_a_table(db: Path) -> None:
    """F1 ADR 0004: no cell of any table, and no byte of the database file, holds a person value."""
    _import(db, FIXTURE)

    tables = [name for (name,) in _rows(db, "SELECT name FROM sqlite_master WHERE type='table'")]
    for table in tables:
        for row in _rows(db, f"SELECT * FROM {table}"):
            assert not any(PERSON_MARK in str(cell) for cell in row), (table, row)
    assert PERSON_MARK.encode() not in db.read_bytes()


def test_identical_reimport_stores_nothing_and_returns_the_stored_hash(db: Path) -> None:
    first = _import(db, FIXTURE)
    before = (_snapshots(db), _transitions(db))

    again = _import(db, FIXTURE, now=LATER)

    assert again.stored is False
    assert again.snapshot_hash == first.snapshot_hash
    assert (_snapshots(db), _transitions(db)) == before


def test_different_file_for_the_same_team_and_period_is_a_new_snapshot(
    db: Path, tmp_path: Path
) -> None:
    first = _import(db, FIXTURE)
    corrected = _document()
    corrected["issues"][1]["transitions"].append(
        {"from": "Doing", "to": "Done", "at": "2026-10-08T16:00:00Z"}
    )

    second = _import(db, _write(tmp_path, "corrected.json", json.dumps(corrected)), now=LATER)

    assert second.stored is True
    assert second.snapshot_hash != first.snapshot_hash
    assert [row[2] for row in _snapshots(db)] == [first.snapshot_hash, second.snapshot_hash]
    assert len(_transitions(db)) == 5 + 6  # first snapshot's 5 rows kept, second adds its 6


def test_hash_is_unchanged_by_key_order_and_whitespace_in_the_file(
    db: Path, tmp_path: Path
) -> None:
    compact = _write(tmp_path, "compact.json", json.dumps(_document(), separators=(",", ":")))
    reordered = _write(
        tmp_path, "reordered.json", "\n\n" + json.dumps(_reversed_keys(_document()), indent=7)
    )

    first = _import(db, compact)
    second = _import(db, reordered, now=LATER)

    assert second.snapshot_hash == first.snapshot_hash
    assert second.stored is False


def test_hash_is_unchanged_by_person_and_other_dropped_fields(db: Path, tmp_path: Path) -> None:
    """F1 ADR 0004: the canonical form holds the allowed fields only."""
    stripped = copy.deepcopy(_document())
    for issue in stripped["issues"]:
        for field in ("summary", "assignee", "reporter"):
            del issue[field]
        for transition in issue["transitions"]:
            del transition["author"]

    first = _import(db, FIXTURE)
    second = _import(db, _write(tmp_path, "stripped.json", json.dumps(stripped)), now=LATER)

    assert second.snapshot_hash == first.snapshot_hash
    assert second.stored is False


def test_timestamps_with_an_offset_are_stored_and_hashed_in_utc(db: Path, tmp_path: Path) -> None:
    """F1 ADR 0003, 0006: the same instants written with +02:00 give the same rows and hash."""
    shifted = _document()
    # 09:00Z == 11:00+02:00 on 2026-10-01; 21:00Z == 23:00+02:00 on 2026-10-03
    shifted["issues"][0]["transitions"][1]["at"] = "2026-10-01T11:00:00+02:00"
    shifted["issues"][0]["transitions"][2]["at"] = "2026-10-03T23:00:00+02:00"

    first = _import(db, _write(tmp_path, "shifted.json", json.dumps(shifted)))

    assert _transitions(db) == EXPECTED_TRANSITIONS
    assert _import(db, FIXTURE, now=LATER).snapshot_hash == first.snapshot_hash


def _invalid_files() -> dict[str, str | None]:
    """Each way a file is unreadable, not JSON or not the snapshot shape (PRD AC-12)."""
    no_key = _document()
    del no_key["issues"][0]["key"]
    no_to = _document()
    del no_to["issues"][0]["transitions"][0]["to"]
    bad_at = _document()
    bad_at["issues"][0]["transitions"][0]["at"] = "yesterday"
    naive_at = _document()
    naive_at["issues"][0]["transitions"][0]["at"] = "2026-10-01T09:00:00"
    no_transitions = _document()
    del no_transitions["issues"][1]["transitions"]
    return {
        "missing file": None,
        "not json": "{ this is not json",
        "top level is a list": "[]",
        "no issues": "{}",
        "issues not a list": '{"issues": "PRJ-DEMO-1"}',
        "issue without key": json.dumps(no_key),
        "issue without transitions": json.dumps(no_transitions),
        "transition without to state": json.dumps(no_to),
        "timestamp not ISO 8601": json.dumps(bad_at),
        "timestamp without offset": json.dumps(naive_at),
    }


@pytest.mark.parametrize("case", list(_invalid_files()))
def test_invalid_file_is_refused_as_snapshot_invalid_and_writes_nothing(
    db: Path, tmp_path: Path, case: str
) -> None:
    text = _invalid_files()[case]
    file = tmp_path / "snapshot.json"
    if text is not None:
        file.write_text(text)

    result = import_snapshot(db, file, TEAM, PERIOD, NOW)

    assert isinstance(result, Refusal)
    assert result.code == "snapshot_invalid"
    assert "PRJ-DEMO" not in result.message
    assert PERSON_MARK not in result.message
    assert _snapshots(db) == []
    assert _transitions(db) == []
