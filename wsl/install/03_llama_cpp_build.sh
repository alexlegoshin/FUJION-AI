#!/bin/bash
# Шаг 3: llama.cpp под TITAN X (CUDA sm_61) + CPU FX-8320 (AVX/FMA, без AVX2) -> ~/engines/llama.cpp. От пользователя phoenix.
# Коммит закреплён (на нём сняты все паспорта стенда); обновлять осознанно: LLAMA_COMMIT=<hash> bash 03_llama_cpp_build.sh
# Сборка ~19 мин при -j6, RAM ≤ 3 ГБ. RUNPATH прошивается абсолютным — папку после сборки не переносить (иначе пересобрать).
set -e
. /etc/profile.d/cuda.sh
T=~/fujion/tools; C=${LLAMA_COMMIT:-2145525}; E=~/engines/llama.cpp
bash $T/footprint.sh "до шага 3"
mkdir -p ~/engines
[ -d $E ] || git clone https://github.com/ggml-org/llama.cpp.git $E
cd $E && git checkout -q $C && echo "llama.cpp коммит: $(git log -1 --format='%h %cd' --date=short)"
cmake -B build -G Ninja -DCMAKE_BUILD_TYPE=Release -DGGML_CUDA=ON -DCMAKE_CUDA_ARCHITECTURES=61 -DGGML_NATIVE=ON -DLLAMA_CURL=ON -DGGML_CCACHE=ON 2>&1 | grep -E 'CUDA|AVX|FMA|F16C|native|Found|Error|error' | head -20
t0=$(date +%s)
( while sleep 30; do free -g | awk '/Mem:/{printf "  [сборка] RAM занято %s ГБ из %s\n",$3,$2}'; done ) & MON=$!
cmake --build build -j 6 2>&1 | grep -E 'error|Error|Linking' | tail -15
kill $MON 2>/dev/null
echo "сборка: $(( ($(date +%s)-t0)/60 )) мин"
readelf -d build/bin/llama-server | grep -i runpath
./build/bin/llama-server --version 2>&1 | tail -2
./build/bin/llama-bench --list-devices 2>&1 | tail -4
bash $T/footprint.sh "после шага 3"
