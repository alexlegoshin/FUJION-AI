#!/bin/bash
# Докачка монстра (части 2 и 3 оборвались 30.09) + сверка всех трёх частей. Лог — ~/fujion/bench/results/../ нет: ~/workspaces/scratch/monster_resume.log
G="/mnt/e/Documents/Claude Code/_outside/wsl/hf_get.sh"; M=~/models-c/qwen3.5-122b-a10b-q4_k_m; R=unsloth/Qwen3.5-122B-A10B-GGUF
echo "старт $(date +%H:%M)"
for i in 1 2 3; do bash "$G" $R Q4_K_M/Qwen3.5-122B-A10B-Q4_K_M-0000$i-of-00003.gguf $M; done
echo "конец $(date +%H:%M); C: внутри WSL свободно $(df -h / | awk 'NR==2{print $4}')"
