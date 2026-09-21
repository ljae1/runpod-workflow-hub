#!/usr/bin/env python3
"""Print the exact commits currently installed under ComfyUI/custom_nodes after a known-good test."""
from __future__ import annotations
import json, os, subprocess
from pathlib import Path

comfy = Path(os.getenv("COMFYUI_DIR", "/workspace/ComfyUI"))
rows = []
for path in sorted((comfy / "custom_nodes").glob("*")):
    if not (path / ".git").exists(): continue
    try:
        sha = subprocess.check_output(["git", "-C", str(path), "rev-parse", "HEAD"], text=True).strip()
        remote = subprocess.check_output(["git", "-C", str(path), "remote", "get-url", "origin"], text=True).strip()
        rows.append({"folder": path.name, "repo": remote, "revision": sha})
    except Exception:
        pass
print(json.dumps(rows, indent=2))
