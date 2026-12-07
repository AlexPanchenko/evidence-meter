"""Entry for `entrypoints`: the current or a named definition version and the team's state map.

Returns `Refusal("definitions_missing")` for an absent file and `Refusal("definition_retired")`
for a retired version; raises `DefinitionsFileInvalid` (a usage error) for a malformed file.
"""

from pathlib import Path

from evidence_meter.definitions.repo.toml_file import DefinitionsFileInvalid, read
from evidence_meter.definitions.service.catalogue import ResolvedDefinition, resolve
from evidence_meter.shared.refusal import Refusal
from evidence_meter.shared.team import Team

__all__ = ["DefinitionsFileInvalid", "ResolvedDefinition", "lookup"]


def lookup(
    path: Path, definition_id: str, team: Team, version: int | None = None
) -> ResolvedDefinition | Refusal:
    """Read the definitions file at `path` and resolve `definition_id` for `team`.

    `version=None` asks for the current version: the highest one that is not retired.
    """
    document = read(path)
    if document is None:
        return Refusal("definitions_missing", f"definitions file not found: {path}")
    return resolve(document, definition_id, team, version)
