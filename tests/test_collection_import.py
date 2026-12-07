"""T5: import a snapshot file into immutable collection tables (AC-07, AC-12; F1 ADR 0003, 0004).

One test per Definition of Done item and acceptance criterion, on a migrated temporary database.
Every issue key and person value is invented.
"""

import hashlib
import json
import sqlite3
from datetime import UTC, datetime
from pathlib import Path

import pytest

from evidence_meter.collection.handler.importer import ImportResult, import_snapshot
from evidence_meter.platform.db import connect
from evidence_meter.platform.migrate import apply
from evidence_meter.shared.period import Period
from evidence_meter.shared.refusal import Refusal
from evidence_meter.shared.team import Team

MIGRATIONS = Path(__file__).resolve().parents[1] / "migrations"
FIXTURE = Path(__file__).resolve().parent / "fixtures" / "snapshots" / "team-alpha-2026-10.json"
ALPHA = Team("team-alpha")
OCTOBER = Period("2026-10")
NOW = datetime(2026, 11, 3, 9, 0, tzinfo=UTC)
LATER = datetime(2026, 11, 4, 9, 0, tzinfo=UTC)
PERSON_VALUES = (
    "Person Alpha-One",
    "person.beta-two@example.invalid",
    "Person Gamma-Three",
    "Person Delta-Four",
)
# The fixture's canonical form, written by hand: allowed fields only, keys sorted, no spaces,
# transitions by issue key then time, timestamps in UTC with Z (10:00+02:00 is 08:00Z).
CANONICAL = (
    '[{"from_state":null,"issue_key":"PRJ-DEMO-1","to_state":"Open",'
    '"transitioned_at":"2026-09-28T12:00:00Z"},'
    '{"from_state":"Open","issue_key":"PRJ-DEMO-1","to_state":"In Progress",'
    '"transitioned_at":"2026-10-01T09:00:00Z"},'
    '{"from_state":"In Progress","issue_key":"PRJ-DEMO-1","to_state":"Won\'t Do",'
    '"transitioned_at":"2026-10-03T11:15:00Z"},'
    '{"from_state":null,"issue_key":"PRJ-DEMO-2","to_state":"Open",'
    '"transitioned_at":"2026-10-02T08:00:00Z"},'
    '{"from_state":"Open","issue_key":"PRJ-DEMO-2","to_state":"In Progress",'
    '"transitioned_at":"2026-10-05T08:00:00Z"},'
    '{"from_state":"In Progress","issue_key":"PRJ-DEMO-2","to_state":"Done",'
    '"transitioned_at":"2026-10-09T16:30:00Z"}]'
)


@pytest.fixture
def db(tmp_path: Path) -> Path:
    path = tmp_path / "t.sqlite3"
    apply(path, MIGRATIONS)
    return path


def _rows(db: Path, table: str) -> list[tuple[object, ...]]:
    conn = connect(db)
    try:
        return conn.execute(f"SELECT * FROM {table} ORDER BY id").fetchall()
    finally:
        conn.close()


def _write(tmp_path: Path, name: str, data: object) -> Path:
    path = tmp_path / name
    path.write_text(json.dumps(data) if not isinstance(data, str) else data)
    return path


def test_import_stores_one_snapshot_with_its_transitions_in_canonical_order(db: Path) -> None:
    result = import_snapshot(db, FIXTURE, ALPHA, OCTOBER, NOW)

    assert result == ImportResult(
        snapshot_hash=hashlib.sha256(CANONICAL.encode()).hexdigest(),
        issues=2,
        transitions=6,
        stored=True,
    )
    snapshots = _rows(db, "collection_snapshots")
    assert [row[1:] for row in snapshots] == [
        ("team-alpha", "2026-10", result.snapshot_hash, "2026-11-03T09:00:00Z")
    ]
    transitions = _rows(db, "collection_issue_transitions")
    assert [row[1:] for row in transitions] == [
        (snapshots[0][0], "PRJ-DEMO-1", None, "Open", "2026-09-28T12:00:00Z"),
        (snapshots[0][0], "PRJ-DEMO-1", "Open", "In Progress", "2026-10-01T09:00:00Z"),
        (snapshots[0][0], "PRJ-DEMO-1", "In Progress", "Won't Do", "2026-10-03T11:15:00Z"),
        (snapshots[0][0], "PRJ-DEMO-2", None, "Open", "2026-10-02T08:00:00Z"),
        (snapshots[0][0], "PRJ-DEMO-2", "Open", "In Progress", "2026-10-05T08:00:00Z"),
        (snapshots[0][0], "PRJ-DEMO-2", "In Progress", "Done", "2026-10-09T16:30:00Z"),
    ]


