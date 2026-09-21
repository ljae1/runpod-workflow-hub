#!/usr/bin/env bash
set -Eeuo pipefail

WORKSPACE="${WORKSPACE:-/workspace}"
VENV_ROOT="${RUNTIME_VENV_ROOT:-/opt/workflow-hub-venvs}"
HUB_VENV="${HUB_VENV:-$VENV_ROOT/workflow-hub}"
HUB_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
LOG_DIR="$WORKSPACE/workflow-hub-logs"
STATE_DIR="${RUNTIME_STATE_DIR:-$WORKSPACE/.workflow-hub}"

mkdir -p "$VENV_ROOT" "$LOG_DIR" "$STATE_DIR"

# Only port 3000 gets a temporary response while the tiny launcher installs.
# 8188/8888 are left alone so an open port always means the real service.
start_hub_placeholder() {
  local pidfile="$STATE_DIR/placeholder_3000.pid"
  if [ -f "$pidfile" ]; then
    local oldpid
    oldpid="$(cat "$pidfile" 2>/dev/null || true)"
    if [ -n "$oldpid" ] && kill -0 "$oldpid" 2>/dev/null; then
      return
    fi
  fi
  python3 "$HUB_DIR/scripts/placeholder_server.py" --port 3000 --name "Workflow Hub" >>"$LOG_DIR/placeholder_3000.log" 2>&1 &
  echo $! > "$pidfile"
}
start_hub_placeholder

if ! command -v git >/dev/null 2>&1; then
  apt-get update
  DEBIAN_FRONTEND=noninteractive apt-get install -y git ca-certificates curl
fi

if [ ! -x "$HUB_VENV/bin/python" ]; then
  python3 -m venv --system-site-packages "$HUB_VENV"
fi
"$HUB_VENV/bin/python" -m pip install --disable-pip-version-check --no-cache-dir -U pip
"$HUB_VENV/bin/python" -m pip install --disable-pip-version-check --no-cache-dir -r "$HUB_DIR/requirements-launcher.txt"

# Prepare ComfyUI/Jupyter in the background. runtime_setup.sh has its own PID lock.
nohup bash "$HUB_DIR/scripts/runtime_setup.sh" >>"$LOG_DIR/runtime-setup.log" 2>&1 &

P3000="$STATE_DIR/placeholder_3000.pid"
if [ -f "$P3000" ]; then
  PID="$(cat "$P3000" 2>/dev/null || true)"
  [ -z "$PID" ] || kill "$PID" 2>/dev/null || true
  rm -f "$P3000"
fi
for _ in $(seq 1 40); do
  if python3 - <<'PY' >/dev/null 2>&1
import socket
s=socket.socket(); s.settimeout(.1)
raise SystemExit(0 if s.connect_ex(("127.0.0.1",3000)) != 0 else 1)
PY
  then
    break
  fi
  sleep .1
done

exec "$HUB_DIR/scripts/start.sh"
