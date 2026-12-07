"""Current or named definition version plus one team's state map, or a `Refusal` (sad §6 flow 2)."""

from dataclasses import dataclass
from pathlib import Path

from evidence_meter.definitions.repo.definitions_file import DefinitionsFileError
from evidence_meter.shared.records import DefinitionVersion
from evidence_meter.shared.refusal import Refusal
from evidence_meter.shared.team import Team

__all__ = ["Definition", "DefinitionsFileError", "get_definition"]


@dataclass(frozen=True)
class Definition:
    """A usable version with its team's state map, the map's hash and the canonical JSON hashed."""

    version: DefinitionVersion
    state_map_hash: str
    canonical_map: str


def get_definition(
    path: Path, definition_id: str, team: Team, version: int | None = None
) -> Definition | Refusal:
    """`version` None means the current one: the highest published version.

    An absent file is `definitions_missing`; a retired version is `definition_retired` naming the
    current one; a malformed file raises `DefinitionsFileError`.
    """
    raise NotImplementedError
