#!/usr/bin/env bash
# Local quality gate = the CI workflow (.github/workflows/ci.yml): lint (error classes), unit tests, frontend type-check + build.
set -euo pipefail
cd "$(dirname "$0")/.."
echo "▶ lint";      uvx ruff@0.9.10 check --select F,E9,B006,B008 apps data_gen notebooks scripts tools tests gateway dashboards
echo "▶ tests";     .venv/bin/python -m pytest -q tests
echo "▶ frontend";  (cd frontend && npm ci --silent && npm run build)
echo "✔ all checks passed"
