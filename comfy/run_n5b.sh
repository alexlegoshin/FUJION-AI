#!/bin/bash
# N5 повтор после заплаток: LayerDiffuse + Qwen-Image + BiRefNet (timm, kornia).
. /etc/profile.d/cuda.sh; export CUDA_VISIBLE_DEVICES=0
models-up >/dev/null || exit 1
F=~/fujion/comfy; E=~/engines/ComfyUI
~/.local/bin/uv pip install -q --python $E/.venv/bin/python timm kornia einops scikit-image && echo "timm/kornia поставлены"
sudo -n systemctl stop llama-swap; sleep 3
cd $E && .venv/bin/python main.py --listen 127.0.0.1 --port 8188 --disable-auto-launch > /tmp/comfy.log 2>&1 & CP=$!
for i in $(seq 180); do curl -sf 127.0.0.1:8188/system_stats >/dev/null && break; kill -0 $CP 2>/dev/null || { echo "ComfyUI упал"; tail -30 /tmp/comfy.log; exit 1; }; sleep 2; done
$E/.venv/bin/python $F/comfy_tests.py layer qwen
kill $CP; wait $CP 2>/dev/null
IMG=$(ls -t /mnt/f/Pictures/FUJION-tests/fujion_sdxl_*.png | head -1)
$E/.venv/bin/python $F/birefnet_cut.py "$IMG" /mnt/f/Pictures/FUJION-tests/birefnet_cut.png 2>&1 | grep -vE 'Warning|warn' | tail -3
sudo -n systemctl start llama-swap
