export const meta = {
  name: 'audit-doc-refs',
  description: 'Audit cross-document references in docs/ (links, ADR nnnn, AC-nn, §n, task ids); verify each finding; report only',
  whenToUse: 'Re-run the docs/ cross-reference audit; args = {date, wc} or {date, batches}',
  phases: [
    { title: 'Review', detail: 'one reviewer per folder batch (~7 files)' },
    { title: 'Verify', detail: 'one independent verifier per batch of findings' },
    { title: 'Converge', detail: 'fresh verifiers for unsure findings, up to round 3' },
    { title: 'Write', detail: 'render docs/audits/doc-refs-<date>.md' },
  ],
}

const DATE = args.date                 // e.g. '2026-11-29' (no Date() in scripts)
if (!/^\d{4}-\d{2}-\d{2}$/.test(DATE || '')) throw new Error('args.date must be YYYY-MM-DD')

// Batches: either given (args.batches, exact replay of a run) or built from args.wc, the raw output of
// `find docs -name '*.md' | sort | xargs wc -l`: grouped by folder, about 7 files and at most ~900 lines each.
function buildBatches(wc) {
  const files = wc.split('\n').map(l => l.trim().match(/^(\d+)\s+(\S+\.md)$/)).filter(Boolean)
    .map(m => ({ lines: +m[1], path: m[2] })).sort((a, b) => a.path < b.path ? -1 : 1)
  const dir = p => p.split('/').slice(0, -1).join('/')
  const out = []
  let cur = null
  for (const f of files) {
    const full = cur && (cur.files.length >= 9 || cur.lines + f.lines > 900 ||
      (cur.files.length >= 5 && dir(f.path) !== cur.dir))
    if (!cur || full) { cur = { name: '', dir: dir(f.path), files: [], lines: 0 }; out.push(cur) }
    cur.files.push(f.path); cur.lines += f.lines; cur.dir = dir(f.path)
  }
  return out.map((b, i) => ({ name: `b${String(i + 1).padStart(2, '0')}-${b.files[0].split('/').slice(1, -1).pop() || 'docs'}`, files: b.files }))
}
const BATCHES = args.batches || buildBatches(args.wc || '')
if (!BATCHES.length) throw new Error('no files: pass args.wc or args.batches')
log(`${BATCHES.length} batches, ${BATCHES.reduce((n, b) => n + b.files.length, 0)} files`)
const MAX_ROUNDS = 3                   // round 1 = phase 2; the while loop runs rounds 2..3
const CHUNK = 6                        // findings per re-verifier in the loop

const CONTEXT = `
Repository: evidence-meter (cwd). REPORT ONLY: do not edit, create or delete any file.
Reference kinds to audit:
- relative Markdown links: target file must exist (resolve relative to the citing file); an #anchor must match a heading.
- "ADR nnnn": three separate ADR sets with colliding numbers: docs/adr/ (repo-level 0001-0004),
  docs/features/metric-computation/adr/ (F1 0001-0009), docs/features/metric-computation/plugin-run/adr/ (0001-0008).
  Decide which set the citing document means (its own folder's set first, or an explicit "F1 ADR"/"repo ADR"/link).
- "AC-nn" (also AC-01b etc.): acceptance criteria are headings "### AC-nn" in the feature PRD.md
  (PRD.prd-builder.md has its own set; resolve by context).
- "§n" / "§n.m": a numbered section of the document named in the sentence, or of the citing doc if none is named.
- task ids T1..T14: docs/features/metric-computation/tasks/T<n>-*.md and tracker.md.
Two checks per reference: (1) the target exists; (2) the target says what the citing sentence claims
(e.g. "ADR 0007 decides X" -> ADR 0007 really decides X; "§6 has the import flow" -> §6 really has it).
Skip obvious template placeholders (NNNN, <slug>, AC-nn, adr/...) in docs/skills-draft/**/templates.
Report a problem only with evidence you read: quote the citing line and the target text (or say it is missing).`

const FINDINGS = {
  type: 'object',
  properties: {
    refs_checked: { type: 'integer' },
    findings: {
      type: 'array',
      items: {
        type: 'object',
        properties: {
          file: { type: 'string' }, line: { type: 'integer' },
          reference: { type: 'string', description: 'the reference text as written' },
          kind: { type: 'string', enum: ['link', 'adr', 'ac', 'section', 'task'] },
          problem: { type: 'string', enum: ['target-missing', 'claim-mismatch', 'ambiguous-target', 'broken-anchor'] },
          detail: { type: 'string' },
          evidence: { type: 'string', description: 'quoted citing line + quoted target text or "not found in <path>"' },
        },
        required: ['file', 'line', 'reference', 'kind', 'problem', 'detail', 'evidence'],
      },
    },
  },
  required: ['refs_checked', 'findings'],
}

const VERDICTS = {
  type: 'object',
  properties: {
    verdicts: {
      type: 'array',
      items: {
        type: 'object',
        properties: {
          id: { type: 'string' },
          verdict: { type: 'string', enum: ['confirmed', 'refuted', 'unsure'] },
          reason: { type: 'string' },
          evidence: { type: 'string', description: 'what you read in source and target, quoted' },
        },
        required: ['id', 'verdict', 'reason', 'evidence'],
      },
    },
  },
  required: ['verdicts'],
}

