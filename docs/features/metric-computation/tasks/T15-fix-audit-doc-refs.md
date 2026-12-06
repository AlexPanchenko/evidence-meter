---
id: T15
title: "Fix the 34 cross-document references from the 2026-11-29 audit"
layer: "docs"
deps: []
acs: []
files_hint: ["docs/features/metric-computation/CONTEXT.md", "docs/features/metric-computation/PRD.md", "docs/features/metric-computation/adr/0007-shared-return-refusals-as-typed-results.md", "docs/features/metric-computation/data-model.md", "docs/features/metric-computation/plugin-run/adr/0007-return-refusals-as-typed-results-with-stable-codes.md", "docs/features/metric-computation/plugin-run/sad.md", "docs/features/metric-computation/sad.md", "docs/features/metric-computation/skill-run/contracts/cli.md", "docs/features/metric-computation/skill-run/contracts/contract-report.md", "docs/features/metric-computation/skill-run/data-model.md", "docs/features/metric-computation/tasks/T10-cli-compute.md", "docs/features/metric-computation/tasks/T11-nfr-suite.md", "docs/features/metric-computation/tasks/T12-close-contract-deferrals.md", "docs/features/metric-computation/tasks/T3-computation-domain.md", "docs/features/metric-computation/tasks/T9-cli-import.md", "docs/features/metric-computation/tasks/_epic.md", "docs/features/metric-computation/test-plan.md", "docs/idea-brief.md", "docs/skills-draft/brief-builder/references/repo-patterns.md", "docs/skills-draft/brief-builder/templates/idea-brief.md", "docs/skills-draft/contract-builder/README.md", "docs/skills-draft/contract-builder/SKILL.md", "docs/skills-draft/data-model-builder/SKILL.md", "docs/skills-draft/prd-builder/references/repo-patterns.md"]
owner: "capstone owner"
estimate: "M"
status: "done"
wave: 1
---

# T15 — Fix the 34 cross-document references from the 2026-11-29 audit

## Why

The [audit](../../../audits/doc-refs-2026-11-29.md) confirmed 34 references whose target is missing or says something else; most are text
T12 closed but other documents still call open.

## What

Fix each confirmed row (file, line, evidence are in the audit). Text only: no decision changes; a row that
needs a decision goes back to the owner.

## Definition of Done

- [ ] every confirmed finding in the 2026-11-29 audit is fixed, or marked as accepted with a reason in the audit file
- [ ] `/audit-doc-refs` re-run (or a manual re-check of the 34 rows) finds none of them again
- [ ] `make check` passes

## Notes

Found by the m07-l04 hard-level workflow (`wf_02affd41-8df`).
