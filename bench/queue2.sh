#!/bin/bash
# Очередь 2 — после queue_after_grid.sh: ComfyUI (Qwen-Image с заплаткой GGUF, LayerDiffuse Conv) → Диспетчер вживую.
while pgrep -f 'queue_after_grid.sh|run_agents.py|battery.py' >/dev/null; do sleep 60; done
echo "== очередь 2: $(date +%T)"
sed -i 's/\r$//' ~/fujion/comfy/*.py ~/fujion/comfy/*.sh ~/fujion/dispatcher/live_check.sh
bash ~/fujion/comfy/run_comfy.sh layerconv qwen
bash ~/fujion/dispatcher/live_check.sh
echo "== очередь 2 закончена $(date +%T)"
