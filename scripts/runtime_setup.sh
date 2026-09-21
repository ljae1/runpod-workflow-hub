#!/usr/bin/env bash
set -Eeuo pipefail

WORKSPACE="${WORKSPACE:-/workspace}"
COMFYUI_DIR="${COMFYUI_DIR:-$WORKSPACE/ComfyUI}"
VENV_ROOT="${RUNTIME_VENV_ROOT:-/opt/workflow-hub-venvs}"
COMFYUI_VENV="${COMFYUI_VENV:-$VENV_ROOT/comfyui}"
JUPYTER_VENV="${JUPYTER_VENV:-$VENV_ROOT/jupyter}"

# V5.9 pins the ComfyUI release used by the replacement Video Generator workflow for reproducibility. The old V4
# COMFYUI_REF variable is intentionally ignored so a stale v0.31.0 setting in
# an existing RunPod template cannot silently keep V5 on the old version.
# Set COMFYUI_UPDATE_MODE=latest to follow future stable tags automatically.
COMFYUI_UPDATE_MODE="${COMFYUI_UPDATE_MODE:-pinned}"
COMFYUI_PINNED_REF="${COMFYUI_PINNED_REF:-v0.35.0}"

STATE_DIR="${RUNTIME_STATE_DIR:-$WORKSPACE/.workflow-hub}"
PID_FILE="$STATE_DIR/runtime-setup.pid"
JUPYTER_STAMP="$STATE_DIR/jupyter.env.v4"
MANAGER_STAMP="$STATE_DIR/comfy.manager.classic.v57"
MANAGER_DIR="$COMFYUI_DIR/custom_nodes/comfyui-manager"
MANAGER_CONFIG="$COMFYUI_DIR/user/__manager/config.ini"
COMFYUI_CLASSIC_MANAGER_REF="${COMFYUI_CLASSIC_MANAGER_REF:-main}"

mkdir -p "$VENV_ROOT" "$STATE_DIR" "$WORKSPACE/workflow-hub-logs"

if [ -f "$PID_FILE" ]; then
  OLD_PID="$(cat "$PID_FILE" 2>/dev/null || true)"
  if [ -n "$OLD_PID" ] && kill -0 "$OLD_PID" 2>/dev/null; then
    exit 0
  fi
fi

echo $$ > "$PID_FILE"
CURRENT_STATUS="Starting"
status() {
  CURRENT_STATUS="$1"
  printf '%s\n' "$CURRENT_STATUS" > "$STATE_DIR/base.status"
}
cleanup() {
  rc=$?
  rm -f "$PID_FILE"
  if [ "$rc" -ne 0 ]; then
    printf 'Setup failed — %s\n' "$CURRENT_STATUS" > "$STATE_DIR/base.status"
  fi
}
trap cleanup EXIT

if ! command -v git >/dev/null 2>&1; then
  status "Installing tools"
  apt-get update
  DEBIAN_FRONTEND=noninteractive apt-get install -y git ca-certificates curl
fi

# Ensure the repository exists before resolving the newest stable tag.
if [ ! -d "$COMFYUI_DIR/.git" ]; then
  rm -f "$STATE_DIR/base.ready" "$STATE_DIR/comfy.ready" "$MANAGER_STAMP"
  status "Cloning ComfyUI"
  if [ -e "$COMFYUI_DIR" ]; then
    mv "$COMFYUI_DIR" "${COMFYUI_DIR}.incomplete.$(date +%s)"
  fi
  git clone --filter=blob:none https://github.com/Comfy-Org/ComfyUI.git "$COMFYUI_DIR"
fi

status "Checking latest ComfyUI"
git -C "$COMFYUI_DIR" fetch --tags --prune

if [ "$COMFYUI_UPDATE_MODE" = "latest" ]; then
  RESOLVED_COMFY_REF="$(git -C "$COMFYUI_DIR" tag --list 'v[0-9]*' --sort=-version:refname | grep -E '^v[0-9]+\.[0-9]+\.[0-9]+$' | sed -n '1p')"
  if [ -z "$RESOLVED_COMFY_REF" ]; then
    echo "Could not resolve the latest stable ComfyUI tag." >&2
    exit 1
  fi
else
  RESOLVED_COMFY_REF="$COMFYUI_PINNED_REF"
fi

COMFY_OK=0
if [ -f "$STATE_DIR/comfy.ready" ] \
   && [ -x "$COMFYUI_VENV/bin/python" ] \
   && [ -f "$COMFYUI_DIR/main.py" ] \
   && [ -f "$STATE_DIR/comfy.ref" ] \
   && [ -f "$MANAGER_STAMP" ]; then
  if [ "$(cat "$STATE_DIR/comfy.ref" 2>/dev/null || true)" = "$RESOLVED_COMFY_REF" ]; then
    if [ -f "$MANAGER_DIR/__init__.py" ] && [ -d "$MANAGER_DIR/.git" ]; then
      COMFY_OK=1
    fi
  fi
fi

