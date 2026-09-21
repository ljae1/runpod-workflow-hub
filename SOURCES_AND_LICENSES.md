# Asset sources and licensing notes

The installer downloads model files from upstream repositories at install time. It does not bundle model weights or any ComfyUI workflow graph in this GitHub project.

## Krea 2 setup

| Asset | Source |
|---|---|
| Krea 2 Turbo FP8, Qwen3-VL encoder, Qwen image VAE | `Comfy-Org/Krea-2` |
| WAN 2.1 VAE | `Comfy-Org/Wan_2.1_ComfyUI_repackaged` |
| Lustify SDXL ggwp V7 | `boopyfloopy/lustifyXL_v7` |
| SAM ViT-B | `scenario-labs/sam_vit` |
| Face / hand / eyes / person / CockAndBall YOLO models | `ashllay/YOLO_Models` |
| Nipple detector | `Charliston/adetailer` |
| PussyV2 detector | `Dhivimhotep/adetailer` |
| NMKD Superscale | `SDExplains/Upscaler` |
| User bulk LoRAs | `ljaee/kreafingeer` excluding `video/*` |
| DMD2 4-step LoRA | `tianweiy/DMD2` |
| Detailed Nipples XL | `JuDrus/Lora_other` dataset |
| Pussy Lily v5 XL | `Chaewon1/SDXL` |
| RealSkin XXL | `ench100/bodyandface` pinned historical revision |
| Realism Engine Krea2 v2 | `RazzzHF/realism_engine_krea2` |
| Krea2 TextFusion Refusal Reduction | `Quiho/Krea2_TextFusion_Refusal-Reduction_LoRA_v1.0_lora` |
| MysticXXX / filter bypass | `Kutches/Kr3a` |

`feet.pt` is optional and is fetched from `ljaee/kreafingeer/feet.pt` when present.

## Video Generator V5.9 replacement

| Purpose | File | Source |
|---|---|---|
| Hybrid diffusion model | `minimax_h3_hybrid_fl2va_ref2va_b25-49-int8.safetensors` | `smhfacct/Minimax-H3-fl2va-ref2va-hybrid-models` |
| Text encoder | `qwen3vl_32b_minimax_h3_int8_convrot.safetensors` | `Comfy-Org/MiniMax-H3` |
| Video VAE | `minimax_h3_video_vae_int8_convrot.safetensors` | `Kijai/MiniMax-H3-experimental` |
| Audio VAE | `minimax_h3_audio_vae_fp32.safetensors` | `Comfy-Org/MiniMax-H3` |
| Tiny preview VAE | `taeh3.safetensors` | `Kijai/MiniMax-H3-TAE` |
| FILM interpolation | `film_net_fp16.safetensors` | `Comfy-Org/frame_interpolation` |
| Required workflow LoRA | `minimax_h3_fl2v_lightx2v_turbo_4step_v1.0_768p_resized_avg_rank_31_bf16.safetensors` | `Kijai/MiniMax-H3_comfy` |

Required custom nodes are cloned at install time from:

- `PlagueKind/ComfyUI-PlagueKind-Nodes`
- `kijai/ComfyUI-KJNodes`
- `rgthree/rgthree-comfy`
- `Comfy-Org/Nvidia_RTX_Nodes_ComfyUI`
- `Kosinkadink/ComfyUI-VideoHelperSuite`
- `seitanism/ComfyUI-H3-Motion-Context-MultiRef`

The Video Generator installer downloads the exact LightX2V Turbo 4-step 768p LoRA already enabled by the supplied workflow from `Kijai/MiniMax-H3_comfy`, pinned to the workflow-compatible file revision. Additional/custom LoRAs are user-supplied.

## Important

Review every upstream model, LoRA, custom-node and checkpoint license before commercial distribution or use. This project does not grant additional rights to upstream assets. In particular, MiniMax H3 uses its community license, the hybrid model repository declares its own upstream licensing metadata, NVIDIA VFX uses NVIDIA proprietary licensing, H3 Motion Context MultiRef is GPL-3.0, and Krea/DMD2 have their own terms.
