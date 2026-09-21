#!/usr/bin/env bash
set -e
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
export WORKSPACE="${WORKSPACE:-/tmp/workflow-hub-dev}"
export COMFYUI_DIR="${COMFYUI_DIR:-$WORKSPACE/ComfyUI}"
python3 -m uvicorn app.main:app --app-dir "$ROOT" --host 127.0.0.1 --port 3000
