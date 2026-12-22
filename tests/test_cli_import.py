"""T9: the `import` command and the in-process dispatcher (AC-06, AC-07, AC-12; cli.md, ADR 0002).

End to end in process on a migrated temporary database; the clock and the dispatcher are injected.
Every value is invented.
"""

import sqlite3
from datetime import UTC, datetime
from pathlib import Path

import pytest

from evidence_meter.entrypoints import cli
from evidence_meter.entrypoints.dispatch import Dispatcher
from evidence_meter.platform.db import connect
from evidence_meter.platform.migrate import apply
from evidence_meter.shared.events import MetricComputed, TrackerSnapshotCollected
from evidence_meter.shared.period import Period
from evidence_meter.shared.team import Team

MIGRATIONS = Path(__file__).resolve().parents[1] / "migrations"
FIXTURE = Path(__file__).resolve().parent / "fixtures" / "snapshots" / "team-alpha-2026-10.json"
NOW = datetime(2026, 11, 3, 9, 0, tzinfo=UTC)
TABLES = ("collection_snapshots", "collection_issue_transitions")
ARGS = ["--team", "team-alpha", "--period", "2026-10"]


@pytest.fixture
def db(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    path = tmp_path / "t.sqlite3"
    apply(path, MIGRATIONS)
    monkeypatch.setenv("EVIDENCE_METER_DB", str(path))
    return path


@pytest.fixture
def events() -> list[object]:
    return []


@pytest.fixture
def run(db: Path, events: list[object], capsys: pytest.CaptureFixture[str]):
    dispatcher = Dispatcher()
    dispatcher.subscribe(TrackerSnapshotCollected, events.append)

    def _run(*argv: str, now: datetime = NOW) -> tuple[int, str, str]:
        code = cli.main(list(argv), now=lambda: now, dispatcher=dispatcher)
        captured = capsys.readouterr()
        return code, captured.out, captured.err

    return _run


def _count(db: Path) -> dict[str, int]:
    conn = connect(db)
    try:
        return {t: conn.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] for t in TABLES}
    finally:
        conn.close()


def _hash(db: Path) -> str:
    conn = connect(db)
    try:
        return conn.execute("SELECT snapshot_hash FROM collection_snapshots").fetchone()[0]
    finally:
        conn.close()


def test_new_file_is_stored_and_replied(run, db: Path, events: list[object]) -> None:
    code, out, err = run("import", str(FIXTURE), *ARGS)
    assert code == 0
    assert err == ""
    # The fixture holds 2 issues and 6 transitions (see test_collection_import).
    digest = _hash(db)
    assert out == (
        f"Imported snapshot for team-alpha, 2026-10: 2 issues, 6 transitions.\nsnapshot: {digest}\n"
    )
    assert _count(db) == {"collection_snapshots": 1, "collection_issue_transitions": 6}
    assert events == [TrackerSnapshotCollected(Team("team-alpha"), Period("2026-10"), digest)]


def test_identical_file_stores_nothing_and_dispatches_nothing_more(
    run, db: Path, events: list[object]
) -> None:
    run("import", str(FIXTURE), *ARGS)
    code, out, err = run("import", str(FIXTURE), *ARGS)
    digest = _hash(db)
    assert code == 0
    assert err == ""
    assert out == (
        f"Snapshot for team-alpha, 2026-10 is identical to the stored one ({digest});"
        " nothing stored.\n"
    )
    assert _count(db) == {"collection_snapshots": 1, "collection_issue_transitions": 6}
    assert len(events) == 1


@pytest.mark.parametrize("content", ["not json", "{}", '{"issues": "x"}', ""])
def test_invalid_file_is_refused(
    run, db: Path, events: list[object], tmp_path: Path, content: str
) -> None:
    bad = tmp_path / "bad.json"
    bad.write_text(content)
    code, out, err = run("import", str(bad), *ARGS)
    assert code == 3
    assert out == ""
    assert err == (
        "Refused: snapshot_invalid: the file is unreadable or not a snapshot; nothing stored.\n"
    )
    assert _count(db) == {"collection_snapshots": 0, "collection_issue_transitions": 0}
    assert events == []


