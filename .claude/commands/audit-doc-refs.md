---
description: Audit every cross-document reference in docs/ with the audit-doc-refs workflow; report only
allowed-tools: Bash(date:*), Bash(find:*), Bash(xargs:*), Bash(sort:*), Bash(wc:*)
---
Run the saved workflow `audit-doc-refs` (`.claude/workflows/audit-doc-refs.mjs`) by name. It is report-only:
it writes `docs/audits/doc-refs-<date>.md` and changes nothing else.

Today: !`date +%F`

Markdown files in docs/ with line counts (past audit reports and this draft folder are left out, so the
audit does not audit itself):

!`find docs -name '*.md' -not -path 'docs/audits/*' -not -path 'docs/commands-draft/*' | sort | xargs wc -l`

Steps:
1. Call the Workflow tool with `name: "audit-doc-refs"` and `args` as a JSON object (not a string):
   `{"date": "<today above>", "wc": "<the wc output above, verbatim, newlines kept>"}`.
   The script groups the files into batches by folder itself. If `docs/audits/doc-refs-<today>.md` already
   exists, say so first and ask whether to overwrite it.
2. When it finishes, check that the run's file count (its first log line) equals the `wc` file count, and
   that `git status --short` shows nothing changed outside `docs/audits/`.
3. Report: references checked, confirmed vs dropped, rounds of the convergence loop, agents and tokens, and
   any batch whose reviewer failed. Do not fix any finding; fixes are a separate change.
