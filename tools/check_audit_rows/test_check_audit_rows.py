import json
from pathlib import Path

import pytest
from check_audit_rows import main, run

REPO = Path(__file__).resolve().parents[2]
EXPECT = REPO / "docs/audits/doc-refs-2026-11-29.expect.json"


def write_case(tmp_path: Path, doc: str, entry: dict, resolution: str = "") -> Path:
    (tmp_path / "doc.md").write_text(doc, encoding="utf-8")
    (tmp_path / "audit.md").write_text("# Audit\n" + resolution, encoding="utf-8")
    spec = {"audit": "audit.md", "rows": [{"row": "R01", "file": "doc.md", **entry}]}
    path = tmp_path / "expect.json"
    path.write_text(json.dumps(spec), encoding="utf-8")
    return path


def state(tmp_path: Path, *args) -> str:
    return run(write_case(tmp_path, *args), tmp_path)[0].state


def test_stale_text_still_there_is_open(tmp_path):
    assert state(tmp_path, "it says 12 tasks here\n", {"absent": ["12 tasks"]}) == "open"


def test_stale_text_gone_is_fixed(tmp_path):
    assert state(tmp_path, "it says 15 tasks here\n", {"absent": ["12 tasks"]}) == "fixed"


def test_rewrapped_stale_text_is_still_found(tmp_path):
    entry = {"absent": ["test plan, 12 tasks)"]}
    assert state(tmp_path, "test plan,\n  12 tasks)\n", entry) == "open"


def test_present_text_and_pattern(tmp_path):
    doc = "| AC-06 | import refuses an open period |\n"
    assert state(tmp_path, doc, {"present_re": [r"(?m)^\| AC-06[^\n]*\bimport"]}) == "fixed"
    assert state(tmp_path, doc, {"present": ["test_compute_reproducibility.py"]}) == "open"


def test_accepted_needs_a_reason(tmp_path):
    table = "## Resolution\n\n| Row | State | Reason |\n|---|---|---|\n"
    entry = {"absent": ["stale"]}
    with_reason = table + "| R01 | accepted | fixed via R10 |\n"
    assert state(tmp_path, "stale\n", entry, with_reason) == "accepted"
    assert state(tmp_path, "stale\n", entry, table + "| R01 | accepted |  |\n") == "open"


def test_exit_codes(tmp_path, capsys):
    path = write_case(tmp_path, "stale\n", {"absent": ["stale"]})
    assert main([str(path), "--root", str(tmp_path)]) == 1
    assert "open: 1" in capsys.readouterr().out
    assert main([str(tmp_path / "missing.json")]) == 2


@pytest.mark.parametrize("entry", json.loads(EXPECT.read_text(encoding="utf-8"))["rows"])
def test_real_expectations_name_existing_files(entry):
    assert (REPO / entry["file"]).is_file(), entry["row"]
