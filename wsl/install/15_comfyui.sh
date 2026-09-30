#!/bin/bash
# Шаг 15 (N5): ComfyUI в ~/engines/ComfyUI со своим окружением (uv, Python 3.12) и PyTorch под TITAN X (sm_61).
# PyTorch: сборки cu128+ выкинули Pascal/Maxwell -> берём cu126 и ПРОВЕРЯЕМ sm_61 в списке архитектур.
# Ноды: ComfyUI-GGUF (Qwen-Image / Qwen3-VL в GGUF), ComfyUI-layerdiffuse (прозрачность SDXL). Модели — /mnt/models через extra_model_paths.
# Flowframes со своим PyTorch в Windows НЕ трогаем (system.md).
set -e
. /etc/profile.d/cuda.sh; export CUDA_VISIBLE_DEVICES=0 PATH=~/.local/bin:$PATH
E=~/engines/ComfyUI; UV=~/.local/bin/uv
[ -d $E ] || git clone -q https://github.com/comfyanonymous/ComfyUI.git $E
echo "ComfyUI: $(git -C $E log -1 --format='%h %cd' --date=short)"
cd $E
[ -d .venv ] || $UV venv -q --python 3.12 .venv
. .venv/bin/activate
$UV pip install -q torch torchvision torchaudio --index-url https://download.pytorch.org/whl/cu126
python - <<'PY'
import torch
print("torch", torch.__version__, "cuda", torch.version.cuda, "архитектуры", torch.cuda.get_arch_list())
# cu126 2.14 собран под sm_60 (не sm_61) — это НОРМАЛЬНО: cubin sm_6.0 исполняется на 6.x (совместимость внутри поколения).
# Проверяем реальный запуск, а не только список (30.09: fp32 6.9 / fp16 7.1 TFLOPS, conv и SDPA работают).
assert any(a in torch.cuda.get_arch_list() for a in ("sm_60", "sm_61")), "НЕТ sm_60/sm_61 — сборка не для Pascal"
print("GPU:", torch.cuda.get_device_name(0), "| тест матмул:", (torch.randn(512, 512, device="cuda") @ torch.randn(512, 512, device="cuda")).sum().item() != 0)
PY
grep -vE '^(torch|torchvision|torchaudio)\b' requirements.txt > /tmp/comfy_req.txt
$UV pip install -q -r /tmp/comfy_req.txt
for repo in city96/ComfyUI-GGUF huchenlei/ComfyUI-layerdiffuse; do
  d=custom_nodes/$(basename $repo); [ -d $d ] || git clone -q https://github.com/$repo.git $d
  [ -f $d/requirements.txt ] && $UV pip install -q -r $d/requirements.txt
  echo "нода $(basename $repo): $(git -C $d log -1 --format='%h %cd' --date=short)"
done
bash ~/fujion/comfy/patches/apply.sh   # без triton (Pascal) + совместимость layerdiffuse с ComfyUI 0.38
cat > extra_model_paths.yaml <<'Y'
# FUJION: модели лежат на диске моделей D: (/mnt/models), в ComfyUI ничего не копируем
fujion:
  base_path: /mnt/models/
  diffusion_models: |
    image/qwen-image
    video/wan
  unet: |
    image/qwen-image
  checkpoints: image/sdxl
  text_encoders: |
    image/qwen-image
    video/wan
  clip: |
    image/qwen-image
    video/wan
  vae: |
    image/qwen-image
    video/wan
  layer_model: image/sdxl
Y
$UV pip freeze > ~/fujion/comfy/requirements-lock.txt 2>/dev/null || { mkdir -p ~/fujion/comfy; $UV pip freeze > ~/fujion/comfy/requirements-lock.txt; }
du -sh $E $E/.venv
echo "готово: ComfyUI $E, запуск: cd $E && .venv/bin/python main.py --listen 127.0.0.1 --port 8188"
