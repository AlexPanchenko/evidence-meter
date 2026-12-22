"""Release rules that need no model: the version number and the place of a changelog entry.

    release.py next                        print the next version
    release.py check                       print new=, version= and previous= for release.yml
    release.py add-entry <version> <file>  put the entry into CHANGELOG.md

The strongest commit since the last v* tag wins: a breaking change raises MAJOR, feat raises MINOR,
fix raises PATCH.
Stdlib only.
"""

import re
import subprocess
import sys
import tomllib
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CHANGELOG = ROOT / "CHANGELOG.md"
BREAKING = re.compile(r"\A[a-z]+(\([^)]*\))?!:|^BREAKING[ -]CHANGE:", re.MULTILINE)


def next_version(current: str, messages: list[str]) -> str:
    """Return the version that follows `current` after commits with these messages."""
    major, minor, patch = map(int, current.split("."))
    if any(BREAKING.search(m) for m in messages):
        return f"{major + 1}.0.0"
    if any(re.match(r"feat(\([^)]*\))?:", m) for m in messages):
        return f"{major}.{minor + 1}.0"
    if any(re.match(r"fix(\([^)]*\))?:", m) for m in messages):
        return f"{major}.{minor}.{patch + 1}"
    return current


def latest(tags: list[str]) -> str:
    """Return the tag with the highest version."""
    return max(tags, key=lambda tag: tuple(map(int, tag[1:].split("."))))


def plan(version: str, tags: list[str], messages: list[str]) -> str | None:
    """Return the previous tag when `version` is to be released, None when it already was."""
    if f"v{version}" in tags:
        return None
    previous = latest(tags)
    expected = next_version(previous[1:], messages)
    if version != expected:
        raise SystemExit(f"pyproject.toml says {version}, but the commits give {expected}")
    return previous


def add_entry(changelog: str, version: str, date: str, entry: str) -> str:
    """Return `changelog` with the entry as the newest release and the compare links moved."""
    heading = "## [Unreleased]\n"
    link = re.search(r"^\[Unreleased\]: (.*)/compare/(v.+)\.\.\.HEAD$", changelog, re.MULTILINE)
    if heading not in changelog or link is None:
        raise SystemExit("CHANGELOG.md has no [Unreleased] section or link")
    base, previous = link.groups()
    links = (
        f"[Unreleased]: {base}/compare/v{version}...HEAD\n"
        f"[{version}]: {base}/compare/{previous}...v{version}"
    )
    changelog = changelog.replace(link.group(0), links)
    return changelog.replace(heading, f"{heading}\n## [{version}] - {date}\n\n{entry.strip()}\n", 1)


def _git(*args: str) -> str:
    return subprocess.run(
        ["git", *args], cwd=ROOT, check=True, capture_output=True, text=True
    ).stdout


def _tags() -> list[str]:
    return [t for t in _git("tag", "--list", "v*").split() if re.fullmatch(r"v\d+\.\d+\.\d+", t)]


def _messages(since: str) -> list[str]:
    return [m.strip() for m in _git("log", "--format=%B%x00", f"{since}..HEAD").split("\0") if m]


def main(argv: list[str]) -> int:
    match argv:
        case ["next"]:
            tag = latest(_tags())
            print(next_version(tag[1:], _messages(tag)))
        case ["check"]:
            version = tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]["version"]
            previous = plan(version, _tags(), _messages(latest(_tags())))
            print(f"new={str(previous is not None).lower()}\nversion={version}")
            print(f"previous={previous or ''}")
        case ["add-entry", version, file]:
            today = datetime.now(UTC).date().isoformat()
            text = add_entry(CHANGELOG.read_text(), version, today, Path(file).read_text())
            CHANGELOG.write_text(text)
        case _:
            print(__doc__, file=sys.stderr)
            return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
