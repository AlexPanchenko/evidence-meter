---
id: T14
title: "Add a task dependency checker"
layer: "tooling"
deps: []
acs: []
files_hint: ["tools/check_tasks/check_tasks.py", "tools/check_tasks/test_check_tasks.py"]
owner: "capstone owner"
estimate: "S"
status: "todo"
wave: 1
---

# T14 — Add a task dependency checker

## Why

T1's DoD parses F1 ADR 0007, which T12 edits, but T1 listed no deps (found 2026-11-29). Nothing checks that tasks.json, the task files and the tracker agree.

## What

A standard-library script that reads a feature's `tasks/` folder and reports mismatches and hidden dependencies. Read only.

## Definition of Done

- [ ] reports tasks.json vs task front matter vs tracker.md mismatches in deps, status and files_hint
- [ ] reports a hidden dependency: task X links to or names by path a file that task Y's files_hint edits, and X does not list Y in deps; the rule matches links and paths, not prose; a fixture proves it
- [ ] a real finding on the current tree is reported, not fixed, by the executor
- [ ] `make check` passes

## Notes

testpaths are set on main (pre-step); do not edit pyproject.toml.
