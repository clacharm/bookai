#!/usr/bin/env bash
#
# Pipeline de validation LOCAL — miroir exact de .gitlab-ci.yml (stages
# lint + test). À lancer avant chaque push : si ce script passe, la CI passe.
#
#   ./scripts/ci.sh
#
set -euo pipefail
cd "$(dirname "$0")/.."

step() { printf '\n\033[1;34m▶ %s\033[0m\n' "$1"; }

# --- stage: lint (identique à .gitlab-ci.yml) ------------------------------
step "ruff check ."
uv run ruff check .

step "ruff format --check ."
uv run ruff format --check .

step "mypy src/"
uv run mypy src/

# --- stage: test (identique à .gitlab-ci.yml) ------------------------------
step "pytest -m 'not slow'"
uv run pytest -m "not slow"

# --- frontend (hors CI GitLab, mais validé avant push) ---------------------
if [ -d frontend ]; then
  step "frontend : tsc + eslint + build"
  (cd frontend && npx tsc -b --noEmit && npx eslint . && npm run build)
fi

printf '\n\033[1;32m✅ Pipeline local OK — sûr de pousser.\033[0m\n'
