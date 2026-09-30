#!/bin/bash
# Запуск тестов ComfyUI: run_comfy.sh <тесты: sdxl layer qwen wan>. llama-swap на время стоп (VRAM), потом старт.
. /etc/profile.d/cuda.sh; export CUDA_VISIBLE_DEVICES=0
models-up >/dev/null || exit 1
F=~/fujion/comfy; E=~/engines/ComfyUI
sudo -n systemctl stop llama-swap; sleep 3
cd $E && .venv/bin/python main.py --listen 127.0.0.1 --port 8188 --disable-auto-launch > /tmp/comfy.log 2>&1 & CP=$!
for i in $(seq 180); do curl -sf 127.0.0.1:8188/system_stats >/dev/null && break; kill -0 $CP 2>/dev/null || { echo "ComfyUI упал"; tail -30 /tmp/comfy.log; exit 1; }; sleep 2; done
grep -a 'FUJION' /tmp/comfy.log
$E/.venv/bin/python $F/comfy_tests.py "$@"
kill $CP; wait $CP 2>/dev/null
sudo -n systemctl start llama-swap
