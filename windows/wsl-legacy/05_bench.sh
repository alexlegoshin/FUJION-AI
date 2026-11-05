#!/bin/bash
# Шаг 5: замер OmniCoder-9B Q6_K на TITAN X
. /etc/profile.d/cuda.sh
D="$(dirname "$0")"; B=~/src/llama.cpp/build/bin; M=~/models/omnicoder-9b-q6_k.gguf
( while sleep 5; do nvidia-smi --query-gpu=memory.used,temperature.gpu,power.draw --format=csv,noheader -i 0; done ) > /tmp/gpu_mon.txt & MON=$!
$B/llama-bench -m $M -ngl 99 -fa 0,1 -p 512 -n 128 -r 2 2>&1 | grep -E '^\|' 
kill $MON
echo "VRAM max / t GPU max / мощность max: $(sort -t, -k1 -n /tmp/gpu_mon.txt | tail -1)"
echo "--- CPU-бэкенд:"; $B/llama-bench -m $M -ngl 99 -r 1 -p 16 -n 4 -v 2>&1 | grep -o 'CPU : [^|]*' | head -1
echo "--- проба ответа:"
$B/llama-cli -m $M -ngl 99 -fa on -no-cnv -n 120 --temp 0.2 -p "Write a bash one-liner that prints the 5 largest files in the current directory, then explain it in one sentence." 2>/dev/null | tail -12
bash "$D/footprint.sh" "после шага 5"
