"""PR rules (AE 3.0 m09-l03): the template sections and the AGENTS.md PR section stay in step."""

from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TEMPLATE = ROOT / ".github" / "pull_request_template.md"
SECTIONS = ["## What changed", "## Why", "## How to check", "## Linked issue"]


def test_template_has_the_sections_in_order() -> None:
    headings = [line for line in TEMPLATE.read_text().splitlines() if line.startswith("## ")]
    assert headings == SECTIONS


def test_template_links_an_issue() -> None:
    assert "Closes #" in TEMPLATE.read_text()


def test_agents_md_pull_request_section_names_the_rules() -> None:
    text = (ROOT / "AGENTS.md").read_text()
    section = text.split("## Pull requests", 1)[1]
    for rule in ("--draft", ".github/pull_request_template.md", "Closes #", "gh pr merge"):
        assert rule in section
