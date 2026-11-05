#!/bin/bash
# 02.10: добивка очереди медиа после перезагрузки: проверка Pony и энкодера Qwen, потом тест Qwen-Image
exec > /tmp/media_jobs2.log 2>&1
. /etc/profile.d/cuda.sh; export PATH=~/.local/bin:/usr/lib/wsl/lib:$PATH
echo "$(date +%T) Pony: проверка/докачка"
bash ~/fujion/tools/civitai_get.sh 290640 228616 67AB2FD8EC439A89B3FEDB15CC65F54336AF163C7EB5E4F2ACC98F090A29B0B3 /mnt/models/image/sdxl/ponyDiffusionV6XL.safetensors
echo "$(date +%T) энкодер Qwen: проверка"
bash ~/fujion/tools/hf_get.sh Comfy-Org/Qwen-Image-2.1 text_encoders/qwen3vl_8b_int8_convrot.safetensors /mnt/models/image/qwen-image
echo "$(date +%T) тест Qwen-Image"
bash ~/fujion/comfy/run_comfy.sh qwen
echo "$(date +%T) ГОТОВО"