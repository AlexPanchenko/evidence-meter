"""Check that every confirmed row of a doc-refs audit is fixed or accepted with a reason.

Read only. Standard library only.

Input: an expectations file (JSON), frozen before the fix, with one entry per confirmed audit row:
the file, the stale text that must be gone ("absent") and, for fixes that add text, the text or a
regular expression that must be there ("present", "present_re"). Whitespace runs, line breaks
included, compare as one space, so rewrapping a paragraph neither hides nor fakes a fix.

A row is accepted instead when the audit file has a "## Resolution" table with a row
"| <row> | accepted | <reason> |" and a non-empty reason. Accepted rows are not text-checked.

Usage: python tools/check_audit_rows/check_audit_rows.py <expect.json> [--root <repo-root>]
Exit: 0 every row fixed or accepted, 1 some row open, 2 usage error.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from dataclasses import dataclass
from pathlib import Path

ACCEPT_RE = re.compile(r"^\|\s*(R\d+)\s*\|\s*accepted\s*\|\s*(.*?)\s*\|\s*$", re.MULTILINE)


def normalise(text: str) -> str:
    return re.sub(r"\s+", " ", text)


@dataclass
class Result:
    row: str
    state: str  # fixed | accepted | open
    detail: str = ""


def accepted_rows(audit_text: str) -> dict[str, str]:
    _, _, section = audit_text.partition("## Resolution")
    if not section:
        return {}
    section = section.split("\n## ", 1)[0]
    return {row: reason for row, reason in ACCEPT_RE.findall(section) if reason}


def check_row(entry: dict, root: Path, accepted: dict[str, str]) -> Result:
    row = entry["row"]
    if row in accepted:
        return Result(row, "accepted", accepted[row])
    path = root / entry["file"]
    if not path.is_file():
        return Result(row, "open", f"{entry['file']}: file missing")
    text = normalise(path.read_text(encoding="utf-8"))
    problems = [f"still has {s!r}" for s in entry.get("absent", []) if normalise(s) in text]
    problems += [f"lacks {s!r}" for s in entry.get("present", []) if normalise(s) not in text]
    raw = path.read_text(encoding="utf-8")
    patterns = entry.get("present_re", [])
    problems += [f"no match for /{p}/" for p in patterns if not re.search(p, raw)]
    if problems:
        return Result(row, "open", f"{entry['file']}: " + "; ".join(problems))
    return Result(row, "fixed")


def run(expect_path: Path, root: Path) -> list[Result]:
    spec = json.loads(expect_path.read_text(encoding="utf-8"))
    audit = root / spec["audit"]
    accepted = accepted_rows(audit.read_text(encoding="utf-8")) if audit.is_file() else {}
    return [check_row(entry, root, accepted) for entry in spec["rows"]]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("expect", type=Path)
    parser.add_argument("--root", type=Path, default=Path.cwd())
    args = parser.parse_args(argv)
    if not args.expect.is_file():
        print(f"no such file: {args.expect}", file=sys.stderr)
        return 2
    results = run(args.expect, args.root)
    for r in results:
        if r.state != "fixed":
            print(f"{r.row} {r.state}: {r.detail}")
    counts = {s: sum(r.state == s for r in results) for s in ("fixed", "accepted", "open")}
    print(
        f"rows: {len(results)}, fixed: {counts['fixed']}, accepted: {counts['accepted']}, "
        f"open: {counts['open']}"
    )
    return 1 if counts["open"] else 0


if __name__ == "__main__":
    sys.exit(main())
