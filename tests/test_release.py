"""Release rules (AE 3.0 m09-l06): the version follows the commits, the changelog keeps its form."""

import importlib.util
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
SPEC = importlib.util.spec_from_file_location("release", ROOT / "scripts" / "release.py")
release = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(release)

CHANGELOG = """# Changelog

## [Unreleased]

## [0.2.0] - 2026-01-10

### Added

- A command

[Unreleased]: https://example.invalid/compare/v0.2.0...HEAD
[0.2.0]: https://example.invalid/compare/v0.1.0...v0.2.0
"""


@pytest.mark.parametrize(
    ("messages", "expected"),
    [
        (["fix(cli): a", "docs: b"], "0.4.3"),
        (["fix: a", "feat(cli): b", "fix: c"], "0.5.0"),
        (["feat!: a"], "1.0.0"),
        (["fix(cli)!: a"], "1.0.0"),
        (["fix: a\n\nBREAKING CHANGE: the file format changed"], "1.0.0"),
        (["chore: a", "ci(release): b", "test: c"], "0.4.2"),
        (["[m09-l06] feat: the type is not first"], "0.4.2"),
        (["docs: a\n\nfeat: only mentioned in the body"], "0.4.2"),
        ([], "0.4.2"),
    ],
)
def test_strongest_commit_type_sets_the_next_version(messages: list[str], expected: str) -> None:
    assert release.next_version("0.4.2", messages) == expected


def test_tagged_version_releases_nothing() -> None:
    assert release.plan("0.2.0", ["v0.1.0", "v0.2.0"], ["feat: a"]) is None


def test_new_version_that_follows_from_the_commits_is_released() -> None:
    assert release.plan("0.2.1", ["v0.1.0", "v0.2.0"], ["fix: a"]) == "v0.2.0"


def test_latest_tag_is_the_highest_version_not_the_last_by_text() -> None:
    assert release.plan("0.10.1", ["v0.9.0", "v0.10.0"], ["fix: a"]) == "v0.10.0"


def test_version_that_does_not_follow_from_the_commits_is_an_error() -> None:
    with pytest.raises(SystemExit, match=r"0\.3\.0.*0\.2\.1"):
        release.plan("0.3.0", ["v0.2.0"], ["fix: a"])


def test_entry_goes_under_unreleased_and_the_links_move() -> None:
    entry = "### Fixed\n\n- A clear message\n"
    assert (
        release.add_entry(CHANGELOG, "0.2.1", "2026-02-03", entry)
        == """# Changelog

## [Unreleased]

## [0.2.1] - 2026-02-03

### Fixed

- A clear message

## [0.2.0] - 2026-01-10

### Added

- A command

[Unreleased]: https://example.invalid/compare/v0.2.1...HEAD
[0.2.1]: https://example.invalid/compare/v0.2.0...v0.2.1
[0.2.0]: https://example.invalid/compare/v0.1.0...v0.2.0
"""
    )


def test_changelog_without_an_unreleased_section_is_an_error() -> None:
    with pytest.raises(SystemExit, match="Unreleased"):
        release.add_entry("# Changelog\n", "0.2.1", "2026-02-03", "- x\n")
