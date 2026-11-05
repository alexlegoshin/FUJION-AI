#!/bin/bash
# N5: картинки / видео / голос -> D: (/mnt/models/{image,video,audio}). Ждёт окончания очереди LLM.
while pgrep -f 18_llm_download.sh >/dev/null; do sleep 60; done
models-up || exit 1; G="/mnt/e/Documents/Claude Code/_outside/wsl/hf_get.sh"; M=/mnt/models
echo "старт $(date +%H:%M)"
while read -r repo path sub; do [ -z "$repo" ] && continue; bash "$G" "$repo" "$path" "$M/$sub"; done <<'LIST'
unsloth/Qwen-Image-2.1-GGUF qwen-image-2.1-Q6_K.gguf image/qwen-image
unsloth/Qwen3-VL-8B-Instruct-GGUF Qwen3-VL-8B-Instruct-Q6_K.gguf image/qwen-image
unsloth/Qwen3-VL-8B-Instruct-GGUF mmproj-F16.gguf image/qwen-image
Comfy-Org/Qwen-Image-2.1 vae/qwen_image_2.1_vae_bf16.safetensors image/qwen-image
OnomaAIResearch/Illustrious-XL-v2.0 Illustrious-XL-v2.0.safetensors image/sdxl
LayerDiffusion/layerdiffusion-v1 layer_xl_transparent_attn.safetensors image/sdxl
LayerDiffusion/layerdiffusion-v1 vae_transparent_decoder.safetensors image/sdxl
Comfy-Org/Wan_2.1_ComfyUI_repackaged split_files/diffusion_models/wan2.1_t2v_1.3B_fp16.safetensors video/wan
Comfy-Org/Wan_2.1_ComfyUI_repackaged split_files/diffusion_models/wan2.1_vace_1.3B_fp16.safetensors video/wan
Comfy-Org/Wan_2.1_ComfyUI_repackaged split_files/text_encoders/umt5_xxl_fp8_e4m3fn_scaled.safetensors video/wan
Comfy-Org/Wan_2.1_ComfyUI_repackaged split_files/vae/wan_2.1_vae.safetensors video/wan
ggerganov/whisper.cpp ggml-large-v3-turbo-q8_0.bin audio/whisper
ZhengPeng7/BiRefNet model.safetensors image/birefnet
LIST
for v in irina denis dmitri ruslan; do for e in onnx onnx.json; do
  f=ru_RU-$v-medium.$e; mkdir -p $M/audio/piper; [ -f $M/audio/piper/$f ] || curl -fsSL -o $M/audio/piper/$f "https://huggingface.co/rhasspy/piper-voices/resolve/main/ru/ru_RU/$v/medium/$f" && echo "piper $f: $(du -h $M/audio/piper/$f | cut -f1)"
done; done
echo "конец $(date +%H:%M)"; du -sh $M/* ; df -h $M | tail -1
