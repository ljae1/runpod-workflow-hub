# RunPod Template — V5.9

Use these settings:

- Container image: `runpod/pytorch:1.0.2-cu1281-torch280-ubuntu2404`
- Container disk: `30 GB`
- Volume disk: `100 GB` minimum; more is recommended if keeping multiple large model sets on the same persistent volume
- Volume mount path: `/workspace`
- HTTP ports: `3000,8188,8888`
- TCP ports: leave blank
- Environment: `COMFYUI_UPDATE_MODE=pinned`
- Environment: `COMFYUI_PINNED_REF=v0.35.0`
- Environment: `COMFYUI_FRONTEND_REF=1.51.10`
- Optional environment: `HF_TOKEN=...`
- Optional Manager pin: `COMFYUI_CLASSIC_MANAGER_REF=main`
- Runtime Python environments: `/opt/workflow-hub-venvs`
- Container start command: keep the existing V5.1+ one-click start command

Ports:

- `3000` — Workflow Hub
- `8188` — ComfyUI + classic ComfyUI-Manager button
- `8888` — JupyterLab

## GPU selection

- **Krea 2:** keep the existing card guidance.
- **Video Generator:** 24 GB suggested minimum / 48 GB recommended. L40S or RTX 6000 Ada are the preferred 48 GB targets. RTX 5090 / RTX 4090 are lower-headroom alternatives.

The Video Generator source workflow was saved with ComfyUI core `0.35.0` and frontend `1.51.10`, so V5.9 pins those versions rather than chasing the newest daily frontend. The workflow contains an NVIDIA RTX VSR node, but it is bypassed by default. V5.9.2 treats RTX VSR as optional: unsupported RunPod host drivers no longer block the core Video Generator install.
