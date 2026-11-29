"""Tests for the task dependency checker (T14).

Every fixture is an invented feature (`demo-feature`) built in `tmp_path`: a repository root with
`docs/features/demo-feature/tasks/` (tasks.json, tracker.md, one file per task) and a few files the
tasks point at. Each test starts from a consistent tree and changes one thing.
"""

import json
import subprocess
import sys
from pathlib import Path

import pytest
from check_tasks import check, main

FEATURE = "docs/features/demo-feature"

# Each task: deps, status, files_hint, body (Markdown below the front matter).
BASE_TASKS: dict[str, dict] = {
    "T1": {
        "deps": [],
        "status": "done",
        "files_hint": [f"{FEATURE}/adr/0001-demo-decision.md", f"{FEATURE}/contracts/"],
        "body": "Edits [the decision](../adr/0001-demo-decision.md) and the contract folder.",
    },
    "T2": {
        "deps": ["T1"],
        "status": "todo",
        "files_hint": ["src/demo_pkg/widgets/", "tests/test_widgets.py"],
        "body": (
            "Reads [ADR 0001](../adr/0001-demo-decision.md); writes `src/demo_pkg/widgets/core.py`."
        ),
    },
    "T3": {
        "deps": ["T2"],
        "status": "todo",
        "files_hint": ["src/demo_pkg/cli.py", "tests/test_cli.py"],
        "body": "Calls the widgets; see the plan.",
    },
}


def _front_matter(task_id: str, task: dict) -> str:
    return (
        "---\n"
        f"id: {task_id}\n"
        f'title: "Demo task {task_id}"\n'
        f"deps: {json.dumps(task['deps'])}\n"
        f"files_hint: {json.dumps(task['files_hint'])}\n"
        f'status: "{task["status"]}"\n'
        "---\n\n"
        f"# {task_id} — Demo task\n\n"
        f"{task['body']}\n"
    )


def build_tree(
    root: Path,
    tasks: dict[str, dict],
    *,
    json_override: dict[str, dict] | None = None,
    tracker_override: dict[str, dict] | None = None,
) -> Path:
    """Write a consistent demo tree; the overrides change one source only."""
    tasks_dir = root / FEATURE / "tasks"
    tasks_dir.mkdir(parents=True)
    (root / FEATURE / "adr").mkdir()
    (root / FEATURE / "adr" / "0001-demo-decision.md").write_text("# ADR 0001\n")
    (root / FEATURE / "contracts").mkdir()
    (root / FEATURE / "contracts" / "cli.md").write_text("# CLI\n")
    (root / "src" / "demo_pkg" / "widgets").mkdir(parents=True)
    (root / "src" / "demo_pkg" / "widgets" / "core.py").write_text("")
    (root / "src" / "demo_pkg" / "cli.py").write_text("")

    json_tasks = []
    rows = []
    for task_id, task in tasks.items():
        (tasks_dir / f"{task_id}-demo.md").write_text(_front_matter(task_id, task))
        entry = {"id": task_id, "deps": task["deps"], "files_hint": task["files_hint"]}
        entry.update((json_override or {}).get(task_id, {}))
        json_tasks.append(entry)
        row = {"deps": task["deps"], "status": task["status"]}
        row.update((tracker_override or {}).get(task_id, {}))
        blocked = ", ".join(row["deps"]) or "—"
        rows.append(
            f"| [{task_id}]({task_id}-demo.md) | Demo task {task_id} | docs | owner | S "
            f"| {blocked} | {row['status']} |"
        )
    (tasks_dir / "tasks.json").write_text(
        json.dumps({"slug": "demo-feature", "tasks": json_tasks}, indent=2)
    )
    (tasks_dir / "tracker.md").write_text(
        "# Tracker\n\n"
        "| # | Task | Layer | Owner | Estimate | Blocked by | Status |\n"
        "|---|---|---|---|---|---|---|\n" + "\n".join(rows) + "\n"
    )
    return tasks_dir


def tasks_with(**changes: dict) -> dict[str, dict]:
    tasks = {task_id: dict(task) for task_id, task in BASE_TASKS.items()}
    for task_id, change in changes.items():
        tasks[task_id] = {**tasks.get(task_id, {}), **change}
    return tasks


def kinds(findings) -> list[tuple[str, str]]:
    return sorted((f.kind, f.task) for f in findings)


