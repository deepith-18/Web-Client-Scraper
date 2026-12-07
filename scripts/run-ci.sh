#!/usr/bin/env bash
# Demanex Local CI Runner (Bash)
set -e

DIR="$( cd "$( dirname "${BASH_SOURCE[0]}" )/.." && pwd )"
cd "$DIR"

if [ -x "$DIR/backend/.venv/bin/pytest" ]; then
    PYTEST_CMD="$DIR/backend/.venv/bin/pytest"
else
    PYTEST_CMD="pytest"
fi

echo "[1/3] Running Backend Pytest Suite..."
"$PYTEST_CMD" backend/tests -v

echo "[2/3] Running Frontend Type Check..."
cd "$DIR/frontend"
npm run type-check

echo "[3/3] Running Frontend Production Build..."
npm run build

echo "CI checks passed."
