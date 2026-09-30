#!/bin/bash
# Шаг 2: CUDA 12.9 — минимум для сборки llama.cpp (nvcc + cudart + cuBLAS). Драйвер НЕ ставится — он от Windows.
set -e
export DEBIAN_FRONTEND=noninteractive
D="$(dirname "$0")"
bash "$D/footprint.sh" "до шага 2"
cd /tmp
curl -fsSLO https://developer.download.nvidia.com/compute/cuda/repos/wsl-ubuntu/x86_64/cuda-keyring_1.1-1_all.deb
dpkg -i cuda-keyring_1.1-1_all.deb
apt-get update -q
echo "--- доступные версии nvcc:"; apt-cache search --names-only '^cuda-nvcc-12-[0-9]+$' | sort
apt-get install -y -q --no-install-recommends cuda-nvcc-12-9 cuda-cudart-dev-12-9 libcublas-dev-12-9 cuda-driver-dev-12-9 cuda-nvml-dev-12-9
apt-get clean
cat > /etc/profile.d/cuda.sh <<'P'
export PATH=/usr/local/cuda-12.9/bin:$PATH
export LD_LIBRARY_PATH=/usr/local/cuda-12.9/lib64:/usr/lib/wsl/lib${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}
export CUDA_VISIBLE_DEVICES=0   # только TITAN X (sm_61); GTX 960 — для экрана
P
. /etc/profile.d/cuda.sh
echo "nvcc: $(nvcc --version | tail -2 | head -1)"
echo "--- nvcc умеет sm_61:"; nvcc --list-gpu-arch | tr '\n' ' ' | grep -o 'compute_61' || echo 'НЕТ sm_61!'
echo; du -sh /usr/local/cuda-12.9
bash "$D/footprint.sh" "после шага 2"