def test_person_fields_in_the_file_never_reach_a_table(db: Path) -> None:
    # F1 ADR 0004: the allow-list is the only boundary.
    import_snapshot(db, FIXTURE, ALPHA, OCTOBER, NOW)

    conn = connect(db)
    try:
        dump = "\n".join(conn.iterdump())
    finally:
        conn.close()
    for value in PERSON_VALUES:
        assert value not in dump
    assert "Invented task two" not in dump


def test_identical_reimport_stores_nothing(db: Path) -> None:
    first = import_snapshot(db, FIXTURE, ALPHA, OCTOBER, NOW)
    snapshots = _rows(db, "collection_snapshots")
    transitions = _rows(db, "collection_issue_transitions")

    again = import_snapshot(db, FIXTURE, ALPHA, OCTOBER, LATER)

    assert isinstance(first, ImportResult)
    assert isinstance(again, ImportResult)
    assert again.stored is False
    assert again.snapshot_hash == first.snapshot_hash
    assert _rows(db, "collection_snapshots") == snapshots
    assert _rows(db, "collection_issue_transitions") == transitions


def test_a_different_file_is_a_new_snapshot_and_the_old_one_stays(db: Path, tmp_path: Path) -> None:
    data = json.loads(FIXTURE.read_text())
    data["issues"][0]["transitions"][2]["at"] = "2026-10-10T16:30:00Z"
    corrected = _write(tmp_path, "corrected.json", data)
    first = import_snapshot(db, FIXTURE, ALPHA, OCTOBER, NOW)

    second = import_snapshot(db, corrected, ALPHA, OCTOBER, LATER)

    assert isinstance(first, ImportResult)
    assert isinstance(second, ImportResult)
    assert second.stored is True
    assert second.snapshot_hash != first.snapshot_hash
    hashes = [row[3] for row in _rows(db, "collection_snapshots")]
    assert hashes == [first.snapshot_hash, second.snapshot_hash]
    assert len(_rows(db, "collection_issue_transitions")) == 12


def test_hash_is_unchanged_by_key_order_and_whitespace(db: Path, tmp_path: Path) -> None:
    data = json.loads(FIXTURE.read_text())
    reordered = {
        "issues": [
            {key: issue[key] for key in reversed(list(issue))}
            | {
                "transitions": [
                    {key: t[key] for key in reversed(list(t))} for t in issue["transitions"]
                ]
            }
            for issue in reversed(data["issues"])
        ]
    }
    reformatted = _write(tmp_path, "reformatted.json", json.dumps(reordered, indent=7) + "\n\n")
    first = import_snapshot(db, FIXTURE, ALPHA, OCTOBER, NOW)

    again = import_snapshot(db, reformatted, ALPHA, OCTOBER, LATER)

    assert isinstance(first, ImportResult)
    assert isinstance(again, ImportResult)
    assert again.snapshot_hash == first.snapshot_hash
    assert again.stored is False


def test_the_same_instant_in_another_offset_gives_the_same_hash(db: Path, tmp_path: Path) -> None:
    data = json.loads(FIXTURE.read_text())
    data["issues"][0]["transitions"][1]["at"] = "2026-10-05T08:00:00Z"  # was 10:00+02:00
    in_utc = _write(tmp_path, "utc.json", data)

    first = import_snapshot(db, FIXTURE, ALPHA, OCTOBER, NOW)
    again = import_snapshot(db, in_utc, ALPHA, OCTOBER, LATER)

    assert isinstance(first, ImportResult)
    assert isinstance(again, ImportResult)
    assert again.snapshot_hash == first.snapshot_hash


