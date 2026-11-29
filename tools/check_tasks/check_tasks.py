"""Check a feature's tasks/ folder: do its three sources agree, and is any dependency hidden?

Read only. Standard library only.

Sources and what each carries:
- each task file's front matter: id, deps, status, files_hint (the reference);
- tasks.json: id, deps, files_hint (status only if an entry has it);
- tracker.md: id, "Blocked by" (deps), Status (files_hint only if the table has such a column).
A field is compared only where both sides carry it, always against the front matter.

Hidden dependency: task X links to (Markdown link, resolved relative to X's file) or names by path
(a token that looks like a repository path) a file that task Y's files_hint edits, and Y is not in
X's deps. A files_hint entry ending in "/" is a folder and covers every path under it. Prose is
never a match: "ADR 0007" in a sentence is not a path. A reference to one of X's own files is
skipped. By default a transitive dep satisfies the rule, because it already orders Y before X;
--direct checks the deps list only. A task with status "done" is not checked: it cannot wait
for work added after it.

Usage: python tools/check_tasks/check_tasks.py <tasks-dir> [--root <repo-root>] [--direct]
Exit: 0 no findings, 1 findings, 2 usage error.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path

FIELDS = ("deps", "status", "files_hint")
LIST_FIELDS = {"deps", "files_hint"}
PATH_EXTENSIONS = {
    "md", "py", "json", "toml", "sql", "yaml", "yml", "ts", "tsx", "js", "mjs", "cjs",
    "txt", "cfg", "ini", "html", "css", "sh", "csv",
}  # fmt: skip
SKIP_DIRS = {"node_modules", "__pycache__", ".venv", "venv", ".git"}
LINK_RE = re.compile(r"!?\[([^\]]*)\]\(\s*<?([^)\s>]+)>?(?:\s+\"[^\"]*\")?\s*\)")
PATH_TOKEN_RE = re.compile(r"^[A-Za-z0-9_.\-]+(?:/[A-Za-z0-9_.\-]+)*/?$")
SCHEME_RE = re.compile(r"^[A-Za-z][A-Za-z0-9+.\-]*:")
NO_DEPS = {"", "—", "-", "–", "none"}


@dataclass(frozen=True)
class Finding:
    kind: str  # "mismatch", "missing" or "hidden-dep"
    task: str
    message: str

    def __str__(self) -> str:
        return f"{self.kind} {self.task}: {self.message}"


@dataclass
class Task:
    id: str
    file: Path
    fields: dict[str, object]
    body: str
    refs: list[tuple[str, str]] = field(default_factory=list)  # (how named, repo path)


# --- reading the three sources ---------------------------------------------------------------


def _parse_value(raw: str) -> object:
    raw = raw.strip()
    try:
        return json.loads(raw)
    except ValueError:
        return raw.strip("\"'")


def read_task_file(path: Path) -> Task | None:
    text = path.read_text(encoding="utf-8")
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        return None
    try:
        end = next(i for i in range(1, len(lines)) if lines[i].strip() == "---")
    except StopIteration:
        return None
    fields: dict[str, object] = {}
    key = None
    for line in lines[1:end]:
        item = re.match(r"^\s+-\s+(.*)$", line)
        if item and key is not None:
            current = fields.get(key)
            fields[key] = [*(current if isinstance(current, list) else []), _parse_value(item[1])]
            continue
        match = re.match(r"^([A-Za-z_][\w-]*):\s*(.*)$", line)
        if match:
            key = match[1]
            fields[key] = _parse_value(match[2]) if match[2].strip() else []
    if "id" not in fields:
        return None
    return Task(str(fields["id"]), path, fields, "\n".join(lines[end + 1 :]))


def read_tasks_json(path: Path) -> dict[str, dict]:
    data = json.loads(path.read_text(encoding="utf-8"))
    entries = data.get("tasks", []) if isinstance(data, dict) else data
    return {str(entry["id"]): entry for entry in entries}


def _cells(line: str) -> list[str]:
    return [cell.strip() for cell in line.strip().strip("|").split("|")]


def read_tracker(path: Path) -> dict[str, dict]:
    """Rows of the tracker table, keyed by task id, with the fields the table carries."""
    columns: dict[str, int] | None = None
    rows: dict[str, dict] = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.lstrip().startswith("|"):
            columns = None
            continue
        cells = _cells(line)
        if columns is None:
            lowered = [cell.lower() for cell in cells]
            if "status" in lowered or "blocked by" in lowered:
                columns = {name: i for i, name in enumerate(lowered)}
            continue
        if all(set(cell) <= set("-: ") for cell in cells):
            continue
        link = re.match(r"^\[([^\]]+)\]", cells[0])
        task_id = link[1] if link else cells[0]
        row: dict[str, object] = {}
        for name, source in (("deps", "blocked by"), ("deps", "deps"), ("status", "status")):
            if source in columns and columns[source] < len(cells):
                row[name] = cells[columns[source]]
        for source in ("files_hint", "files hint", "files"):
            if source in columns and columns[source] < len(cells):
                row["files_hint"] = cells[columns[source]]
        if "deps" in row:
            row["deps"] = _split_list(str(row["deps"]))
        if "files_hint" in row:
            row["files_hint"] = _split_list(str(row["files_hint"]).replace("`", ""))
        rows[task_id] = row
    return rows


def _split_list(cell: str) -> list[str]:
    if cell.strip().lower() in NO_DEPS:
        return []
    return [part.strip() for part in cell.split(",") if part.strip()]


# --- rule 1: the sources agree ---------------------------------------------------------------


def _normalise(name: str, value: object) -> object:
    if name in LIST_FIELDS:
        return sorted(str(v) for v in value) if isinstance(value, list) else [str(value)]
    return str(value)


def compare_sources(
    tasks: dict[str, Task], json_tasks: dict[str, dict], tracker: dict[str, dict]
) -> list[Finding]:
    findings: list[Finding] = []
    others = (("tasks.json", json_tasks), ("tracker.md", tracker))
    for task_id, task in tasks.items():
        for source, entries in others:
            if task_id not in entries:
                findings.append(Finding("missing", task_id, f"not in {source}"))
                continue
            for name in FIELDS:
                if name not in entries[task_id] or name not in task.fields:
                    continue
                theirs = _normalise(name, entries[task_id][name])
                ours = _normalise(name, task.fields[name])
                if theirs != ours:
                    findings.append(
                        Finding(
                            "mismatch",
                            task_id,
                            f"{name}: {source} {theirs} != front matter {ours} ({task.file.name})",
                        )
                    )
    for source, entries in others:
        for task_id in entries:
            if task_id not in tasks:
                findings.append(Finding("missing", task_id, f"in {source} but no task file"))
    return findings


def applied_comparisons(json_tasks: dict[str, dict], tracker: dict[str, dict]) -> str:
    parts = []
    for name in FIELDS:
        sides = [
            source
            for source, entries in (("tasks.json", json_tasks), ("tracker.md", tracker))
            if any(name in entry for entry in entries.values())
        ]
        missing = [s for s in ("tasks.json", "tracker.md") if s not in sides]
        text = f"{name}: " + (
            ", ".join(f"{s} vs front matter" for s in sides) if sides else "front matter only"
        )
        if missing:
            text += f" ({', '.join(missing)} has no {name})"
        parts.append(text)
    return "; ".join(parts)


# --- rule 2: hidden dependencies ---------------------------------------------------------------


def _covers(hint: str, path: str) -> bool:
    """True if a referenced path is a files_hint entry or lies under a folder entry.

    A reference to a wider folder that merely contains the hint (naming `entrypoints/` when a task
    edits `entrypoints/cli.py`) names an area, not a file the task edits, so it does not count.
    """
    if hint.endswith("/") and path.startswith(hint):
        return True
    return hint.rstrip("/") == path.rstrip("/")


def _repo_paths(root: Path) -> list[str]:
    paths: list[str] = []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(d for d in dirnames if d not in SKIP_DIRS)
        rel = Path(dirpath).relative_to(root).as_posix()
        prefix = "" if rel == "." else rel + "/"
        if prefix:
            paths.append(prefix)
        paths.extend(prefix + name for name in filenames)
    return paths


def _looks_like_path(token: str) -> bool:
    if not PATH_TOKEN_RE.match(token) or not re.search(r"[A-Za-z]", token):
        return False
    if any(part in {".", ".."} for part in token.rstrip("/").split("/")):
        return False
    if "/" in token:
        return True
    _, dot, ext = token.rpartition(".")
    return bool(dot) and ext.lower() in PATH_EXTENSIONS


def _tokens(text: str) -> list[str]:
    tokens = []
    for raw in re.split(r"[\s`,;()\[\]{}<>\"'|*]+", text):
        token = raw.rstrip(".:!?")
        token = token[2:] if token.startswith("./") else token
        if token and _looks_like_path(token):
            tokens.append(token)
    return tokens


def find_references(task: Task, root: Path, known: list[str]) -> list[tuple[str, str]]:
    """Repository paths a task links to or names, as (how it was named, repo-relative path)."""
    refs: list[tuple[str, str]] = []
    for _text, target in LINK_RE.findall(task.body):
        if SCHEME_RE.match(target) or target.startswith("#"):
            continue
        target = target.split("#", 1)[0].split("?", 1)[0]
        if not target:
            continue
        resolved = Path(os.path.normpath(task.file.parent.resolve() / target))
        try:
            rel = resolved.relative_to(root.resolve()).as_posix()
        except ValueError:
            continue
        if target.endswith("/") or resolved.is_dir():
            rel += "/"
        refs.append((f"links {target}", rel))
    prose = LINK_RE.sub(" ", task.body)
    for token in _tokens(prose):
        if (root / token).exists():
            candidates = [token]
        else:
            suffix = "/" + token
            candidates = [p for p in known if p == token or p.endswith(suffix)]
        refs.extend((f"names `{token}`", c) for c in dict.fromkeys(candidates))
    return refs


def _closure(task_id: str, deps: dict[str, list[str]]) -> set[str]:
    seen: set[str] = set()
    stack = list(deps.get(task_id, []))
    while stack:
        dep = stack.pop()
        if dep not in seen:
            seen.add(dep)
            stack.extend(deps.get(dep, []))
    return seen


def hidden_dependencies(tasks: dict[str, Task], root: Path, direct: bool) -> list[Finding]:
    hints = {
        tid: [str(h) for h in t.fields.get("files_hint", []) or []] for tid, t in tasks.items()
    }
    deps = {tid: [str(d) for d in t.fields.get("deps", []) or []] for tid, t in tasks.items()}
    known = sorted(set(_repo_paths(root)) | {h for hs in hints.values() for h in hs})
    findings: list[Finding] = []
    for task_id, task in tasks.items():
        if str(task.fields.get("status", "")) == "done":
            continue  # a finished task cannot wait for work added later
        allowed = set(deps[task_id]) if direct else _closure(task_id, deps)
        by_named: dict[str, list[str]] = {}
        for named, path in find_references(task, root, known):
            by_named.setdefault(named, []).append(path)
        hits: dict[str, list[str]] = {}
        for named, paths in by_named.items():
            if any(_covers(h, p) for p in paths for h in hints[task_id]):
                continue  # the task names its own file
            for other_id, other_hints in hints.items():
                if other_id == task_id or other_id in allowed:
                    continue
                for path in paths:
                    for hint in other_hints:
                        if _covers(hint, path):
                            hits.setdefault(other_id, []).append(
                                f"{named} -> {path} (files_hint {hint})"
                            )
        for other_id, reasons in hits.items():
            cycle = (
                " (and it depends on this task: cycle)"
                if task_id in _closure(other_id, deps)
                else ""
            )
            findings.append(
                Finding(
                    "hidden-dep",
                    task_id,
                    f"edits by {other_id} without {other_id} in deps{cycle}: "
                    + "; ".join(dict.fromkeys(reasons)),
                )
            )
    return findings


# --- entry points ------------------------------------------------------------------------------


def load(tasks_dir: Path) -> tuple[dict[str, Task], dict[str, dict], dict[str, dict]]:
    tasks: dict[str, Task] = {}
    for path in sorted(tasks_dir.glob("*.md")):
        task = read_task_file(path)
        if task is not None:
            tasks[task.id] = task
    json_path = tasks_dir / "tasks.json"
    tracker_path = tasks_dir / "tracker.md"
    json_tasks = read_tasks_json(json_path) if json_path.exists() else {}
    tracker = read_tracker(tracker_path) if tracker_path.exists() else {}
    return tasks, json_tasks, tracker


def check(tasks_dir: Path, root: Path | None = None, direct: bool = False) -> list[Finding]:
    tasks_dir = Path(tasks_dir)
    root = Path(root) if root is not None else find_root(tasks_dir)
    tasks, json_tasks, tracker = load(tasks_dir)
    return compare_sources(tasks, json_tasks, tracker) + hidden_dependencies(tasks, root, direct)


def find_root(start: Path) -> Path:
    for candidate in [start.resolve(), *start.resolve().parents]:
        if (candidate / ".git").exists() or (candidate / "pyproject.toml").exists():
            return candidate
    return Path.cwd()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("tasks_dir", type=Path)
    parser.add_argument("--root", type=Path, help="repository root (default: nearest .git)")
    parser.add_argument("--direct", action="store_true", help="only direct deps satisfy rule 2")
    args = parser.parse_args(argv)
    if not args.tasks_dir.is_dir():
        print(f"error: not a folder: {args.tasks_dir}", file=sys.stderr)
        return 2
    root = args.root if args.root is not None else find_root(args.tasks_dir)
    tasks, json_tasks, tracker = load(args.tasks_dir)
    findings = check(args.tasks_dir, root=root, direct=args.direct)
    print(f"check_tasks: {args.tasks_dir} ({len(tasks)} task files)")
    print(f"comparisons: {applied_comparisons(json_tasks, tracker)}")
    mode = "direct deps only" if args.direct else "transitive deps satisfy (--direct to tighten)"
    print(f"hidden-dep rule: links and paths only, {mode}")
    for finding in findings:
        print(finding)
    print(f"{len(findings)} finding{'' if len(findings) == 1 else 's'}")
    return 1 if findings else 0


if __name__ == "__main__":
    sys.exit(main())
