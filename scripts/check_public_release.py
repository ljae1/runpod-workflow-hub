#!/usr/bin/env python3
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
IGNORE_DIRS = {'.git', '__pycache__', 'state'}
problems: list[str] = []

for manifest_path in (ROOT / 'manifests').glob('*.json'):
    try:
        data = json.loads(manifest_path.read_text(encoding='utf-8'))
    except Exception as exc:
        problems.append(f'{manifest_path.relative_to(ROOT)} is invalid JSON: {exc}')
        continue
    if 'workflow_file' in data:
        problems.append(f'{manifest_path.relative_to(ROOT)} contains workflow_file')

for path in ROOT.rglob('*.json'):
    if any(part in IGNORE_DIRS for part in path.parts):
        continue
    if path.parent.name == 'manifests' or path.suffix.lower() != '.json':
        continue
    # Notebooks are JSON too, so skip the notebook directory.
    if 'notebooks' in path.parts:
        continue
    try:
        data = json.loads(path.read_text(encoding='utf-8'))
    except Exception:
        continue
    # ComfyUI graph exports normally have top-level nodes + links.
    if isinstance(data, dict) and isinstance(data.get('nodes'), list) and isinstance(data.get('links'), list):
        problems.append(f'Possible bundled ComfyUI workflow: {path.relative_to(ROOT)}')

for dirname in ('workflows', 'private-workflows', 'private_workflows'):
    candidate = ROOT / dirname
    if candidate.exists():
        problems.append(f'Private workflow directory exists in public release: {candidate.relative_to(ROOT)}')

if problems:
    print('PUBLIC RELEASE CHECK FAILED')
    for problem in problems:
        print(' -', problem)
    sys.exit(1)

print('PUBLIC RELEASE CHECK PASSED: no bundled ComfyUI workflow JSON detected.')