if [ "$COMFY_OK" -eq 0 ]; then
  rm -f "$STATE_DIR/base.ready" "$STATE_DIR/comfy.ready" "$MANAGER_STAMP"
  status "Installing ComfyUI $RESOLVED_COMFY_REF (local disk)"

  git -C "$COMFYUI_DIR" checkout --force "$RESOLVED_COMFY_REF"

  if [ ! -x "$COMFYUI_VENV/bin/python" ]; then
    python3 -m venv --system-site-packages "$COMFYUI_VENV"
  fi

  "$COMFYUI_VENV/bin/python" -m pip install --disable-pip-version-check --no-cache-dir -U pip
  "$COMFYUI_VENV/bin/python" -m pip install --disable-pip-version-check --no-cache-dir -r "$COMFYUI_DIR/requirements.txt"

  # V5.7 intentionally uses the official legacy/custom-node installation of
  # ComfyUI-Manager. This is the UI that exposes the classic top-bar button
  # literally labelled "Manager". The newer pip-integrated Manager is not used
  # because it presents the new Extensions/Custom Nodes Manager experience.
  status "Installing classic ComfyUI Manager"

  # Remove the pip-integrated Manager if an older V5.x run installed it into
  # this local venv. This avoids duplicate Manager backends/routes.
  "$COMFYUI_VENV/bin/python" -m pip uninstall -y comfyui-manager >/dev/null 2>&1 || true

  # Normalize any old differently-cased Manager folder before installing.
  if [ -d "$COMFYUI_DIR/custom_nodes/ComfyUI-Manager" ] && [ ! -d "$MANAGER_DIR" ]; then
    mv "$COMFYUI_DIR/custom_nodes/ComfyUI-Manager" "$MANAGER_DIR"
  fi

  if [ ! -d "$MANAGER_DIR/.git" ]; then
    rm -rf "$MANAGER_DIR"
    git clone --depth 1 https://github.com/Comfy-Org/ComfyUI-Manager.git "$MANAGER_DIR"
  else
    git -C "$MANAGER_DIR" fetch --prune origin
  fi

  if [ "$COMFYUI_CLASSIC_MANAGER_REF" = "main" ]; then
    git -C "$MANAGER_DIR" checkout --force main
    git -C "$MANAGER_DIR" reset --hard origin/main
  else
    git -C "$MANAGER_DIR" fetch --depth 1 origin "$COMFYUI_CLASSIC_MANAGER_REF" || true
    git -C "$MANAGER_DIR" checkout --force "$COMFYUI_CLASSIC_MANAGER_REF"
  fi

  if [ -f "$MANAGER_DIR/requirements.txt" ]; then
    "$COMFYUI_VENV/bin/python" -m pip install --disable-pip-version-check --no-cache-dir --upgrade-strategy only-if-needed -r "$MANAGER_DIR/requirements.txt"
  fi

  [ -f "$MANAGER_DIR/__init__.py" ] || { echo "Classic ComfyUI-Manager install is incomplete" >&2; exit 1; }

  # Create a sane default Manager policy only when the user has no existing
  # config. 'normal' permits normal registry custom-node management without
  # enabling arbitrary remote pip/git installs on this public 0.0.0.0 service.
  if [ ! -f "$MANAGER_CONFIG" ]; then
    mkdir -p "$(dirname "$MANAGER_CONFIG")"
    cat > "$MANAGER_CONFIG" <<'INI'
[default]
security_level = normal
network_mode = public
INI
  fi

  printf '%s\n' "$RESOLVED_COMFY_REF" > "$STATE_DIR/comfy.ref"
  printf '%s\n' "classic-manager-button" > "$MANAGER_STAMP"
  touch "$STATE_DIR/comfy.ready"
fi

# Model/node installs can start as soon as ComfyUI itself is prepared.
touch "$STATE_DIR/base.ready"
status "Preparing Jupyter (local disk)"

# V3 created Jupyter with --system-site-packages. V4+ uses a genuinely
# isolated environment so Python package + frontend assets match.
JUPYTER_OK=0
if [ -f "$STATE_DIR/jupyter.ready" ] && [ -f "$JUPYTER_STAMP" ] && [ -x "$JUPYTER_VENV/bin/python" ]; then
  if "$JUPYTER_VENV/bin/python" - <<'PY' >/dev/null 2>&1
import pathlib, sys
import jupyterlab
prefix = pathlib.Path(sys.prefix)
app = prefix / "share" / "jupyter" / "lab" / "static"
raise SystemExit(0 if app.is_dir() and any(app.iterdir()) else 1)
PY
  then
    JUPYTER_OK=1
  fi
fi

if [ "$JUPYTER_OK" -eq 0 ]; then
  rm -f "$STATE_DIR/jupyter.ready" "$JUPYTER_STAMP"
  rm -rf "$JUPYTER_VENV"
  python3 -m venv "$JUPYTER_VENV"
  "$JUPYTER_VENV/bin/python" -m pip install --disable-pip-version-check --no-cache-dir -U pip
  "$JUPYTER_VENV/bin/python" -m pip install --disable-pip-version-check --no-cache-dir 'jupyterlab>=4.4,<5' 'jupyter-server>=2.17,<3'
  "$JUPYTER_VENV/bin/python" - <<'PY'
import pathlib, sys
import jupyterlab
p = pathlib.Path(sys.prefix) / "share" / "jupyter" / "lab" / "static"
if not (p.is_dir() and any(p.iterdir())):
    raise SystemExit(f"JupyterLab static assets missing: {p}")
print(f"JupyterLab assets OK: {p}")
PY
  touch "$JUPYTER_STAMP" "$STATE_DIR/jupyter.ready"
fi

status "Ready"
