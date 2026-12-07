"""Validate the parsed definitions file and hash a version and a state map (F1 ADR 0005, 0008).

Hashes are SHA-256 over canonical JSON (keys sorted, no spaces), so the order of keys and the
whitespace in the file never change a hash. A version's `status` is left out of its hash: retiring a
version does not change what it computes.
"""

import hashlib
import json
from dataclasses import dataclass
from typing import Any

from evidence_meter.definitions.repo.definitions_file import DefinitionsFileError
from evidence_meter.shared.records import DefinitionVersion, StateMap

ROLES = ("started", "done", "excluded")
STATUSES = ("published", "retired")


@dataclass(frozen=True)
class Catalogue:
    """Every version of one definition, and one team's state map with its hash."""

    versions: tuple[DefinitionVersion, ...]
    state_map_hash: str
    canonical_map: str

    def current(self) -> DefinitionVersion | None:
        """The highest published version, or None when every version is retired."""
        published = [v for v in self.versions if not v.retired]
        return max(published, key=lambda v: v.version) if published else None

    def named(self, number: int) -> DefinitionVersion:
        for version in self.versions:
            if version.version == number:
                return version
        raise DefinitionsFileError(f"the definitions file has no version {number}")


def canonical(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def sha256(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def build(data: dict[str, Any], definition_id: str, team_id: str) -> Catalogue:
    """Validate `data` for one definition and team; raise `DefinitionsFileError` if malformed."""
    mapping = _state_map(data, team_id)
    canonical_map = canonical(mapping)
    state_map = StateMap(entries=tuple(sorted(mapping.items())))
    versions = tuple(
        _version(definition_id, entry, state_map) for entry in _entries(data, definition_id)
    )
    return Catalogue(
        versions=versions, state_map_hash=sha256(canonical_map), canonical_map=canonical_map
    )


def _entries(data: dict[str, Any], definition_id: str) -> list[dict[str, Any]]:
    definitions = data.get("definitions")
    if not isinstance(definitions, dict):
        raise DefinitionsFileError("the definitions file has no [definitions] table")
    definition = definitions.get(definition_id)
    if not isinstance(definition, dict):
        raise DefinitionsFileError(f"the definitions file has no definition {definition_id!r}")
    entries = definition.get("versions")
    if not isinstance(entries, list) or not entries:
        raise DefinitionsFileError(f"definition {definition_id!r} has no versions")
    return entries


def _version(definition_id: str, entry: Any, state_map: StateMap) -> DefinitionVersion:
    if not isinstance(entry, dict):
        raise DefinitionsFileError(f"definition {definition_id!r}: a version is not a table")
    number = entry.get("version")
    if not isinstance(number, int) or isinstance(number, bool) or number < 1:
        raise DefinitionsFileError(f"definition {definition_id!r}: version must be an integer ≥ 1")
    status = entry.get("status")
    if status not in STATUSES:
        raise DefinitionsFileError(
            f"definition {definition_id!r} version {number}: status must be one of {STATUSES}"
        )
    hashed = {key: value for key, value in entry.items() if key != "status"}
    return DefinitionVersion(
        definition_id=definition_id,
        version=number,
        version_hash=sha256(canonical({"definition_id": definition_id, **hashed})),
        retired=status == "retired",
        state_map=state_map,
    )


def _state_map(data: dict[str, Any], team_id: str) -> dict[str, str]:
    maps = data.get("state_maps", {})
    if not isinstance(maps, dict):
        raise DefinitionsFileError("[state_maps] must be a table")
    mapping = maps.get(team_id, {})
    if not isinstance(mapping, dict):
        raise DefinitionsFileError(f"the state map of {team_id!r} must be a table")
    for state, role in mapping.items():
        if role not in ROLES:
            raise DefinitionsFileError(
                f"the state map of {team_id!r} maps {state!r} to {role!r}; use one of {ROLES}"
            )
    return dict(mapping)
