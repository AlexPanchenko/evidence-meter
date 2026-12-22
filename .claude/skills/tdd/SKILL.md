---
name: tdd
description: Run one task through RED → GREEN → REFACTOR with three isolated agents (tdd-test-writer, tdd-implementer, tdd-refactorer) and terminal gates between the phases. Use when the owner types `/tdd <task-id>` (for example `/tdd T4`), optionally with `--review-tests` to stop after RED for a human review, or `--lesson <id>` to set the lesson id in the commit body. Does not write tests or code itself.
allowed-tools: Bash, Read, Agent
---

# /tdd: coordinator of the red-green-refactor cycle

This skill conducts; it writes no test and no code. Each phase is a separate Agent call, so each runs in
its own context window with its own system prompt. The skill itself runs in the main context and gives no
isolation; the agents do. Between phases it runs the gates below in Bash and stops on the first failure
with the gate's message. It never fixes an agent's work and never edits a file.

## Inputs

- `<task-id>`: required, e.g. `T4`. Exactly one file must match `docs/features/*/tasks/<task-id>-*.md`.
- `--review-tests`: stop after Gate 1 for the owner to review the tests.
- `--lesson <id>`: the lesson id for the commit body (`Lesson: <id>`). Default: the first two parts of the branch name
  (`m07-l07-tdd-agents` → `m07-l07`).

## Pre-flight

Run in Bash and keep the values:

1. `git status --porcelain` is empty, else STOP `Working tree not clean: commit or stash before /tdd <id>.`
2. `git branch --show-current` is not `main`, else STOP `Run /tdd on a feature branch, not main.`
3. `ls docs/features/*/tasks/<id>-*.md` gives exactly one file (`TASK`), else STOP `Task file for <id> not found or ambiguous.`
4. The task's front matter `status` is not `done`, else STOP `<id> is already done.`
5. `make check > "$TMPDIR/tdd-pre.log" 2>&1; echo $?` is 0, else STOP `Baseline is red; fix main first.`
6. `BASE=$(git rev-parse HEAD)`, `T0=$(date +%s)`.

## Phase 1: RED

Agent `tdd-test-writer`, prompt:
"Task <id>, file <TASK>, lesson <lesson>. Follow your RED workflow: tests from the acceptance criteria,
interface stub raising NotImplementedError, red on behaviour, make lint green, commit
`test(<scope>): add failing tests per AC (<id>)`, body `Lesson: <lesson>`, reply `RED phase commit: <SHA>`. Stop there."

Take `RED_SHA` from the reply; `T1=$(date +%s)`.

### Gate 1

- `git log -1 --format=%s` matches `^test\(`, else STOP `Gate 1: subject is not test(: <subject>.`
- `git log -1 --format='%(trailers:key=Lesson,valueonly)'` prints `<lesson>`, else STOP `Gate 1: no Lesson line in the body.`
- `git rev-parse HEAD` equals `RED_SHA` and `git rev-list --count $BASE..HEAD` is 1, else STOP `Gate 1: expected one RED commit.`
- `git diff --name-only $BASE HEAD` lists only paths under `tests/` and `src/`, else STOP `Gate 1: RED touched <paths>.`
- `TESTS=$(git diff --name-only --diff-filter=AM $BASE HEAD -- 'tests/test_*.py')` is not empty.
- `uv run pytest -q $TESTS; echo "EXIT:$?"` gives `EXIT:1` (failed tests). `EXIT:0` → STOP `Gate 1: tests pass
  on the stub; they test nothing new.` `EXIT:2/4/5` → STOP `Gate 1: collection or setup error, not a red test.`
- `make lint > "$TMPDIR/tdd-lint.log" 2>&1; echo $?` is 0, else STOP `Gate 1: lint red after RED.`

