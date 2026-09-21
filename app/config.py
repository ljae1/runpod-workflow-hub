from __future__ import annotations

import os
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
WORKSPACE = Path(os.getenv("WORKSPACE", "/workspace"))
COMFYUI_DIR = Path(os.getenv("COMFYUI_DIR", str(WORKSPACE / "ComfyUI")))
RUNTIME_VENV_ROOT = Path(os.getenv("RUNTIME_VENV_ROOT", "/opt/workflow-hub-venvs"))
COMFYUI_VENV = Path(os.getenv("COMFYUI_VENV", str(RUNTIME_VENV_ROOT / "comfyui")))
HUB_VENV = Path(os.getenv("HUB_VENV", str(RUNTIME_VENV_ROOT / "workflow-hub")))
JUPYTER_VENV = Path(os.getenv("JUPYTER_VENV", str(RUNTIME_VENV_ROOT / "jupyter")))
MANIFEST_DIR = REPO_ROOT / "manifests"
STATE_DIR = REPO_ROOT / "state"
RUNTIME_STATE_DIR = Path(os.getenv("RUNTIME_STATE_DIR", str(WORKSPACE / ".workflow-hub")))
COMFY_READY = RUNTIME_STATE_DIR / "comfy.ready"
JUPYTER_READY = RUNTIME_STATE_DIR / "jupyter.ready"
BASE_READY = RUNTIME_STATE_DIR / "base.ready"
BASE_STATUS = RUNTIME_STATE_DIR / "base.status"

HF_TOKEN = os.getenv("HF_TOKEN") or os.getenv("HUGGING_FACE_HUB_TOKEN")
VERIFY_HASHES = os.getenv("VERIFY_HASHES", "0").lower() in {"1", "true", "yes", "on"}

COMFY_PORT = int(os.getenv("COMFY_PORT", "8188"))
JUPYTER_PORT = int(os.getenv("JUPYTER_PORT", "8888"))
HUB_PORT = int(os.getenv("HUB_PORT", "3000"))
COMFYUI_FRONTEND_REF = os.getenv("COMFYUI_FRONTEND_REF", "1.51.10").strip() or "1.51.10"


def comfy_python() -> Path:
    candidate = COMFYUI_VENV / "bin" / "python"
    return candidate if candidate.exists() else Path(os.getenv("PYTHON", "python3"))


def hub_python() -> Path:
    candidate = HUB_VENV / "bin" / "python"
    return candidate if candidate.exists() else Path(os.getenv("PYTHON", "python3"))


def jupyter_python() -> Path:
    candidate = JUPYTER_VENV / "bin" / "python"
    return candidate if candidate.exists() else hub_python()
