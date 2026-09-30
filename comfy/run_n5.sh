#!/bin/bash
# N5: все тесты картинок/видео/голоса. VRAM нужна целиком -> llama-swap стоп на время (потом снова старт).
. /etc/profile.d/cuda.sh; export CUDA_VISIBLE_DEVICES=0
models-up >/dev/null || exit 1
F=~/fujion/comfy; E=~/engines/ComfyUI
sed -i 's/\r$//' $F/*.py $F/*.sh
sudo -n systemctl stop llama-swap; sleep 3
cd $E && .venv/bin/python main.py --listen 127.0.0.1 --port 8188 --disable-auto-launch > /tmp/comfy.log 2>&1 & CP=$!
for i in $(seq 180); do curl -sf 127.0.0.1:8188/system_stats >/dev/null && break; kill -0 $CP 2>/dev/null || { echo "ComfyUI упал"; tail -30 /tmp/comfy.log; exit 1; }; sleep 2; done
curl -s 127.0.0.1:8188/system_stats | python3 -c "import json,sys; s=json.load(sys.stdin); print('ComfyUI', s['system'].get('comfyui_version'), '| torch', s['system'].get('pytorch_version'), '|', [d['name'][:40]+' '+str(d['vram_total']//2**20)+' МиБ' for d in s['devices']])"
grep -iE 'vram state|set vram|dtype|pascal|fp16|fp32' /tmp/comfy.log | head -5
$E/.venv/bin/python $F/comfy_tests.py "$@"
kill $CP; wait $CP 2>/dev/null
IMG=$(ls -t /mnt/f/Pictures/FUJION-tests/fujion_sdxl_*.png 2>/dev/null | head -1)
[ -n "$IMG" ] && $E/.venv/bin/python $F/birefnet_cut.py "$IMG" /mnt/f/Pictures/FUJION-tests/birefnet_cut.png 2>&1 | grep -vE 'Warning|warn' | tail -2
bash $F/voice_test.sh
sudo -n systemctl start llama-swap
