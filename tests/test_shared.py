import dataclasses
import re
from datetime import UTC, datetime
from pathlib import Path

import pytest

from evidence_meter.shared import (
    REFUSAL_CODES,
    DefinitionVersion,
    MetricComputed,
    Period,
    Refusal,
    SnapshotRecord,
    StateMap,
    Team,
    TrackerSnapshotCollected,
    Transition,
)

ADR_DIR = Path(__file__).resolve().parents[1] / "docs/features/metric-computation/adr"


def test_period_accepts_year_month() -> None:
    assert Period("2026-11").value == "2026-11"


@pytest.mark.parametrize(
    "bad",
    [
        "2026-1",
        "2026-13",
        "2026-00",
        "26-11",
        "2026/11",
        "2026-11-01",
        " 2026-11",
        "",
        "abcd-ef",
        "\uff12\uff10\uff12\uff16-11",  # full-width digits: \d matches them, a period must not
        "0000-05",  # year 0 has no month after which it closes
        "9999-12",  # the month after it, 10000-01, is outside datetime
    ],
)
def test_period_rejects_malformed(bad: str) -> None:
    with pytest.raises(ValueError):
        Period(bad)


@pytest.mark.parametrize(
    ("now", "closed"),
    [
        # last second of November in UTC: still open
        (datetime(2026, 11, 30, 23, 59, 59, tzinfo=UTC), False),
        # first second of December in UTC: closed
        (datetime(2026, 12, 1, 0, 0, 0, tzinfo=UTC), True),
        # 01:00 at +02:00 is 23:00 UTC on 30 November: still open
        (datetime.fromisoformat("2026-12-01T01:00:00+02:00"), False),
    ],
)
def test_period_is_closed_in_utc(now: datetime, closed: bool) -> None:
    assert Period("2026-11").is_closed(now) is closed


def test_period_is_closed_across_year_end() -> None:
    assert Period("2026-12").is_closed(datetime(2027, 1, 1, tzinfo=UTC)) is True
    assert Period("2026-12").is_closed(datetime(2026, 12, 31, 23, 59, 59, tzinfo=UTC)) is False


def test_period_is_closed_rejects_naive_clock() -> None:
    with pytest.raises(ValueError):
        Period("2026-11").is_closed(datetime(2026, 12, 1))


def test_refusal_carries_code_message_details() -> None:
    refusal = Refusal("period_not_closed", "period 2026-11 is open", {"period": "2026-11"})
    assert (refusal.code, refusal.message, refusal.details) == (
        "period_not_closed",
        "period 2026-11 is open",
        {"period": "2026-11"},
    )


def test_refusal_rejects_a_code_outside_the_closed_list() -> None:
    with pytest.raises(ValueError):
        Refusal("made_up_code", "no such code")


def _adr_codes() -> set[str]:
    (adr,) = ADR_DIR.glob("0007-*.md")
    text = adr.read_text(encoding="utf-8")
    bullet = text.split("- Codes:", 1)[1].split("\n\n", 1)[0]
    return set(re.findall(r"`([a-z]+(?:_[a-z]+)+)`", bullet))


def test_refusal_codes_equal_the_adr_0007_list() -> None:
    assert set(REFUSAL_CODES) == _adr_codes()
    assert len(REFUSAL_CODES) == len(set(REFUSAL_CODES))


def test_records_and_events_are_frozen() -> None:
    state_map = StateMap((("Open", "started"), ("Closed", "done")))
    version = DefinitionVersion("metric-x", 1, "hash-v1", False, state_map)
    snapshot = SnapshotRecord(
        Team("team-alpha"),
        Period("2026-10"),
        "hash-s1",
        (Transition("PRJ-DEMO-1", None, "Open", datetime(2026, 10, 3, tzinfo=UTC)),),
    )
    collected = TrackerSnapshotCollected(snapshot.team, snapshot.period, snapshot.snapshot_hash)
    computed = MetricComputed(
        snapshot.team, snapshot.period, "metric-x", 1, "hash-s1", "hash-m1", "value"
    )
    for obj in (Team("team-alpha"), Period("2026-10"), state_map, version, snapshot):
        with pytest.raises(dataclasses.FrozenInstanceError):
            obj.__setattr__("x", 1)
    for obj in (collected, computed):
        with pytest.raises(dataclasses.FrozenInstanceError):
            obj.__setattr__("team", Team("team-beta"))


def test_no_record_has_a_person_field() -> None:
    banned = {"assignee", "author", "reporter", "person", "user", "email"}
    for cls in (Team, Period, Transition, SnapshotRecord, StateMap, DefinitionVersion):
        names = {f.name for f in dataclasses.fields(cls)}
        assert not names & banned, cls