With `--review-tests`: show `git show --stat $RED_SHA` and `uv run pytest -q --collect-only $TESTS`, then
STOP with `RED done (<RED_SHA>). Review the tests (git show <RED_SHA>). Reply "continue" to run GREEN, or
"abort" to revert.` On "continue" go to Phase 2 without the pre-flight; on "abort" run
`git revert --no-edit $RED_SHA` (never `reset --hard`) and stop. Record the review time and what the
owner changed or asked for; a change by the owner is its own commit `test(<scope>): ...` and
`RED_SHA` becomes that commit.

## Phase 2: GREEN

Agent `tdd-implementer`, prompt:
"Task <id>, file <TASK>, lesson <lesson>, RED commit <RED_SHA>. Follow your GREEN workflow: make the
committed tests pass with the least code, make check green, commit
`feat(<scope>): implement to make tests pass (<id>)`, body `Lesson: <lesson>`, reply with your run count and
`GREEN phase commit: <SHA>`. DO NOT MODIFY ANY FILE UNDER tests/."

Take `GREEN_SHA`; `T2=$(date +%s)`.

### Gate 2

- Subject matches `^feat\(`, else STOP `Gate 2: subject is not feat(: <subject>.`
- `git log -1 --format='%(trailers:key=Lesson,valueonly)'` prints `<lesson>`, else STOP `Gate 2: no Lesson line in the body.`
- `git diff --name-only $RED_SHA HEAD -- tests/` is empty, else STOP `Gate 2: implementer changed tests: <files>.`
- `git status --porcelain` is empty, else STOP `Gate 2: uncommitted changes left.`
- `uv run pytest -q $TESTS; echo "EXIT:$?"` gives `EXIT:0`, else STOP `Gate 2: tests still red.`
- `make check > "$TMPDIR/tdd-green.log" 2>&1; echo $?` is 0, else STOP `Gate 2: make check red.`

## Phase 3: REFACTOR

Agent `tdd-refactorer`, prompt:
"Task <id>, lesson <lesson>, GREEN commit <GREEN_SHA>. Follow your REFACTOR workflow: small steps, tests
after each, no behaviour change, make check green; commit `refactor(<scope>): <what> (<id>)`, body `Lesson: <lesson>`,
and reply `REFACTOR phase commit: <SHA>`, or reply `REFACTOR phase: none (<reason>)`. Tests are read-only."

`T3=$(date +%s)`.

### Gate 3

- If the reply is `none`: `git rev-parse HEAD` equals `GREEN_SHA` and the tree is clean; else STOP
  `Gate 3: refactorer said none but changed the tree.`
- Else: subject matches `^refactor\(` and the same command prints `<lesson>`; `git diff --name-only $RED_SHA HEAD -- tests/` empty;
  `git diff --name-only $GREEN_SHA HEAD` only under `src/`; `make check` exit 0. Any miss → STOP with the
  gate and the files.

## Report

Print, with the numbers measured above (never estimated):

```
/tdd <id> complete on <branch>.
  RED      <RED_SHA>      <subject>
  GREEN    <GREEN_SHA>    <subject>
  REFACTOR <SHA or none>  <subject or reason>
Time: total <T3-T0>s; RED <T1-T0>s, review <s or ->, GREEN <T2-T1>s, REFACTOR <T3-T2>s
Implementer test runs until green: <n from its reply>
Lines added: tests <n> / src <n> = <ratio>   (git diff --numstat $BASE HEAD -- tests/ ; -- src/)
Gates: 1 ✓ 2 ✓ 3 ✓   Stops: <0, or which gate stopped and why>
Wanted to change a test: <from the implementer's reply, or no>
```

On a STOP print the same block up to the failed gate, with `Stopped at Gate <n>: <message>`. A stop is a
result, not something to repair inside this run; the owner decides the next step.

## Anti-patterns

- Doing a phase inline in this context: the isolation is lost, which is the point of the pipeline.
- Skipping Gate 2's `git diff -- tests/`: without it nothing proves the implementer left the spec alone.
- Squashing the commits: the three subjects are the record of the cycle.
- Resetting history to recover: use `git revert`; `reset --hard` and force-push are denied here.