const key = f => `${f.file}:${f.line}:${f.reference}`
const withIds = (fs, b) => fs.map((f, i) => ({ ...f, id: `${b}-${i + 1}` }))
const chunk = (xs, n) => Array.from({ length: Math.ceil(xs.length / n) }, (_, i) => xs.slice(i * n, i * n + n))

const verifyPrompt = (fs, round) => `${CONTEXT}

You are an independent verifier (round ${round}). Another agent claims the reference problems below.
For EACH one, re-read the citing line in the source file yourself and the target yourself; try to REFUTE it.
- confirmed: you reproduced the problem from your own reading.
- refuted: the target exists and says what is claimed (or the claim misreads the sentence); say why.
- unsure: you could not decide from what you read.
Do not trust the claimant's evidence; quote your own.
Findings (JSON):
${JSON.stringify(fs.map(({ id, file, line, reference, kind, problem, detail }) => ({ id, file, line, reference, kind, problem, detail })), null, 2)}`

// ---- Phase 1 + 2: review each batch, then verify that batch's findings as soon as it lands
const confirmed = [], dropped = []
let unconfirmed = []
const stats = { refs: 0, raw: 0 }

const perBatch = await pipeline(
  BATCHES,
  b => agent(`${CONTEXT}

Audit every cross-document reference in these files (read each file fully, follow every reference to its target):
${b.files.map(f => '- ' + f).join('\n')}
Return only references with a problem, plus the count of references you checked.`,
    { label: `review:${b.name}`, phase: 'Review', schema: FINDINGS }),
  (r, b) => {
    if (!r) return null
    const fs = withIds(r.findings, b.name)
    stats.refs += r.refs_checked; stats.raw += fs.length
    if (!fs.length) return { fs, verdicts: [] }
    return agent(verifyPrompt(fs, 1), { label: `verify:${b.name}`, phase: 'Verify', schema: VERDICTS })
      .then(v => ({ fs, verdicts: v ? v.verdicts : [] }))
  },
)

const failedBatches = BATCHES.filter((b, i) => !perBatch[i]).map(b => b.name)
if (failedBatches.length) log(`Reviewer failed for: ${failedBatches.join(', ')} (not covered)`)

const seen = new Set()
function sort(fs, verdicts, round) {
  const byId = new Map(verdicts.map(v => [v.id, v]))
  for (const f of fs) {
    const v = byId.get(f.id)
    if (v && v.verdict === 'confirmed') confirmed.push({ ...f, verified: v, round })
    else if (v && v.verdict === 'refuted') dropped.push({ ...f, reason: v.reason, round })
    else unconfirmed.push({ ...f, last: v ? v.reason : 'no verdict returned' })
  }
}
for (const r of perBatch.filter(Boolean)) {
  const fresh = r.fs.filter(f => !seen.has(key(f)))   // dedup across batches
  fresh.forEach(f => seen.add(key(f)))
  sort(fresh, r.verdicts, 1)
}
log(`Round 1: ${stats.refs} refs checked, ${stats.raw} raw findings -> ${confirmed.length} confirmed, ${dropped.length} refuted, ${unconfirmed.length} unsure`)

// ---- Convergence: while unconfirmed findings remain and round < 3, re-verify with fresh agents
let round = 1
while (unconfirmed.length && round < MAX_ROUNDS) {
  round++
  const pending = unconfirmed
  unconfirmed = []
  const results = await parallel(chunk(pending, CHUNK).map((c, i) => () =>
    agent(verifyPrompt(c, round), { label: `reverify:r${round}-${i + 1}`, phase: 'Converge', schema: VERDICTS })
      .then(v => ({ c, verdicts: v ? v.verdicts : [] }))))
  results.forEach((r, i) => r ? sort(r.c, r.verdicts, round) : unconfirmed.push(...chunk(pending, CHUNK)[i]))
  log(`Round ${round}: ${confirmed.length} confirmed, ${dropped.length} refuted, ${unconfirmed.length} still unsure`)
}
for (const f of unconfirmed) dropped.push({ ...f, reason: `not confirmed after ${round} rounds: ${f.last}`, round })

// ---- Write the report (one agent, renders the JSON verbatim)
phase('Write')
const out = `docs/audits/doc-refs-${DATE}.md`
await agent(`Create ${out} (create docs/audits/ if needed). Write ONLY this file; change nothing else.
Render the JSON below verbatim, do not re-judge or reword findings.
Structure: "# Cross-document reference audit, ${DATE}"; a summary line (files: ${BATCHES.reduce((n, b) => n + b.files.length, 0)},
references checked: ${stats.refs}, raw findings: ${stats.raw}, confirmed: ${confirmed.length}, dropped: ${dropped.length},
rounds: ${round}${failedBatches.length ? ', batches not covered: ' + failedBatches.join(', ') : ''});
"## Confirmed findings" as a table: File | Line | Reference | Problem | Evidence (problem = problem + ": " + detail;
evidence = the verifier's evidence; escape | in cells); "## Dropped (not confirmed)" table: File | Line | Reference | Claimed problem | Reason dropped.
Sort both by file, then line. Confirmed: ${JSON.stringify(confirmed)}
Dropped: ${JSON.stringify(dropped)}`,
  { label: 'write-report', phase: 'Write', effort: 'low' })

return { out, stats, rounds: round, confirmed: confirmed.length, dropped: dropped.length, failedBatches }