def test_consistent_tree_has_no_findings(tmp_path):
    assert check(build_tree(tmp_path, BASE_TASKS), root=tmp_path) == []


# --- Rule 1: the three sources agree --------------------------------------------------------


def test_deps_mismatch_between_tasks_json_and_front_matter(tmp_path):
    tasks_dir = build_tree(tmp_path, BASE_TASKS, json_override={"T3": {"deps": []}})
    findings = check(tasks_dir, root=tmp_path)
    assert kinds(findings) == [("mismatch", "T3")]
    assert "deps" in findings[0].message
    assert "tasks.json" in findings[0].message


def test_deps_mismatch_between_tracker_and_front_matter(tmp_path):
    tasks_dir = build_tree(tmp_path, BASE_TASKS, tracker_override={"T2": {"deps": []}})
    findings = check(tasks_dir, root=tmp_path)
    # The front matter is the reference: each other source is compared with it once.
    assert kinds(findings) == [("mismatch", "T2")]
    assert "tracker.md" in findings[0].message
    assert "deps" in findings[0].message


def test_deps_order_does_not_matter(tmp_path):
    tasks = tasks_with(T3={"deps": ["T2", "T1"]})
    tasks_dir = build_tree(tmp_path, tasks, json_override={"T3": {"deps": ["T1", "T2"]}})
    assert check(tasks_dir, root=tmp_path) == []


def test_status_mismatch_between_front_matter_and_tracker(tmp_path):
    tasks_dir = build_tree(tmp_path, BASE_TASKS, tracker_override={"T1": {"status": "todo"}})
    findings = check(tasks_dir, root=tmp_path)
    assert kinds(findings) == [("mismatch", "T1")]
    assert "status" in findings[0].message


def test_files_hint_mismatch_between_tasks_json_and_front_matter(tmp_path):
    tasks_dir = build_tree(
        tmp_path, BASE_TASKS, json_override={"T3": {"files_hint": ["src/demo_pkg/cli.py"]}}
    )
    findings = check(tasks_dir, root=tmp_path)
    assert kinds(findings) == [("mismatch", "T3")]
    assert "files_hint" in findings[0].message


def test_task_missing_from_tracker_is_reported(tmp_path):
    tasks_dir = build_tree(tmp_path, BASE_TASKS)
    tracker = tasks_dir / "tracker.md"
    tracker.write_text("\n".join(ln for ln in tracker.read_text().splitlines() if "[T3]" not in ln))
    findings = check(tasks_dir, root=tmp_path)
    assert kinds(findings) == [("missing", "T3")]
    assert "tracker.md" in findings[0].message


# --- Rule 2: hidden dependencies, links and paths only, never prose ------------------------


def test_link_to_a_file_another_task_edits_without_dep_is_hidden(tmp_path):
    tasks = tasks_with(T3={"body": "Follows [the decision](../adr/0001-demo-decision.md)."})
    tasks = tasks_with(**{"T3": {**tasks["T3"], "deps": []}})
    findings = check(build_tree(tmp_path, tasks), root=tmp_path)
    assert kinds(findings) == [("hidden-dep", "T3")]
    message = findings[0].message
    assert "T1" in message
    assert f"{FEATURE}/adr/0001-demo-decision.md" in message


def test_done_task_is_not_checked_for_hidden_dependencies(tmp_path):
    # A finished task cannot wait for work added later, so its links are not findings.
    tasks = tasks_with(
        T3={
            "deps": [],
            "status": "done",
            "body": "Follows [the decision](../adr/0001-demo-decision.md).",
        }
    )
    assert check(build_tree(tmp_path, tasks), root=tmp_path) == []


def test_link_with_dep_listed_is_not_hidden(tmp_path):
    # T2 links the ADR that T1 edits and lists T1 in deps.
    assert check(build_tree(tmp_path, BASE_TASKS), root=tmp_path) == []


def test_prose_naming_the_same_file_is_not_a_path(tmp_path):
    tasks = tasks_with(T3={"deps": [], "body": "Follows F1 ADR 0001 and the demo decision."})
    assert check(build_tree(tmp_path, tasks), root=tmp_path) == []


def test_link_text_alone_does_not_count_when_target_is_elsewhere(tmp_path):
    tasks = tasks_with(T3={"deps": [], "body": "See [ADR 0001 notes](https://example.org/adr)."})
    assert check(build_tree(tmp_path, tasks), root=tmp_path) == []