def test_missing_file_is_refused_as_invalid(run, db: Path, tmp_path: Path) -> None:
    code, _, err = run("import", str(tmp_path / "absent.json"), *ARGS)
    assert code == 3
    assert err.startswith("Refused: snapshot_invalid:")


def test_open_period_is_refused_before_the_file_is_read(
    run, db: Path, events: list[object], tmp_path: Path
) -> None:
    # The file does not exist: a read would give snapshot_invalid, so this proves the order.
    code, out, err = run(
        "import",
        str(tmp_path / "absent.json"),
        *ARGS,
        now=datetime(2026, 10, 31, 23, 59, tzinfo=UTC),
    )
    assert code == 3
    assert out == ""
    assert err == "Refused: period_not_closed: the period must be closed first; nothing stored.\n"
    assert _count(db) == {"collection_snapshots": 0, "collection_issue_transitions": 0}
    assert events == []


def test_period_closes_at_the_utc_month_end(run, db: Path) -> None:
    code, _, _ = run("import", str(FIXTURE), *ARGS, now=datetime(2026, 11, 1, 0, 0, tzinfo=UTC))
    assert code == 0


@pytest.mark.parametrize(
    "argv",
    [
        ["import", str(FIXTURE), "--team", "team-alpha", "--period", "2026-13"],
        ["import", str(FIXTURE), "--period", "2026-10"],
        ["import", "--team", "team-alpha", "--period", "2026-10"],
        ["import", str(FIXTURE), "--team", "", "--period", "2026-10"],
    ],
)
def test_bad_arguments_exit_2_and_store_nothing(run, db: Path, argv: list[str]) -> None:
    with pytest.raises(SystemExit) as stopped:
        run(*argv)
    assert stopped.value.code == 2
    assert _count(db) == {"collection_snapshots": 0, "collection_issue_transitions": 0}


def test_unexpected_error_exits_1_with_a_traceback(
    run, db: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def boom(*_: object, **__: object) -> None:
        raise RuntimeError("synthetic failure")

    monkeypatch.setattr(cli, "import_snapshot", boom)
    code, out, err = run("import", str(FIXTURE), *ARGS)
    assert code == 1
    assert out == ""
    assert "RuntimeError: synthetic failure" in err


@pytest.mark.parametrize("db_path", ["no-tables.sqlite3", "no-folder/new.sqlite3"])
def test_database_that_is_not_set_up_names_the_command_to_run(
    run, events: list[object], tmp_path: Path, monkeypatch: pytest.MonkeyPatch, db_path: str
) -> None:
    # A fresh clone has no var/ folder; a folder without `make migrate` gives a file without tables.
    monkeypatch.setenv("EVIDENCE_METER_DB", str(tmp_path / db_path))
    code, out, err = run("import", str(FIXTURE), *ARGS)
    assert code == 1
    assert out == ""
    assert err == "Error: the database is not set up; run `make migrate` first. Nothing stored.\n"
    assert events == []


def test_other_database_errors_keep_the_traceback(
    run, db: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def locked(*_: object, **__: object) -> None:
        raise sqlite3.OperationalError("database is locked")

    monkeypatch.setattr(cli, "import_snapshot", locked)
    code, _, err = run("import", str(FIXTURE), *ARGS)
    assert code == 1
    assert "Traceback" in err
    assert "database is locked" in err


def test_replies_name_no_issue_key_or_person(run, tmp_path: Path) -> None:
    bad = tmp_path / "PRJ-DEMO-1.json"
    bad.write_text("not json")
    _, out, err = run("import", str(bad), *ARGS)
    assert "PRJ-DEMO" not in out + err


class TestDispatcher:
    def test_delivers_to_subscribers_of_the_event_type_only(self) -> None:
        seen: list[object] = []
        other: list[object] = []
        d = Dispatcher()
        d.subscribe(TrackerSnapshotCollected, seen.append)
        d.subscribe(MetricComputed, other.append)
        event = TrackerSnapshotCollected(Team("team-alpha"), Period("2026-10"), "h")
        d.publish(event)
        assert seen == [event]
        assert other == []

    def test_publish_without_listener_is_a_no_op(self) -> None:
        Dispatcher().publish(TrackerSnapshotCollected(Team("team-alpha"), Period("2026-10"), "h"))
