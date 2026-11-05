#!/bin/bash
# Шаг 3: llama.cpp под TITAN X (CUDA sm_61) + CPU FX-8320 (AVX/FMA, без AVX2). От пользователя phoenix.
set -e
. /etc/profile.d/cuda.sh
D="$(dirname "$0")"
bash "$D/footprint.sh" "до шага 3"
mkdir -p ~/src && cd ~/src
[ -d llama.cpp ] || git clone --depth 1 https://github.com/ggml-org/llama.cpp.git
cd llama.cpp && echo "llama.cpp коммит: $(git log -1 --format='%h %cd' --date=short)"
cmake -B build -G Ninja -DCMAKE_BUILD_TYPE=Release -DGGML_CUDA=ON -DCMAKE_CUDA_ARCHITECTURES=61 -DGGML_NATIVE=ON -DLLAMA_CURL=ON -DGGML_CCACHE=ON 2>&1 | grep -E 'CUDA|AVX|FMA|F16C|native|Found|Error|error' | head -20
t0=$(date +%s)
( while sleep 30; do free -g | awk '/Mem:/{printf "  [сборка] RAM занято %s ГБ из %s\n",$3,$2}'; done ) & MON=$!
cmake --build build -j 6 2>&1 | grep -E 'error|Error|warning: .*deprecated|Linking' | tail -15
kill $MON 2>/dev/null
echo "сборка: $(( ($(date +%s)-t0)/60 )) мин"
ls -la build/bin/llama-server build/bin/llama-cli build/bin/llama-bench 2>&1 | awk '{print $5, $9}'
./build/bin/llama-cli --version 2>&1 | tail -3
./build/bin/llama-bench --list-devices 2>&1 | tail -4
du -sh ~/src/llama.cpp
bash "$D/footprint.sh" "после шага 3"
