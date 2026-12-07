"""`Period`: a calendar month `YYYY-MM` that closes by the UTC month (F1 ADR 0006)."""

import re
from dataclasses import dataclass
from datetime import UTC, datetime

# ASCII digits only: `\d` would also match full-width and other Unicode digits.
_PATTERN = re.compile(r"([0-9]{4})-(0[1-9]|1[0-2])")
# `is_closed` builds the first day of the next month, so the last month must leave room for it.
_YEARS = range(1, 9999)


@dataclass(frozen=True)
class Period:
    value: str

    def __post_init__(self) -> None:
        match = _PATTERN.fullmatch(self.value)
        if match is None or int(match.group(1)) not in _YEARS:
            raise ValueError(
                f"period must be YYYY-MM with a year from 0001 to 9998, got {self.value!r}"
            )

    def is_closed(self, now: datetime) -> bool:
        """True once the month has ended in UTC; the clock is an argument, never read here."""
        if now.tzinfo is None:
            raise ValueError("now must be timezone-aware")
        year, month = (int(part) for part in self.value.split("-"))
        end = datetime(year + month // 12, month % 12 + 1, 1, tzinfo=UTC)
        return now.astimezone(UTC) >= end
