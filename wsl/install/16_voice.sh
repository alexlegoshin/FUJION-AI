#!/bin/bash
# Шаг 16 (N5): голос. whisper.cpp под TITAN (sm_61) -> ~/engines/whisper.cpp; Piper (TTS, CPU) -> ~/engines/piper (uv).
# Модели: /mnt/models/audio/whisper/ggml-large-v3-turbo-q8_0.bin, /mnt/models/audio/piper/ru_RU-*-medium.onnx (шаг 14).
set -e
. /etc/profile.d/cuda.sh; export CUDA_VISIBLE_DEVICES=0 PATH=~/.local/bin:$PATH
W=~/engines/whisper.cpp
[ -d $W ] || git clone -q https://github.com/ggml-org/whisper.cpp.git $W
cd $W && echo "whisper.cpp: $(git log -1 --format='%h %cd' --date=short)"
cmake -B build -G Ninja -DCMAKE_BUILD_TYPE=Release -DGGML_CUDA=ON -DCMAKE_CUDA_ARCHITECTURES=61 -DGGML_NATIVE=ON 2>&1 | grep -E 'CUDA|Error' | head -5
t0=$(date +%s); cmake --build build -j 6 --target whisper-cli 2>&1 | grep -E 'error' | tail -5
echo "сборка whisper: $(( ($(date +%s)-t0)/60 )) мин"; ls -la build/bin/whisper-cli
P=~/engines/piper
mkdir -p $P && cd $P
[ -d .venv ] || ~/.local/bin/uv venv -q --python 3.12 .venv
~/.local/bin/uv pip install -q --python .venv/bin/python piper-tts
.venv/bin/python -c "import piper; print('piper-tts', getattr(piper, '__version__', 'ok'))"
