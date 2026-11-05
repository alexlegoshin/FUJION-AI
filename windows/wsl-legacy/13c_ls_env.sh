#!/bin/bash
cat /etc/profile.d/cuda.sh
echo "--- без окружения:"; env -i /home/phoenix/src/llama.cpp/build/bin/llama-server --version 2>&1 | head -2
. /etc/profile.d/cuda.sh
mkdir -p /etc/systemd/system/llama-swap.service.d
cat > /etc/systemd/system/llama-swap.service.d/cuda.conf <<C
[Service]
Environment=PATH=$PATH
Environment=LD_LIBRARY_PATH=$LD_LIBRARY_PATH
Environment=CUDA_VISIBLE_DEVICES=$CUDA_VISIBLE_DEVICES
C
cat /etc/systemd/system/llama-swap.service.d/cuda.conf; systemctl daemon-reload
