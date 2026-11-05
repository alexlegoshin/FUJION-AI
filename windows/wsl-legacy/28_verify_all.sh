#!/bin/bash
# Повтор после починки hf_get.sh (30.09): без цензуры + медиа + голоса Piper — всё через hf_get (размер из API + SHA, докачка).
G="/mnt/e/Documents/Claude Code/_outside/wsl/hf_get.sh"; M=/mnt/models; bad=0
echo "старт $(date +%H:%M)"
while read -r repo path sub; do [ -z "$repo" ] && continue; bash "$G" "$repo" "$path" "$M/$sub" || bad=$((bad+1)); done <<'LIST'
mradermacher/Huihui-Qwen3.6-35B-A3B-abliterated-GGUF Huihui-Qwen3.6-35B-A3B-abliterated.Q4_K_M.gguf llm
mradermacher/gemma-4-26B-A4B-it-ultra-uncensored-heretic-i1-GGUF gemma-4-26B-A4B-it-ultra-uncensored-heretic.i1-Q4_K_M.gguf llm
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
  bash "$G" rhasspy/piper-voices ru/ru_RU/$v/medium/ru_RU-$v-medium.$e $M/audio/piper || bad=$((bad+1))
done; done
echo "конец $(date +%H:%M); ошибок: $bad"; du -sh $M/*; df -h $M | tail -1
