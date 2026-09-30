#!/bin/bash
# Шаг 1: базовые пакеты для сборки (от root). Только необходимое.
set -e
export DEBIAN_FRONTEND=noninteractive
bash "$(dirname "$0")/footprint.sh" "до шага 1"
apt-get update -q
apt-get upgrade -y -q
apt-get install -y -q --no-install-recommends build-essential cmake ninja-build git git-lfs curl ca-certificates pkg-config libcurl4-openssl-dev python3 python3-venv python3-pip htop nvtop ccache unzip
apt-get clean
echo "gcc: $(gcc --version | head -1)"; echo "cmake: $(cmake --version | head -1)"; echo "git: $(git --version)"
bash "$(dirname "$0")/footprint.sh" "после шага 1"
