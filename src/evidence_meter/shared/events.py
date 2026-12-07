"""Event types passed between contexts; the entry points dispatch them."""

from dataclasses import dataclass

from evidence_meter.shared.period import Period
from evidence_meter.shared.team import Team


@dataclass(frozen=True)
class TrackerSnapshotCollected:
    team: Team
    period: Period
    snapshot_hash: str


@dataclass(frozen=True)
class MetricComputed:
    team: Team
    period: Period
    definition_id: str
    definition_version: int
    snapshot_hash: str
    state_map_hash: str
    outcome: str
