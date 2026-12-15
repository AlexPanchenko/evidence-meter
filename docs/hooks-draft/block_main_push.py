"""PreToolUse hook: block a `git push` that could land on main (m09-l02).

Draft: the owner installs it as .claude/hooks/block_main_push.py (Claude cannot write there)
and registers it in .claude/settings.json; see docs/hooks-draft/README.md.

Reads the hook JSON on stdin. Exit 2 with a reason on stderr blocks the call; exit 0 lets it
through. Blocks a push that
- names no branch (`git push`, `git push origin`): the default may be the base branch;
- names only `HEAD` or `@`: not an explicit branch name;
- targets main or master (`main`, `+main`, `HEAD:main`, `x:refs/heads/main`);
- pushes many refs at once (`--all`, `--mirror`).
Allows `git push origin worktree-feature-a` and `git push -u origin worktree-feature-a`.
Stdlib only.
"""

import json
import re
import shlex
import sys
from pathlib import PurePosixPath

PROTECTED = ("main", "master")
SEGMENT_SPLIT = re.compile(r"&&|\|\||;|\||\n")
OPTIONS_WITH_VALUE = {"--repo", "--receive-pack", "--exec", "-o", "--push-option", "--signed"}
GIT_OPTIONS_WITH_VALUE = {"-C", "-c", "--git-dir", "--work-tree", "--namespace"}


def push_args(tokens: list[str]) -> list[str] | None:
    """Return the arguments after `git push`, or None when the segment is not a push."""
    if not tokens or PurePosixPath(tokens[0]).name != "git":
        return None
    i = 1
    while i < len(tokens) and tokens[i].startswith("-"):
        i += 2 if tokens[i] in GIT_OPTIONS_WITH_VALUE else 1
    if i < len(tokens) and tokens[i] == "push":
        return tokens[i + 1 :]
    return None


def destination(refspec: str) -> str:
    dst = refspec.lstrip("+").split(":", 1)[-1]
    return dst.removeprefix("refs/heads/")


def problem(args: list[str]) -> str | None:
    flags = [a for a in args if a.startswith("-")]
    if any(f in ("--all", "--mirror") for f in flags):
        return "pushes many branches at once"
    positional, skip = [], False
    for arg in args:
        if skip:
            skip = False
        elif arg in OPTIONS_WITH_VALUE:
            skip = True
        elif not arg.startswith("-"):
            positional.append(arg)
    refspecs = positional[1:]
    if not refspecs:
        return "names no branch, so the default may be the base branch"
    for spec in refspecs:
        if destination(spec) in PROTECTED:
            return f"targets {destination(spec)}"
        if spec.lstrip("+") in ("HEAD", "@"):
            return "uses HEAD instead of a branch name"
    return None


def main() -> int:
    try:
        event = json.load(sys.stdin)
    except json.JSONDecodeError:
        return 0
    if event.get("tool_name") != "Bash":
        return 0
    command = event.get("tool_input", {}).get("command", "")
    for segment in SEGMENT_SPLIT.split(command):
        try:
            tokens = shlex.split(segment)
        except ValueError:
            continue
        args = push_args(tokens)
        reason = problem(args) if args is not None else None
        if reason:
            print(
                f"Blocked: this push {reason}. Push to an explicitly named branch, "
                "e.g. `git push origin worktree-feature-a` (m09-l02: never push to main directly).",
                file=sys.stderr,
            )
            return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
