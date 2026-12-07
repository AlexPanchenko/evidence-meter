#!/usr/bin/env bash
# Browser check for the refused-value card (m07-l06), driven by the Playwright CLI (playwright-cli).
#
#   ui-check.sh check     render the component, screenshot it, pixel-diff against the fixed baseline
#   ui-check.sh baseline  render the design mock into the baseline, only when no baseline exists yet
#
# Exit code is the proof: 0 = diff at or below the threshold, 1 = above it (or sizes differ).
# Chromium cannot start in the agent sandbox, so the owner runs this (like `make diagrams`).
# The baseline is read-only here: `check` never writes it and `baseline` refuses to overwrite it.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
cd "$ROOT"
MODE="${1:-check}"
BASELINE="web/ui-check/baselines/refused-value.png"
OUT="var/ui-check"
SESSION="ui-check"
PORT=5174
THRESHOLD="${UI_CHECK_THRESHOLD:-0.5}"
SELECTOR='[data-testid="refused-value"]'
PROBE='() => [document.querySelector("[data-testid=refused-value]"), ...document.querySelectorAll("[data-testid=refused-value] *")].map(e => { const r = e.getBoundingClientRect(), c = getComputedStyle(e); return `${e.className || e.tagName} ${r.width.toFixed(1)}x${r.height.toFixed(1)} font ${c.fontSize}/${c.lineHeight} ${c.fontWeight} ${c.fontFamily.slice(0, 24)} align ${c.textAlign} spacing ${c.letterSpacing} color ${c.color} margin ${c.margin} padding ${c.padding}` }).join("\n")'

mkdir -p "$OUT"
exec > >(tee "$OUT/last-$MODE.log") 2>&1
echo "ui-check $MODE $(date -u +%FT%TZ) $(git rev-parse --short HEAD)$(git diff --quiet || echo '+dirty')"

diagnose() { # what the browser actually has, printed when a step fails
  echo "--- page at failure"
  playwright-cli -s="$SESSION" --raw eval '() => `${location.href} | title: ${document.title} | testids: ${[...document.querySelectorAll("[data-testid]")].map(e => e.dataset.testid).join(",") || "none"}`' 2>&1 || true
  playwright-cli -s="$SESSION" snapshot 2>&1 | head -40 || true
}

step() { # run one playwright-cli step; on failure print its output, the page state, and stop
  local out rc=0
  out="$(playwright-cli -s="$SESSION" "$@" 2>&1)" || rc=$?
  if [[ $rc -ne 0 || "$out" == *"### Error"* ]]; then
    echo "FAILED: playwright-cli $1"; echo "$out"; diagnose; exit 1
  fi
}

shoot() { # url, target png
  curl -sf -o /dev/null "$1" || { echo "FAILED: Vite does not serve $1"; exit 1; }
  step open --config=.playwright/cli.config.json "$1"
  step run-code "async page => { await page.waitForSelector('$SELECTOR', { timeout: 10000 }); }"
  step screenshot "$SELECTOR" --filename="$ROOT/$2"
  [[ -s "$ROOT/$2" ]] || { echo "FAILED: no screenshot at $2"; exit 1; }
  echo "--- computed styles ($1)"
  playwright-cli -s="$SESSION" --raw eval "$PROBE"
  playwright-cli -s="$SESSION" close >/dev/null
}

# playwright-cli blocks file: URLs, so the mock and the component are both served by Vite.
playwright-cli -s="$SESSION" close >/dev/null 2>&1 || true  # a session left by an earlier failed run
# Run from web/ so Vite uses web/ as its root and loads web/vite.config.ts.
(cd web && exec node_modules/.bin/vite --host 127.0.0.1 --port "$PORT" --strictPort) >"$OUT/vite.log" 2>&1 &
VITE=$!
trap 'playwright-cli -s="$SESSION" close >/dev/null 2>&1 || true; kill $VITE 2>/dev/null || true' EXIT
READY=no
for _ in $(seq 60); do curl -sf -o /dev/null "http://127.0.0.1:$PORT/" && { READY=yes; break; }; sleep 0.5; done
[[ $READY == yes ]] || { echo "FAILED: Vite not ready on port $PORT"; cat "$OUT/vite.log"; exit 1; }
BASE_URL="http://127.0.0.1:$PORT/ui-check"

if [[ "$MODE" == baseline ]]; then
  if [[ -e "$BASELINE" ]]; then
    echo "refused: $BASELINE exists; a baseline is replaced only by hand, in a reviewed commit"
    exit 1
  fi
  shoot "$BASE_URL/refused-value.mock.html" "$OUT/baseline-new.png"
  mkdir -p "$(dirname "$BASELINE")"
  mv "$OUT/baseline-new.png" "$BASELINE"
  echo "baseline written: $BASELINE ($(shasum -a 256 "$BASELINE" | cut -c1-64))"
  exit 0
fi

[[ -e "$BASELINE" ]] || { echo "no baseline: run 'make ui-baseline' first"; exit 1; }
shoot "$BASE_URL/refused-value.html" "$OUT/refused-value.png"
echo "--- pixel diff"
uv run python tools/pixel_diff/pixel_diff.py "$BASELINE" "$OUT/refused-value.png" \
  --threshold "$THRESHOLD" --diff "$OUT/refused-value.diff.png"
