#!/usr/bin/env bash
set -Eeuo pipefail
WORKSPACE="${WORKSPACE:-/workspace}"
VENV_ROOT="${RUNTIME_VENV_ROOT:-/opt/workflow-hub-venvs}"
HUB_VENV="${HUB_VENV:-$VENV_ROOT/workflow-hub}"
HUB_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
export PYTHONPATH="$HUB_DIR${PYTHONPATH:+:$PYTHONPATH}"
cd "$HUB_DIR"
exec "$HUB_VENV/bin/python" -m uvicorn app.main:app --host 0.0.0.0 --port "${HUB_PORT:-3000}" --workers 1
