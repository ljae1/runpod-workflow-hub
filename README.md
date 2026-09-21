# RunPod Workflow Hub V5.9.4

Public RunPod runtime installer with:

- **Krea 2** one-click setup
- **Video Generator** one-click setup for the replacement MiniMax H3 Comfy-Attention workflow runtime
- GPU guidance per setup
- strict **one install at a time** locking
- ComfyUI on port 8188
- JupyterLab on port 8888
- Workflow Hub on port 3000
- Hugging Face LoRA Downloader
- classic ComfyUI-Manager `Manager` button
- no bundled ComfyUI workflow graph

## V5.9.4 — Video Generator runtime

The previous H3 motion-transfer runtime from V5.8.x has been removed from the Video Generator manifest. The card now installs the dependencies for the newer Comfy-Attention hybrid FL2VA/Ref2VA workflow.

Required models and workflow LoRA installed automatically:

- `video/minimax_h3_hybrid_fl2va_ref2va_b25-49-int8.safetensors`
- `qwen3vl_32b_minimax_h3_int8_convrot.safetensors`
- `minimax_h3_video_vae_int8_convrot.safetensors`
- `minimax_h3_audio_vae_fp32.safetensors`
- `vae_approx/taeh3.safetensors`
- `frame_interpolation/film_net_fp16.safetensors`
- `H3/minimax_h3_fl2v_lightx2v_turbo_4step_v1.0_768p_resized_avg_rank_31_bf16.safetensors`

Required custom-node packs installed automatically:

- PlagueKind Nodes
- KJNodes
- rgthree-comfy
- NVIDIA RTX Nodes
- VideoHelperSuite
- H3 Motion Context MultiRef

The LoRA already enabled by the supplied workflow is downloaded automatically:

`H3/minimax_h3_fl2v_lightx2v_turbo_4step_v1.0_768p_resized_avg_rank_31_bf16.safetensors`

It is installed at:

`/workspace/ComfyUI/models/loras/H3/minimax_h3_fl2v_lightx2v_turbo_4step_v1.0_768p_resized_avg_rank_31_bf16.safetensors`

Any extra/custom LoRAs are still user-supplied using the Hub LoRA Downloader or another transfer method.

## Runtime validation

V5.9.4 does more than download files. After installing the Video Generator it restarts ComfyUI and checks `/object_info` for the custom node types and loader choices used by the workflow. The install only reports Ready when those checks pass.

V5.9.4 also removes the superseded Spectrum / H3-Optimizations / FirstBlockCache runtime pieces from the old Video Generator setup on Repair, so the old H3 patch stack is not left active on a migrated Pod.

## Base runtime

- ComfyUI core: `v0.35.0`
- Frontend: `1.51.10`
- Classic ComfyUI-Manager under `custom_nodes/comfyui-manager`
- Runtime Python environments on local container storage at `/opt/workflow-hub-venvs`
- Models and custom nodes under `/workspace/ComfyUI`

## Krea 2

The Krea manifest is unchanged from V5.8.4.
