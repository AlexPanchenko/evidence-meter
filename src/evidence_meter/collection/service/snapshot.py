"""Turn a parsed snapshot file into its canonical form and hash (F1 ADR 0003, 0004).

Allow-list: issue key, from state, to state and timestamp. Every other field, person fields too,
is dropped here, before anything is stored. Canonical form: a JSON list of transitions ordered by
issue key then time (file order breaks ties), keys sorted, no spaces, timestamps in UTC with `Z`.
"""

import hashlib
import json
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from evidence_meter.collection.repo.snapshot_file import SnapshotFileError

Row = tuple[str, str | None, str, str]


class SnapshotShapeError(SnapshotFileError):
    """The JSON does not have the snapshot shape; the message names no issue key."""


@dataclass(frozen=True)
class CanonicalSnapshot:
    snapshot_hash: str
    issues: int
    rows: tuple[Row, ...]


def utc_text(moment: datetime) -> str:
    """ISO 8601 in UTC with `Z`, as stored and hashed."""
    return moment.astimezone(UTC).isoformat().replace("+00:00", "Z")


def canonicalize(data: Any) -> CanonicalSnapshot:
    """Validate the shape, keep the allowed fields and hash the canonical form."""
    if not isinstance(data, dict) or not isinstance(data.get("issues"), list):
        raise SnapshotShapeError("the file is not a snapshot: no list of issues")
    keys: set[str] = set()
    parsed: list[tuple[str, datetime, str | None, str]] = []
    for issue in data["issues"]:
        key, transitions = _issue(issue)
        keys.add(key)
        parsed += [(key, *_transition(t)) for t in transitions]
    parsed.sort(key=lambda t: (t[0], t[1]))
    rows = tuple(
        (key, from_state, to_state, utc_text(at)) for key, at, from_state, to_state in parsed
    )
    canonical = json.dumps(
        [
            {"issue_key": k, "from_state": f, "to_state": t, "transitioned_at": at}
            for k, f, t, at in rows
        ],
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    )
    return CanonicalSnapshot(
        snapshot_hash=hashlib.sha256(canonical.encode("utf-8")).hexdigest(),
        issues=len(keys),
        rows=rows,
    )


def _issue(issue: Any) -> tuple[str, list[Any]]:
    if not isinstance(issue, dict):
        raise SnapshotShapeError("the file is not a snapshot: an issue is not an object")
    key = issue.get("key")
    transitions = issue.get("transitions")
    if not isinstance(key, str) or not key:
        raise SnapshotShapeError("the file is not a snapshot: an issue has no key")
    if not isinstance(transitions, list):
        raise SnapshotShapeError("the file is not a snapshot: an issue has no list of transitions")
    return key, transitions


def _transition(transition: Any) -> tuple[datetime, str | None, str]:
    if not isinstance(transition, dict):
        raise SnapshotShapeError("the file is not a snapshot: a transition is not an object")
    from_state = transition.get("from")
    to_state = transition.get("to")
    if from_state is not None and not isinstance(from_state, str):
        raise SnapshotShapeError("the file is not a snapshot: a transition's from is not text")
    if not isinstance(to_state, str) or not to_state:
        raise SnapshotShapeError("the file is not a snapshot: a transition has no to state")
    return _timestamp(transition.get("at")), from_state, to_state


def _timestamp(value: Any) -> datetime:
    try:
        moment = datetime.fromisoformat(value) if isinstance(value, str) else None
    except ValueError:
        moment = None
    if moment is None or moment.tzinfo is None:
        raise SnapshotShapeError(
            "the file is not a snapshot: a timestamp is not ISO 8601 with an offset"
        )
    return moment


def transitions_by_assignee(data: Any) -> dict[str, int]:
    """Count the transitions each assignee made, to see who moves the most work."""
    counts: dict[str, int] = {}
    for issue in data["issues"]:
        name = issue.get("assignee") or "unassigned"
        counts[name] = counts.get(name, 0) + len(issue["transitions"])
    return dict(sorted(counts.items(), key=lambda item: -item[1]))
