# LoRA Downloader — Client Instructions

Use **LoRA Downloader** to add a LoRA from Hugging Face directly into ComfyUI's LoRA folder.

## Download one LoRA

1. Open **LoRA Downloader**.
2. In **Repository**, enter the Hugging Face repository as `username/repository`.
   - Example: `ljaee/kreafingeer`
3. In **Filename**, enter the exact `.safetensors` file you want.
   - Example: `FINGERING-KREA2.safetensors`
4. Press **Download**.

The file is saved to:

`/workspace/ComfyUI/models/loras/`

## Download all LoRAs from a repository

Enter the repository and leave **Filename** blank. The downloader will fetch the `.safetensors` files from that repository into ComfyUI's LoRA folder.

## Advanced

You normally do not need to change these settings.

- **Revision: `main`** — downloads from the repository's normal/default branch.
- **Repository type: `Model`** — use this for normal Hugging Face model/LoRA repositories.
- Choose **Dataset** only if the files are stored in a Hugging Face dataset repository.
