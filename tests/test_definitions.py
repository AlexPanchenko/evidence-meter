"""T4: read the definitions file (PRD AC-05, AC-10; F1 ADR 0005, 0008).

One test per Definition of Done item and acceptance criterion. Every file is synthetic and written
under `tmp_path` or read from `tests/fixtures/`; the private file is never touched.
"""

import hashlib
import shutil
from pathlib import Path

import pytest

from evidence_meter.definitions.handler.definitions import (
    Definition,
    DefinitionsFileError,
    get_definition,
)
from evidence_meter.shared.records import StateMap
from evidence_meter.shared.refusal import Refusal
from evidence_meter.shared.team import Team

FIXTURE = Path(__file__).resolve().parent / "fixtures" / "definitions.toml"
ALPHA = Team("team-alpha")

# The fixture's content with every table and key in another order, and other whitespace.
REORDERED = """
[state_maps.team-alpha]
"Won't Do" = "excluded"
Done   = "done"
"In Review" = "started"
"In Progress" = "started"

[[definitions.cycle-time.versions]]
minimum_passes = 5
unit = "days"
formula = "median-pass-duration"
status = "retired"
version = 1

[[definitions.cycle-time.versions]]
unit = "days"
minimum_passes = 8
formula = "median-pass-duration"
version = 2
status = "published"
"""


@pytest.fixture
def definitions(tmp_path: Path) -> Path:
    path = tmp_path / "definitions.toml"
    shutil.copy(FIXTURE, path)
    return path


def test_absent_file_is_refused_as_definitions_missing(tmp_path: Path) -> None:
    # AC-05
    result = get_definition(tmp_path / "absent.toml", "cycle-time", ALPHA)

    assert isinstance(result, Refusal)
    assert result.code == "definitions_missing"


def test_retired_version_is_refused_naming_the_current_version(definitions: Path) -> None:
    # AC-10
    result = get_definition(definitions, "cycle-time", ALPHA, version=1)

    assert isinstance(result, Refusal)
    assert result.code == "definition_retired"
    assert result.details["current_version"] == "2"
    assert "2" in result.message


def test_no_version_named_gives_the_current_version_and_the_team_state_map(
    definitions: Path,
) -> None:
    result = get_definition(definitions, "cycle-time", ALPHA)

    assert isinstance(result, Definition)
    assert result.version.definition_id == "cycle-time"
    assert result.version.version == 2
    assert result.version.retired is False
    assert set(result.version.state_map.entries) == {
        ("In Progress", "started"),
        ("In Review", "started"),
        ("Done", "done"),
        ("Won't Do", "excluded"),
    }


def test_a_named_published_version_is_returned(definitions: Path) -> None:
    result = get_definition(definitions, "cycle-time", ALPHA, version=2)

    assert isinstance(result, Definition)
    assert result.version.version == 2


def test_a_team_without_a_state_map_gets_an_empty_one(definitions: Path) -> None:
    # AC-04 precondition: Computation then lists every state as unmapped.
    result = get_definition(definitions, "cycle-time", Team("team-beta"))

    assert isinstance(result, Definition)
    assert result.version.state_map == StateMap(entries=())


@pytest.mark.parametrize(
    "content",
    [
        pytest.param("this is = = not toml", id="not-toml"),
        pytest.param("[state_maps.team-alpha]\nDone = 'done'\n", id="no-definitions"),
        pytest.param(
            "[[definitions.cycle-time.versions]]\nversion = 1\nstatus = 'draft'\n",
            id="unknown-status",
        ),
        pytest.param(
            "[[definitions.cycle-time.versions]]\nversion = 'one'\nstatus = 'published'\n",
            id="version-not-an-integer",
        ),
        pytest.param(
            "[[definitions.cycle-time.versions]]\nversion = 1\nstatus = 'published'\n"
            "[state_maps.team-alpha]\nDone = 'finished'\n",
            id="unknown-role",
        ),
    ],
)
def test_malformed_file_is_a_usage_error_not_a_refusal(tmp_path: Path, content: str) -> None:
    path = tmp_path / "definitions.toml"
    path.write_text(content)

    with pytest.raises(DefinitionsFileError):
        get_definition(path, "cycle-time", ALPHA)


def test_hashes_are_stable_across_key_order_in_the_file(definitions: Path, tmp_path: Path) -> None:
    reordered = tmp_path / "reordered.toml"
    reordered.write_text(REORDERED)

    original = get_definition(definitions, "cycle-time", ALPHA)
    shuffled = get_definition(reordered, "cycle-time", ALPHA)

    assert isinstance(original, Definition)
    assert isinstance(shuffled, Definition)
    assert shuffled.version.version_hash == original.version.version_hash
    assert shuffled.state_map_hash == original.state_map_hash
    assert shuffled.canonical_map == original.canonical_map


def test_changing_a_mapping_changes_the_state_map_hash_only(
    definitions: Path, tmp_path: Path
) -> None:
    changed = tmp_path / "changed.toml"
    changed.write_text(REORDERED.replace('"In Review" = "started"', '"In Review" = "done"'))

    original = get_definition(definitions, "cycle-time", ALPHA)
    edited = get_definition(changed, "cycle-time", ALPHA)

    assert isinstance(original, Definition)
    assert isinstance(edited, Definition)
    assert edited.state_map_hash != original.state_map_hash
    assert edited.version.version_hash == original.version.version_hash


def test_state_map_hash_is_the_sha256_of_the_canonical_map(definitions: Path) -> None:
    result = get_definition(definitions, "cycle-time", ALPHA)

    assert isinstance(result, Definition)
    assert result.canonical_map == (
        '{"Done":"done","In Progress":"started","In Review":"started","Won\'t Do":"excluded"}'
    )
    assert result.state_map_hash == hashlib.sha256(result.canonical_map.encode()).hexdigest()
