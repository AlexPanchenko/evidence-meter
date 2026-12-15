#!/usr/bin/env bash
# Give the current git worktree its own environment: API and web ports, SQLite file, dependencies.
#   scripts/wt-env.sh             # write .env.worktree, install Python and web deps, migrate the worktree DB
#   scripts/wt-env.sh --no-web    # skip `npm ci` in web/ (a worktree that never runs `make check` or the web app)
# The main checkout keeps 8000 / 5173 and var/evidence-meter.sqlite3. `make` reads .env.worktree
# after .env, so these values win over a copied .env. The file is git-ignored (.env.*).
set -euo pipefail

root=$(git rev-parse --show-toplevel)
cd "$root"
name=$(basename "$root")
slug=$(printf '%s' "$name" | tr -c 'A-Za-z0-9\n' '-')

free() { python3 -c 'import socket,sys; s=socket.socket(); s.bind(("127.0.0.1",int(sys.argv[1])))' "$1" 2>/dev/null; }

if [ "$(git rev-parse --git-dir)" = "$(git rev-parse --git-common-dir)" ]; then
  api=8000; web=5173; db="$root/var/evidence-meter.sqlite3"   # main checkout: defaults
else
  n=$(( $(printf '%s' "$name" | cksum | cut -d' ' -f1) % 100 ))
  while :; do
    api=$((8100 + n)); web=$((5200 + n))
    if free "$api" && free "$web"; then break; fi
    n=$(( (n + 1) % 100 ))
  done
  db="$root/var/em-$slug.sqlite3"
fi

mkdir -p var
cat > .env.worktree <<EOF
API_PORT=$api
WEB_PORT=$web
EVIDENCE_METER_DB=$db
EOF
echo "worktree $name: api :$api  web :$web  db $db"

uv sync --quiet
[ "${1:-}" = "--no-web" ] || npm --prefix web ci --silent
EVIDENCE_METER_DB="$db" uv run python -m evidence_meter.platform.migrate
