"""The PreToolUse hook that blocks a push that could land on main (AE 3.0 m09-l02).

Runs the installed hook (.claude/hooks/) when present, else the draft (docs/hooks-draft/):
hook JSON on stdin, exit 2 blocks.
"""

import json
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
NAME = "block_main_push.py"
HOOK = next(
    p
    for p in (ROOT / ".claude" / "hooks" / NAME, ROOT / "docs" / "hooks-draft" / NAME)
    if p.exists()
)


def run_hook(command: str, tool: str = "Bash") -> subprocess.CompletedProcess[str]:
    event = {"tool_name": tool, "tool_input": {"command": command}}
    return subprocess.run(
        [sys.executable, "-I", str(HOOK)],
        input=json.dumps(event),
        capture_output=True,
        text=True,
        check=False,
    )


@pytest.mark.parametrize(
    "command",
    [
        "git push",
        "git push origin",
        "git push -u origin",
        "git push origin main",
        "git push origin master",
        "git push origin +main",
        "git push origin HEAD:main",
        "git push origin worktree-a:refs/heads/main",
        "git push origin HEAD",
        "git push --all origin",
        "git push --mirror",
        "git -C . push origin main",
        "make check && git push origin main",
    ],
)
def test_risky_pushes_are_blocked(command: str) -> None:
    result = run_hook(command)
    assert result.returncode == 2
    assert "explicitly named branch" in result.stderr


@pytest.mark.parametrize(
    "command",
    [
        "git push origin worktree-merge-a",
        "git push -u origin worktree-merge-a",
        "git push origin worktree-a:worktree-a",
        "git push --dry-run origin m09-l02-hard",
        "git status",
        "git log origin/main",
        "echo git push origin main",
    ],
)
def test_named_branch_pushes_and_other_commands_pass(command: str) -> None:
    assert run_hook(command).returncode == 0


def test_other_tools_and_bad_input_pass() -> None:
    assert run_hook("git push origin main", tool="Read").returncode == 0
    bad = subprocess.run(
        [sys.executable, "-I", str(HOOK)], input="not json", capture_output=True, text=True
    )
    assert bad.returncode == 0
