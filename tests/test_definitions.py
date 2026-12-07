"""T4: the definitions file reader (PRD AC-05, AC-10; F1 ADR 0005, 0007, 0008).

Integration tests against real temporary files; the synthetic fixture is
`tests/fixtures/definitions.toml` (`cycle-time` v1 retired, v2 current, `team-alpha`).
Every value is invented; nothing here reads `~/.config/evidence-meter/`.
"""

from pathlib import Path

import pytest

from evidence_meter.definitions.handler.lookup import (
    DefinitionsFileInvalid,
    ResolvedDefinition,
    lookup,
)
from evidence_meter.shared.refusal import Refusal
from evidence_meter.shared.team import Team

FIXTURE = Path(__file__).resolve().parent / "fixtures" / "definitions.toml"
TEAM = Team("team-alpha")
ALPHA_MAP = {"Open": "excluded", "Doing": "started", "Done": "done", "Duplicate": "excluded"}

# The fixture's content with every table and every key in a different order; same parsed data.
REORDERED = """
[state_maps.team-alpha]
Duplicate = "excluded"
Done = "done"
Doing = "started"
Open = "excluded"

[definitions.cycle-time.versions.2]
retired = false
minimum_data = 3
inputs = ["transitions"]
formula = "cycle_time_hours"

[definitions.cycle-time.versions.1]
retired = true
minimum_data = 1
formula = "cycle_time_hours"
inputs = ["transitions"]
"""


def _write(tmp_path: Path, text: str, name: str = "definitions.toml") -> Path:
    path = tmp_path / name
    path.write_text(text, encoding="utf-8")
    return path


def test_absent_file_is_refused_as_definitions_missing_not_raised(tmp_path: Path) -> None:
    """AC-05: no file -> Refusal `definitions_missing` naming the file; nothing raised."""
    missing = tmp_path / "nowhere" / "definitions.toml"

    result = lookup(missing, "cycle-time", TEAM)

    assert isinstance(result, Refusal)
    assert result.code == "definitions_missing"
    assert str(missing) in result.message


def test_retired_version_is_refused_as_definition_retired_naming_the_current_version() -> None:
    """AC-10: asking for retired v1 -> Refusal `definition_retired` that names v2 as current."""
    result = lookup(FIXTURE, "cycle-time", TEAM, version=1)

    assert isinstance(result, Refusal)
    assert result.code == "definition_retired"
    assert result.details["current_version"] == "2"
    assert "version 2" in result.message


@pytest.mark.parametrize("requested", [None, 2], ids=["current", "named-v2"])
def test_current_or_named_published_version_comes_with_the_team_state_map(
    requested: int | None,
) -> None:
    """No version or a published one -> that version (current is v2) and team-alpha's state map."""
    result = lookup(FIXTURE, "cycle-time", TEAM, version=requested)

    assert isinstance(result, ResolvedDefinition)
    assert result.version.definition_id == "cycle-time"
    assert result.version.version == 2
    assert result.version.retired is False
    assert dict(result.version.state_map.entries) == ALPHA_MAP
    assert result.version.version_hash
    assert result.state_map_hash


@pytest.mark.parametrize(
    "text",
    [
        pytest.param('[definitions.cycle-time\nformula = "x"\n', id="not-toml"),
        pytest.param(
            FIXTURE.read_text(encoding="utf-8").replace('Doing = "started"', 'Doing = "begun"'),
            id="role-outside-started-done-excluded",
        ),
        pytest.param(
            FIXTURE.read_text(encoding="utf-8").replace("retired = false", 'retired = "no"'),
            id="retired-not-a-boolean",
        ),
    ],
)
def test_malformed_file_raises_usage_error_not_a_refusal(tmp_path: Path, text: str) -> None:
    """ADR 0005/0007: a malformed file is a usage error (raised), never a refusal code."""
    path = _write(tmp_path, text)

    with pytest.raises(DefinitionsFileInvalid):
        lookup(path, "cycle-time", TEAM)


def test_hashes_are_stable_across_key_and_table_order_in_the_file(tmp_path: Path) -> None:
    """ADR 0005/0008: hashes come from the parsed canonical form, so reordering changes none."""
    reordered = _write(tmp_path, REORDERED)

    original = lookup(FIXTURE, "cycle-time", TEAM)
    shuffled = lookup(reordered, "cycle-time", TEAM)

    assert isinstance(original, ResolvedDefinition)
    assert isinstance(shuffled, ResolvedDefinition)
    assert shuffled.version.version_hash == original.version.version_hash
    assert shuffled.state_map_hash == original.state_map_hash


def test_changing_a_mapping_changes_the_state_map_hash(tmp_path: Path) -> None:
    """ADR 0005: editing one mapping in the state map gives a different state map hash."""
    edited = _write(
        tmp_path,
        FIXTURE.read_text(encoding="utf-8").replace('Duplicate = "excluded"', 'Duplicate = "done"'),
    )

    original = lookup(FIXTURE, "cycle-time", TEAM)
    changed = lookup(edited, "cycle-time", TEAM)

    assert isinstance(original, ResolvedDefinition)
    assert isinstance(changed, ResolvedDefinition)
    assert changed.state_map_hash != original.state_map_hash
