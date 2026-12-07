"""The ui-check baseline never changes by itself (m07-l06).

`make ui-check` compares the refused-value card with this picture. A baseline that a run could
rewrite would make the check compare the page with itself, so its hash is pinned here: replacing the
baseline means a new hash in this file, in a reviewed commit, next to the design change in
refused-value.mock.html.
"""

import hashlib
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BASELINE = ROOT / "web/ui-check/baselines/refused-value.png"
# rendered by `make ui-baseline` from web/ui-check/refused-value.mock.html, 2026-12-07
PINNED_SHA256 = "cb9516c7af7d47311db9d3cf096e9e233b0b2cd33e010b55f4e01cacc748a35c"


def test_baseline_matches_the_pinned_hash() -> None:
    assert hashlib.sha256(BASELINE.read_bytes()).hexdigest() == PINNED_SHA256


def test_the_check_script_only_writes_the_baseline_when_none_exists() -> None:
    script = (ROOT / "web/scripts/ui-check.sh").read_text(encoding="utf-8")
    writes = [line for line in script.splitlines() if re.search(r'(mv|cp|>)\s.*"\$BASELINE"', line)]
    assert writes == ['  mv "$OUT/baseline-new.png" "$BASELINE"']
    guard = script.index('if [[ -e "$BASELINE" ]]; then')
    assert guard < script.index(writes[0]), "the refusal must come before the only write"
