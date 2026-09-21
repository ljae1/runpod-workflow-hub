# Video Generator — V5.9.3 replacement runtime

This installer is for the newer MiniMax H3 Comfy-Attention hybrid FL2VA/Ref2VA workflow. The workflow JSON itself is intentionally not bundled.

## Automatically installed models

| Purpose | File | Destination |
|---|---|---|
| Diffusion model | `minimax_h3_hybrid_fl2va_ref2va_b25-49-int8.safetensors` | `models/diffusion_models/video/` |
| Text encoder | `qwen3vl_32b_minimax_h3_int8_convrot.safetensors` | `models/text_encoders/` |
| Video VAE | `minimax_h3_video_vae_int8_convrot.safetensors` | `models/vae/` |
| Audio VAE | `minimax_h3_audio_vae_fp32.safetensors` | `models/vae/` |
| Tiny preview VAE | `taeh3.safetensors` | `models/vae_approx/` |
| Frame interpolation | `film_net_fp16.safetensors` | `models/frame_interpolation/` |

The alternate B30 hybrid diffusion model mentioned by the workflow author is not automatically downloaded because the attached workflow is currently set to B25. This avoids an unnecessary additional ~21 GB download.

## Automatically installed custom nodes

- `PlagueKind/ComfyUI-PlagueKind-Nodes` pinned to the workflow's LoRA-loader revision
- `kijai/ComfyUI-KJNodes` pinned to the workflow's MiniMax/preview revision
- `rgthree/rgthree-comfy`
- `Comfy-Org/Nvidia_RTX_Nodes_ComfyUI`
- `Kosinkadink/ComfyUI-VideoHelperSuite`
- `seitanism/ComfyUI-H3-Motion-Context-MultiRef` pinned to the workflow revision

`ffmpeg` is also ensured at install time.

## Workflow LoRA

V5.9.3 automatically downloads the LoRA that is already enabled in the supplied workflow:

`H3/minimax_h3_fl2v_lightx2v_turbo_4step_v1.0_768p_resized_avg_rank_31_bf16.safetensors`

It is installed automatically under:

`/workspace/ComfyUI/models/loras/H3/`

Any extra/custom LoRAs are still user-supplied, including through the Hub LoRA Downloader.

## Repair / migration

Repair removes old Video Generator-only dependencies from the V5.8.x H3 stack (Spectrum, FirstBlockCache, H3-Optimizations, old RIFE pack/model, SAM/BiRefNet and the old FL2VA diffusion checkpoint) before installing the replacement runtime. Shared Krea assets are not targeted.

After restart, the Hub validates that the required custom node types and model choices are registered before showing Ready.
