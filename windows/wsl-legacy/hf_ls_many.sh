#!/bin/bash
L="/mnt/e/Documents/Claude Code/_outside/wsl/hf_ls.sh"
while read -r repo flt; do [ -z "$repo" ] && continue; echo "=== $repo"; bash "$L" "$repo" "$flt" 2>/dev/null | head -8 | cut -c1-150; done <<'LIST'
unsloth/Qwen-Image-2.1-GGUF Q6_K|Q5_K_M
unsloth/Qwen3-VL-8B-Instruct-GGUF Q6_K|Q8_0|mmproj-F16
Comfy-Org/Wan_2.1_ComfyUI_repackaged 1.3B|umt5_xxl_fp8|wan_2.1_vae|clip_vision_h
ggerganov/whisper.cpp large-v3-turbo|large-v3\.bin
ZhengPeng7/BiRefNet model.safetensors
rhasspy/piper-voices ru_RU
LIST
