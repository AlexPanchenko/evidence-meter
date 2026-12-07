"""A Measurement: one raw value with every input that produced it (F1 ADR 0008, 0009)."""

from dataclasses import dataclass
from datetime import datetime

from evidence_meter.shared.period import Period
from evidence_meter.shared.team import Team

OUTCOMES = ("value", "no_finished_passes")


@dataclass(frozen=True)
class MeasurementKey:
    """The seven inputs that identify a measurement; the same key must give the same value."""

    team: Team
    period: Period
    definition_id: str
    definition_version: int
    definition_version_hash: str
    snapshot_hash: str
    state_map_hash: str


@dataclass(frozen=True)
class Measurement:
    """`value` is None exactly when `outcome` is `no_finished_passes`."""

    key: MeasurementKey
    outcome: str
    value: float | None
    passes_counted: int
    issues_excluded: int
    computed_at: datetime
