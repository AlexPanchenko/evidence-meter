"""Validate the parsed definitions file, pick a version and hash it with the team's state map.

Hashes are SHA-256 over canonical forms of the parsed data (F1 ADR 0005, 0008), so reordering keys
in the file changes no hash; changing a mapping does.
"""

from dataclasses import dataclass
from typing import Any

from evidence_meter.shared.records import DefinitionVersion
from evidence_meter.shared.refusal import Refusal
from evidence_meter.shared.team import Team


@dataclass(frozen=True)
class ResolvedDefinition:
    """A definition version with the team's state map and the hash of that state map."""

    version: DefinitionVersion
    state_map_hash: str


def resolve(
    document: dict[str, Any], definition_id: str, team: Team, version: int | None = None
) -> ResolvedDefinition | Refusal:
    """Return the named version (or the current one) with `team`'s state map.

    A retired version gives `Refusal("definition_retired")` naming the current version. A document
    that is not the expected shape raises `DefinitionsFileInvalid`.
    """
    raise NotImplementedError
