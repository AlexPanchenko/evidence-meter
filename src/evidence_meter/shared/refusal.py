"""`Refusal`: a typed result with a closed code list (F1 ADR 0007), returned, never raised."""

from collections.abc import Mapping
from dataclasses import dataclass, field

REFUSAL_CODES: tuple[str, ...] = (
    "person_breakdown_refused",
    "period_not_closed",
    "definitions_missing",
    "definition_retired",
    "snapshot_missing",
    "unmapped_states",
    "snapshot_invalid",
)


@dataclass(frozen=True)
class Refusal:
    code: str
    message: str
    details: Mapping[str, str] = field(default_factory=dict, hash=False)

    def __post_init__(self) -> None:
        if self.code not in REFUSAL_CODES:
            raise ValueError(f"unknown refusal code {self.code!r}")
