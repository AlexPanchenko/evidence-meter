"""Validate the parsed definitions file, pick a version and hash it with the team's state map.

Hashes are SHA-256 over canonical forms of the parsed data (F1 ADR 0005, 0008), so reordering keys
in the file changes no hash; changing a mapping does.
"""

import hashlib
import json
from dataclasses import dataclass
from typing import Any

from evidence_meter.definitions.repo.toml_file import DefinitionsFileInvalid
from evidence_meter.shared.records import DefinitionVersion, StateMap
from evidence_meter.shared.refusal import Refusal
from evidence_meter.shared.team import Team

_ROLES = ("started", "done", "excluded")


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
    versions = _versions(document, definition_id)
    entries = _state_map(document, team)
    current = _current_version(versions)
    chosen = current if version is None else version
    if chosen is None or chosen not in versions:
        raise DefinitionsFileInvalid(f"definition {definition_id!r} has no version {chosen}")
    if versions[chosen]["retired"]:
        return Refusal(
            "definition_retired",
            f"{definition_id} version {chosen} is retired; the current one is version {current}",
            {"current_version": str(current)},
        )
    return ResolvedDefinition(
        version=DefinitionVersion(
            definition_id=definition_id,
            version=chosen,
            version_hash=_hash({"id": definition_id, "version": chosen, **versions[chosen]}),
            retired=False,
            state_map=StateMap(entries=tuple(entries.items())),
        ),
        state_map_hash=_hash(entries),
    )


def _versions(document: dict[str, Any], definition_id: str) -> dict[int, dict[str, Any]]:
    try:
        raw = document["definitions"][definition_id]["versions"]
    except (KeyError, TypeError) as error:
        raise DefinitionsFileInvalid(f"no definition {definition_id!r} with versions") from error
    if not isinstance(raw, dict):
        raise DefinitionsFileInvalid(f"versions of {definition_id!r} must be a table")
    versions: dict[int, dict[str, Any]] = {}
    for key, table in raw.items():
        if not key.isdigit() or not isinstance(table, dict):
            raise DefinitionsFileInvalid(
                f"{definition_id!r} version {key!r} is not a numbered table"
            )
        if not isinstance(table.get("retired"), bool):
            raise DefinitionsFileInvalid(
                f"{definition_id!r} version {key}: retired must be a boolean"
            )
        versions[int(key)] = table
    return versions


def _current_version(versions: dict[int, dict[str, Any]]) -> int | None:
    """The highest version that is not retired, or None when every version is retired."""
    return max((number for number, table in versions.items() if not table["retired"]), default=None)


def _state_map(document: dict[str, Any], team: Team) -> dict[str, str]:
    try:
        raw = document["state_maps"][team.id]
    except (KeyError, TypeError) as error:
        raise DefinitionsFileInvalid(f"no state map for team {team.id!r}") from error
    if not isinstance(raw, dict):
        raise DefinitionsFileInvalid(f"state map of {team.id!r} must be a table")
    for state, role in raw.items():
        if role not in _ROLES:
            raise DefinitionsFileInvalid(
                f"state {state!r} of {team.id!r} has role {role!r}; expected one of {_ROLES}"
            )
    return dict(raw)


def _hash(data: Any) -> str:
    canonical = json.dumps(data, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()
