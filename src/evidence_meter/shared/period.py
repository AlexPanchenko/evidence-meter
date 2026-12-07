"""`Period`: a calendar month `YYYY-MM` that closes by the UTC month (F1 ADR 0006)."""

import re
from dataclasses import dataclass
from datetime import UTC, datetime

_PATTERN = re.compile(r"(\d{4})-(0[1-9]|1[0-2])")


@dataclass(frozen=True)
class Period:
    value: str

    def __post_init__(self) -> None:
        if _PATTERN.fullmatch(self.value) is None:
            raise ValueError(f"period must be YYYY-MM, got {self.value!r}")

    def is_closed(self, now: datetime) -> bool:
        """True once the month has ended in UTC; the clock is an argument, never read here."""
        if now.tzinfo is None:
            raise ValueError("now must be timezone-aware")
        year, month = (int(part) for part in self.value.split("-"))
        end = datetime(year + month // 12, month % 12 + 1, 1, tzinfo=UTC)
        return now.astimezone(UTC) >= end
