---
id: T16
title: "Harden the definitions and snapshot readers at their input edges"
layer: "app"
deps: ["T4", "T5"]
acs: ["AC-05", "AC-07"]
files_hint: ["src/evidence_meter/definitions/", "src/evidence_meter/collection/", "tests/test_definitions.py", "tests/test_collection_import.py"]
owner: "capstone owner"
estimate: "S"
status: "todo"
wave: 4
---

# T16 — Harden the definitions and snapshot readers at their input edges

## Why

Found on 2026-12-07 (m07-l07): the isolated refactorer of the `/tdd` run on `m07-l07-tdd-agents` listed
input-edge bugs; the ones below were re-checked against the kept implementation (`m07-l07-single`), plus
two gaps that run reported itself. Depends on [T4](T4-definitions-reader.md) and [T5](T5-collection-import.md).

## What

One failing test per item first, then the fix:

1. A deeply nested JSON snapshot raises `RecursionError` past `snapshot_file.read`; it must be
   `snapshot_invalid`, nothing stored.
2. A repeated issue key in a snapshot is merged silently; refuse it as `snapshot_invalid`.
3. An empty `from` state is accepted; treat it as invalid like an empty `to` state.
4. `imported_at` and `transitioned_at` drop the fraction when it is zero, so text order is wrong
   (`09:00:00.5Z` sorts before `09:00:00Z`); store a fixed precision so T6 can order by text.
5. A version table with its own `definition_id` key overrides the one the version hash uses; reject it
   or hash the id outside the table's keys.
6. An unknown definition id or version number is a usage error with no test; pin the chosen behaviour.

## Definition of Done

- [ ] one test per item above, red before the fix (committed as `test(...)`), green after
- [ ] `git diff <red> HEAD -- tests/` empty after the fix
- [ ] `make check` passes

## Notes

T6 orders snapshots by `imported_at`, so it waits for item 4.
