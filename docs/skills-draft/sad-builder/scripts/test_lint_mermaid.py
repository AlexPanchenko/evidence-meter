"""Tests for lint_mermaid.py: a ';' in sequence message text ends the Mermaid statement."""

import importlib.util
from pathlib import Path

import pytest

_SPEC = importlib.util.spec_from_file_location(
    "lint_mermaid", Path(__file__).with_name("lint_mermaid.py")
)
lint_mermaid = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(lint_mermaid)

FENCE = "```"


def _sad(tmp_path: Path, body: str) -> Path:
    path = tmp_path / "sad.md"
    path.write_text(f"# Demo SAD\n\n{FENCE}mermaid\n{body}{FENCE}\n", encoding="utf-8")
    return path


def _run(tmp_path: Path, body: str, capsys) -> tuple[int, str]:
    code = lint_mermaid.main([str(_sad(tmp_path, body))])
    return code, capsys.readouterr().out


SEQ_HEAD = "sequenceDiagram\n    actor Lead\n    participant Cli\n    participant Engine\n"


@pytest.mark.parametrize(
    "line",
    [
        "    Cli-->>Lead: plain reason, non-zero exit; nothing stored",
        "    Lead->>Cli: compute team-alpha;",
        "    Cli->>+Engine: run metric-x; then wait",
        "    Note over Cli,Engine: retry once; then stop",
        "    Note right of Engine: done; nothing kept",
    ],
)
def test_semicolon_in_message_text_fails_with_the_line(tmp_path, capsys, line):
    code, out = _run(tmp_path, SEQ_HEAD + line + "\n", capsys)
    assert code == 1
    assert "FAIL" in out
    assert "';' in message text ends the Mermaid statement" in out
    assert line.strip() in out


@pytest.mark.parametrize(
    "line",
    [
        "    Cli-->>Lead: plain reason, non-zero exit, nothing stored",
        "    Cli-->>Lead: a#59;b written as an entity code",
        "    participant Store;",
        "    %% a comment; not a statement",
    ],
)
def test_no_semicolon_failure_outside_message_text(tmp_path, capsys, line):
    body = SEQ_HEAD + "    participant Store\n" + line + "\n"
    code, out = _run(tmp_path, body, capsys)
    assert code == 0, out
    assert "message text" not in out


def test_semicolon_in_c4_label_is_not_a_sequence_failure(tmp_path, capsys):
    body = (
        "C4Context\n"
        '    Person(lead, "Team lead", "Reads the page; asks why")\n'
        '    System(meter, "Demo meter", "Computes; refuses")\n'
        '    Rel(lead, meter, "Runs; reads")\n'
    )
    code, out = _run(tmp_path, body, capsys)
    assert code == 0, out
