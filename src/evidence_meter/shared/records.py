"""Plain frozen records passed between contexts (F1 ADR 0002). Team-level data only."""

from dataclasses import dataclass
from datetime import datetime

from evidence_meter.shared.period import Period
from evidence_meter.shared.team import Team


@dataclass(frozen=True)
class Transition:
    """One state change of one issue. `issue_key` names work, not a person (F1 ADR 0004)."""

    issue_key: str
    from_state: str | None
    to_state: str
    transitioned_at: datetime


@dataclass(frozen=True)
class SnapshotRecord:
    team: Team
    period: Period
    snapshot_hash: str
    transitions: tuple[Transition, ...]


@dataclass(frozen=True)
class StateMap:
    """Pairs of (tracker state, role) with role one of started, done, excluded."""

    entries: tuple[tuple[str, str], ...]


@dataclass(frozen=True)
class DefinitionVersion:
    definition_id: str
    version: int
    version_hash: str
    retired: bool
    state_map: StateMap
