"""Current or named definition version plus one team's state map, or a `Refusal` (sad §6 flow 2)."""

from dataclasses import dataclass
from pathlib import Path

from evidence_meter.definitions.repo.definitions_file import DefinitionsFileError, read
from evidence_meter.definitions.service.catalogue import build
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
    data = read(path)
    if data is None:
        return Refusal("definitions_missing", "the definitions file is missing, nothing recorded")
    catalogue = build(data, definition_id, team.id)
    current = catalogue.current()
    chosen = current if version is None else catalogue.named(version)
    if chosen is None or chosen.retired:
        return _retired(chosen, current)
    return Definition(
        version=chosen,
        state_map_hash=catalogue.state_map_hash,
        canonical_map=catalogue.canonical_map,
    )


def _retired(chosen: DefinitionVersion | None, current: DefinitionVersion | None) -> Refusal:
    if current is None:
        return Refusal("definition_retired", "every version of the definition is retired")
    retired = f"version {chosen.version} measurements unchanged" if chosen else ""
    return Refusal(
        "definition_retired",
        f"use version {current.version}; {retired}".rstrip("; "),
        details={"current_version": str(current.version)},
    )