def test_path_named_in_code_span_under_a_folder_hint_is_hidden(tmp_path):
    # T2's files_hint has the folder src/demo_pkg/widgets/; the named file sits under it.
    tasks = tasks_with(T3={"deps": ["T1"], "body": "Imports `src/demo_pkg/widgets/core.py`."})
    findings = check(build_tree(tmp_path, tasks), root=tmp_path)
    assert kinds(findings) == [("hidden-dep", "T3")]
    assert "T2" in findings[0].message


def test_partial_path_resolves_against_the_tree(tmp_path):
    tasks = tasks_with(T3={"deps": ["T1"], "body": "Imports `widgets/core.py`."})
    findings = check(build_tree(tmp_path, tasks), root=tmp_path)
    assert kinds(findings) == [("hidden-dep", "T3")]
    assert "T2" in findings[0].message


def test_link_into_a_folder_hint_is_hidden(tmp_path):
    tasks = tasks_with(T3={"body": "Replies per [the contract](../contracts/cli.md)."})
    tasks = tasks_with(**{"T3": {**tasks["T3"], "deps": []}})
    findings = check(build_tree(tmp_path, tasks), root=tmp_path)
    assert kinds(findings) == [("hidden-dep", "T3")]
    assert "T1" in findings[0].message


def test_naming_a_folder_that_only_contains_another_tasks_file_is_not_a_finding(tmp_path):
    # T3 edits src/demo_pkg/cli.py; T1 names the package folder as an area, not that file.
    tasks = tasks_with(
        T1={
            "body": "Records pass through `demo_pkg/` and [the package](../../../../src/demo_pkg/)."
        }
    )
    assert check(build_tree(tmp_path, tasks), root=tmp_path) == []


def test_task_naming_its_own_files_is_not_a_finding(tmp_path):
    # T3 edits src/demo_pkg/cli.py; naming it is not a dependency even if another task edits it too.
    tasks = tasks_with(
        T3={"body": "Edits `src/demo_pkg/cli.py` and `cli.py`; see `tests/test_cli.py`."},
        T4={
            "deps": [],
            "status": "todo",
            "files_hint": ["src/demo_pkg/cli.py"],
            "body": "Shares the command file with T3.",
        },
    )
    assert check(build_tree(tmp_path, tasks), root=tmp_path) == []


def test_transitive_dep_satisfies_by_default_and_not_with_direct(tmp_path):
    # T3 depends on T2, which depends on T1; T3 links T1's ADR.
    tasks = tasks_with(T3={"body": "Follows [the decision](../adr/0001-demo-decision.md)."})
    tasks_dir = build_tree(tmp_path, tasks)
    assert check(tasks_dir, root=tmp_path) == []
    direct = check(tasks_dir, root=tmp_path, direct=True)
    assert kinds(direct) == [("hidden-dep", "T3")]
    assert "T1" in direct[0].message


@pytest.mark.parametrize("token", ["e.g.", "and/or", "§6", "AC-01..AC-03", "~/.config/demo/x.toml"])
def test_tokens_that_are_not_repository_paths_are_ignored(tmp_path, token):
    tasks = tasks_with(T3={"deps": [], "body": f"Notes: {token} and `{token}`."})
    assert check(build_tree(tmp_path, tasks), root=tmp_path) == []


# --- CLI ------------------------------------------------------------------------------------


def test_main_exits_zero_on_a_clean_tree(tmp_path, capsys):
    tasks_dir = build_tree(tmp_path, BASE_TASKS)
    assert main([str(tasks_dir), "--root", str(tmp_path)]) == 0
    assert "0 findings" in capsys.readouterr().out


def test_cli_exits_non_zero_and_prints_each_finding(tmp_path):
    tasks_dir = build_tree(tmp_path, BASE_TASKS, tracker_override={"T1": {"status": "todo"}})
    script = Path(__file__).with_name("check_tasks.py")
    result = subprocess.run(
        [sys.executable, str(script), str(tasks_dir), "--root", str(tmp_path)],
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 1
    assert "mismatch T1" in result.stdout
    assert "1 finding" in result.stdout


def test_cli_rejects_a_missing_folder(tmp_path):
    assert main([str(tmp_path / "absent")]) == 2
