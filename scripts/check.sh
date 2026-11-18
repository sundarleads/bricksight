#!/usr/bin/env bash
# Run all code checks: lint, security, dependency audit, unit tests and front-end checks.
# Run from any folder after the set-up in the README: ./scripts/check.sh
set -euo pipefail
cd "$(dirname "$0")/.."
PY=.venv/bin/python

echo "1. Python lint and naming (ruff)"
"$PY" -m ruff check app tests scripts
"$PY" -m ruff format --check app tests scripts/deploy.py

echo "2. Python security scan (bandit)"
"$PY" -m bandit -q -c bandit.yaml -r app scripts

echo "3. Python dependency audit (pip-audit)"
"$PY" -m pip_audit -r requirements-app.lock --no-deps --disable-pip

echo "4. Unit tests (pytest)"
"$PY" -m pytest tests/unit -q

echo "5. Front end: lint, types and dependency audit"
cd frontend
npm run lint
npx tsc --noEmit -p .
npm audit --omit=dev

cd ..
echo "6. The app starts with no network (Linux with unshare and Python 3.11 only)"
if [ "$(uname)" = Linux ] && command -v unshare >/dev/null && command -v python3.11 >/dev/null && [ -f app/vendor/MANIFEST.json ]; then
  ./scripts/check_offline.sh
else
  echo "  Skipped on this machine. The deploy script checks app/vendor."
fi

echo "All checks passed."
