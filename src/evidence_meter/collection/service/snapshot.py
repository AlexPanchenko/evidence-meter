"""Turn a snapshot document into its allowed fields, canonical form and hash (F1 ADR 0003, 0004).

Only issue key, from state, to state and the UTC timestamp are kept; everything else is dropped
before hashing. Error messages never quote a value from the file.
"""

import hashlib
import json
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any


class SnapshotInvalid(ValueError):
    """The document is not the snapshot shape."""


@dataclass(frozen=True)
class Transition:
    issue_key: str
    from_state: str | None
    to_state: str
    at: str


@dataclass(frozen=True)
class Snapshot:
    snapshot_hash: str
    issues: int
    transitions: tuple[Transition, ...]


def _utc(value: Any) -> str:
    if not isinstance(value, str):
        raise SnapshotInvalid("transition timestamp must be a string")
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError:
        raise SnapshotInvalid("transition timestamp is not ISO 8601") from None
    if parsed.tzinfo is None:
        raise SnapshotInvalid("transition timestamp has no UTC offset")
    return parsed.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def _transition(key: str, raw: Any) -> Transition:
    if not isinstance(raw, dict):
        raise SnapshotInvalid("transition must be an object")
    from_state = raw.get("from")
    to_state = raw.get("to")
    if from_state is not None and not isinstance(from_state, str):
        raise SnapshotInvalid("transition from state must be a string or null")
    if not isinstance(to_state, str):
        raise SnapshotInvalid("transition to state must be a string")
    return Transition(key, from_state, to_state, _utc(raw.get("at")))


def parse(document: Any) -> Snapshot:
    """Keep the allowed fields of `document` and hash their canonical form with SHA-256."""
    if not isinstance(document, dict) or not isinstance(document.get("issues"), list):
        raise SnapshotInvalid("document must be an object with an issues list")
    canonical: list[dict[str, Any]] = []
    transitions: list[Transition] = []
    for issue in document["issues"]:
        if not isinstance(issue, dict) or not isinstance(issue.get("key"), str):
            raise SnapshotInvalid("issue must be an object with a string key")
        raw_transitions = issue.get("transitions")
        if not isinstance(raw_transitions, list):
            raise SnapshotInvalid("issue must have a transitions list")
        kept = [_transition(issue["key"], raw) for raw in raw_transitions]
        transitions.extend(kept)
        canonical.append(
            {
                "key": issue["key"],
                "transitions": [{"at": t.at, "from": t.from_state, "to": t.to_state} for t in kept],
            }
        )
    text = json.dumps({"issues": canonical}, sort_keys=True, separators=(",", ":"))
    digest = hashlib.sha256(text.encode()).hexdigest()
    return Snapshot(digest, len(canonical), tuple(transitions))
