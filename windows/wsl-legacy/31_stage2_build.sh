#!/bin/bash
# Этап 2а: пересборка llama.cpp в ~/engines (RUNPATH был прошит на ~/src/llama.cpp). Тот же коммит 2145525, те же флаги.
# Старая сборка — в архив. Запуск службой (systemd-run), лог ~/workspaces/scratch/llamacpp_rebuild.log
set -e
. /etc/profile.d/cuda.sh
A=~/archive/2026-09-30; E=~/engines/llama.cpp
pgrep -f 'llama-(server|swap)' && { echo "llama работает — стоп"; exit 1; }
echo "старт $(date +%H:%M), коммит $(git -C $E rev-parse --short HEAD)"
[ -d $E/build ] && mv $E/build $A/llama.cpp-build-src-path
cd $E
cmake -B build -G Ninja -DCMAKE_BUILD_TYPE=Release -DGGML_CUDA=ON -DCMAKE_CUDA_ARCHITECTURES=61 -DGGML_NATIVE=ON -DLLAMA_CURL=ON -DGGML_CCACHE=ON 2>&1 | grep -E 'CUDA|AVX|FMA|native|Error|error' | head -12
t0=$(date +%s)
cmake --build build -j 6 2>&1 | grep -E 'error|Error' | tail -15
echo "сборка: $(( ($(date +%s)-t0)/60 )) мин"
readelf -d build/bin/llama-server | grep -i runpath
./build/bin/llama-server --version 2>&1 | tail -2
./build/bin/llama-bench --list-devices 2>&1 | tail -3
echo "конец $(date +%H:%M)"
