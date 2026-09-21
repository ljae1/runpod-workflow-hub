# Video Generator V5.9.3 dependency audit

This audit was generated from the replacement MiniMax H3 Comfy-Attention workflow supplied for V5.9.3. The workflow JSON itself is intentionally excluded from the public package.

## Recorded workflow runtime

- ComfyUI core recorded by workflow: `0.35.0`
- Frontend recorded by workflow: `1.51.10`
- Primary selected diffusion checkpoint: `video/minimax_h3_hybrid_fl2va_ref2va_b25-49-int8.safetensors`
- Selected text encoder: `qwen3vl_32b_minimax_h3_int8_convrot.safetensors`
- Selected video VAE: `minimax_h3_video_vae_int8_convrot.safetensors`
- Selected audio VAE: `minimax_h3_audio_vae_fp32.safetensors`
- Selected tiny preview VAE: `taeh3.safetensors`
- Selected frame-interpolation model: `film_net_fp16.safetensors`

## Required custom-node families found / declared

- PlagueKind Nodes — resize, bundles and MiniMax-aware LoRA loader
- KJNodes — MiniMax chunking, torch settings, preview override and sharpening
- rgthree-comfy — Fast Groups Bypasser
- NVIDIA RTX Nodes — RTX Video Super Resolution
- H3 Motion Context MultiRef — MiniMax H3 song/masked AV context
- VideoHelperSuite — explicitly listed by the workflow author as a requirement

## Intentionally excluded

The internal defaults inside the reusable loader subgraph still contain LTX placeholder/default filenames. They are overridden by the elevated main-workflow inputs and are not active dependencies, so V5.9.3 does not waste disk space downloading them.

The workflow note also lists a B30 hybrid checkpoint as an alternative. The actual selected checkpoint is B25, so only B25 is installed.

## LoRAs

The workflow contains one enabled LoRA reference:

`H3/minimax_h3_fl2v_lightx2v_turbo_4step_v1.0_768p_resized_avg_rank_31_bf16.safetensors`

V5.9.3 installs this exact file automatically under `models/loras/H3/` with SHA256 verification; the required `LTX_lora_loader` node itself is also validated after ComfyUI restarts. No other workflow LoRA references were found. Additional/custom LoRAs remain user-supplied.

## Post-install validation

After installation V5.9.3 restarts ComfyUI and checks `/object_info` for the required custom/core nodes and the selected model filenames. The setup does not report Ready if those registrations are missing.

This static/source audit can validate dependencies, paths, hashes, repository pins and ComfyUI registration. It cannot substitute for an actual end-to-end GPU render on RunPod; the first production test should still queue one short generation on the intended GPU.