def test_a_snapshot_for_one_team_is_not_a_snapshot_for_another(db: Path) -> None:
    # AC-07: collection must run for each team; a snapshot is stored per team and period.
    alpha = import_snapshot(db, FIXTURE, ALPHA, OCTOBER, NOW)
    beta = import_snapshot(db, FIXTURE, Team("team-beta"), OCTOBER, LATER)

    assert isinstance(alpha, ImportResult)
    assert isinstance(beta, ImportResult)
    assert beta.stored is True
    teams = [(row[1], row[2]) for row in _rows(db, "collection_snapshots")]
    assert teams == [("team-alpha", "2026-10"), ("team-beta", "2026-10")]


SHAPE_ERRORS = {
    "not-json": "{ this is not json",
    "not-an-object": [],
    "no-issues": {"tickets": []},
    "issues-not-a-list": {"issues": {"key": "PRJ-DEMO-9"}},
    "issue-without-key": {"issues": [{"transitions": []}]},
    "issue-without-transitions": {"issues": [{"key": "PRJ-DEMO-9"}]},
    "transition-without-to": {
        "issues": [
            {"key": "PRJ-DEMO-9", "transitions": [{"from": None, "at": "2026-10-01T00:00Z"}]}
        ]
    },
    "timestamp-not-iso": {
        "issues": [
            {"key": "PRJ-DEMO-9", "transitions": [{"from": None, "to": "Open", "at": "yesterday"}]}
        ]
    },
    "timestamp-without-offset": {
        "issues": [
            {
                "key": "PRJ-DEMO-9",
                "transitions": [{"from": None, "to": "Open", "at": "2026-10-01T09:00:00"}],
            }
        ]
    },
}


@pytest.mark.parametrize("content", SHAPE_ERRORS.values(), ids=SHAPE_ERRORS.keys())
def test_a_file_without_the_snapshot_shape_is_refused_and_writes_nothing(
    db: Path, tmp_path: Path, content: object
) -> None:
    # AC-12
    path = _write(tmp_path, "bad.json", content)

    result = import_snapshot(db, path, ALPHA, OCTOBER, NOW)

    assert isinstance(result, Refusal)
    assert result.code == "snapshot_invalid"
    assert "PRJ-DEMO" not in result.message
    assert _rows(db, "collection_snapshots") == []
    assert _rows(db, "collection_issue_transitions") == []


@pytest.mark.parametrize("name", ["absent.json", "a-directory"])
def test_an_unreadable_file_is_refused_and_writes_nothing(
    db: Path, tmp_path: Path, name: str
) -> None:
    # AC-12
    (tmp_path / "a-directory").mkdir()

    result = import_snapshot(db, tmp_path / name, ALPHA, OCTOBER, NOW)

    assert isinstance(result, Refusal)
    assert result.code == "snapshot_invalid"
    assert _rows(db, "collection_snapshots") == []


def test_a_failed_insert_leaves_no_partial_snapshot(db: Path) -> None:
    # One transaction: a transition insert that fails rolls back the snapshot row too.
    conn = sqlite3.connect(db)
    conn.execute(
        "CREATE TRIGGER fail_second_issue BEFORE INSERT ON collection_issue_transitions "
        "WHEN NEW.issue_key = 'PRJ-DEMO-2' BEGIN SELECT RAISE(ABORT, 'injected'); END"
    )
    conn.commit()
    conn.close()

    with pytest.raises(sqlite3.IntegrityError):
        import_snapshot(db, FIXTURE, ALPHA, OCTOBER, NOW)

    assert _rows(db, "collection_snapshots") == []
    assert _rows(db, "collection_issue_transitions") == []
