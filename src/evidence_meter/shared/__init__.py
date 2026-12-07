"""Shared kernel: data only, no context logic.

`Team`, `Period` (UTC month closure), `Refusal` with its closed code list (F1 ADR 0007), frozen
records for a snapshot, a definition version and a state map, and the event types in `events`.
Imports no context and no entry point; results are team-level, never per person.
"""

from evidence_meter.shared.events import MetricComputed, TrackerSnapshotCollected
from evidence_meter.shared.period import Period
from evidence_meter.shared.records import DefinitionVersion, SnapshotRecord, StateMap, Transition
from evidence_meter.shared.refusal import REFUSAL_CODES, Refusal
from evidence_meter.shared.team import Team

__all__ = [
    "REFUSAL_CODES",
    "DefinitionVersion",
    "MetricComputed",
    "Period",
    "Refusal",
    "SnapshotRecord",
    "StateMap",
    "Team",
    "TrackerSnapshotCollected",
    "Transition",
]
