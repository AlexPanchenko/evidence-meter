---
id: T13
title: "Fix lint_mermaid: report ';' inside message text"
layer: "tooling"
deps: []
acs: []
files_hint: ["docs/skills-draft/sad-builder/scripts/lint_mermaid.py", "docs/skills-draft/sad-builder/scripts/test_lint_mermaid.py"]
owner: "capstone owner"
estimate: "S"
status: "todo"
wave: 1
---

# T13 — Fix lint_mermaid: report ';' inside message text

## Why

Mermaid ends a statement at `;`, so a `;` inside sequence message text breaks the diagram, and `lint_mermaid.py` passes it. The plugin-run SAD hit this (`beee122`).

## What

Report a `;` inside sequence message text as a failure, with the line. Test next to the script.

## Definition of Done

- [ ] a test that fails first: a `;` inside sequence message text is reported, because Mermaid ends a statement at `;`
- [ ] the SAD and the plugin-run SAD still pass the lint
- [ ] after integration, the fixed lint passes on both SADs as merged with T12
- [ ] `make check` passes

## Notes

The installed copy in `.claude/skills/sad-builder/` is out of scope; copy it by hand after merge (the sandbox blocks writes under `.claude/`). testpaths are set on main (pre-step); do not edit pyproject.toml.
