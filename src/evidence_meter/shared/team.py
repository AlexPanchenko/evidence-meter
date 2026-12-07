"""`Team`: the unit every result is reported for. Never a person."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Team:
    id: str

    def __post_init__(self) -> None:
        if not self.id:
            raise ValueError("team id must not be empty")
