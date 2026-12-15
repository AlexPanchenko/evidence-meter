.PHONY: wt-env sync dev dev-api dev-web test lint format migrate diagrams ui-check ui-baseline check

# Per-worktree environment (scripts/wt-env.sh writes .env.worktree); the main checkout needs neither file.
-include .env
-include .env.worktree
API_PORT ?= 8000
WEB_PORT ?= 5173
export API_PORT WEB_PORT
ifdef EVIDENCE_METER_DB
export EVIDENCE_METER_DB
endif

WEB = npm --prefix web
# mermaid-cli renders with a Chromium kept in web/node_modules (see web/.puppeteerrc.cjs).
export PUPPETEER_CACHE_DIR := $(CURDIR)/web/node_modules/.cache/puppeteer
# Extra mmdc flags; CI passes a puppeteer config there.
MMDC_FLAGS ?=

# Give this git worktree its own ports, database file and dependencies.
wt-env:
	scripts/wt-env.sh

# Install or update both environments after a change to pyproject.toml, uv.lock or web/package-lock.json.
sync:
	uv sync
	$(WEB) ci

# Backend on 127.0.0.1:$(API_PORT) (8000) and the web app on :$(WEB_PORT) (5173); it proxies /api to the backend.
dev:
	$(MAKE) -j2 dev-api dev-web

dev-api:
	uv run uvicorn evidence_meter.entrypoints.api:app --host 127.0.0.1 --port $(API_PORT) --reload

dev-web:
	$(WEB) run dev

test:
	uv run pytest
	$(WEB) test

# Style, the dependency rule between contexts (tests/test_architecture.py), web lint and type check,
# and a parse of every Mermaid block without a browser (web/scripts/check-mermaid.mjs).
lint:
	uv run ruff check .
	uv run ruff format --check .
	uv run pytest tests/test_architecture.py -q
	$(WEB) run lint
	$(WEB) run typecheck
	$(WEB) run --silent mermaid:check

format:
	uv run ruff format .

# Apply pending migrations to $$EVIDENCE_METER_DB (default var/evidence-meter.sqlite3).
migrate:
	uv run python -m evidence_meter.platform.migrate

# Render every Mermaid block in tracked Markdown with mermaid-cli; a diagram that does not parse fails.
# Not part of check: Chromium cannot start inside the agent sandbox. CI runs it. `make lint` already
# parses every block (mermaid:check), so a syntax error fails there first; this target adds rendering.
# web/mermaid.config.json sets htmlLabels false, so labels are SVG text that every viewer draws; HTML
# labels (<foreignObject>) show as empty boxes in Preview, Quick Look and <img>, and the last line fails on them.
diagrams:
	@mkdir -p var/diagrams
	@set -e; for f in $$(git grep -l '```mermaid' -- '*.md'); do \
		echo "render $$f"; \
		$(WEB) exec -- mmdc --quiet -c $(CURDIR)/web/mermaid.config.json $(MMDC_FLAGS) -i "$$f" -o "var/diagrams/$$(echo $$f | tr / _)"; \
	done
	@if grep -l '<foreignObject' var/diagrams/*.svg; then echo "labels rendered as HTML: see web/mermaid.config.json"; exit 1; fi

# Browser check of the refused-value card: Playwright CLI screenshot, pixel diff against the fixed
# baseline (web/scripts/ui-check.sh). Not part of check: Chromium cannot start inside the agent sandbox.
ui-check:
	web/scripts/ui-check.sh check

# Render the design mock into the baseline once; refuses when a baseline already exists.
ui-baseline:
	web/scripts/ui-check.sh baseline

# The proving command: lint, format check, the dependency rule and all tests.
check: lint test
