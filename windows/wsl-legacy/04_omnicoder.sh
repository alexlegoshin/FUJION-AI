#!/bin/bash
# Шаг 4: OmniCoder-9B Q6_K → ~/models (временно на C:; на этапе 2 переедет на D:). С докачкой и проверкой SHA256.
set -e
D="$(dirname "$0")"
bash "$D/footprint.sh" "до шага 4"
mkdir -p ~/models && cd ~/models
F=omnicoder-9b-q6_k.gguf; SHA=f0798688edbb25de4fe0dc7e682b2b257bf8580511eff620de71d12db1284d05
t0=$(date +%s)
curl -fL -C - --retry 5 --retry-delay 3 -s -S -o "$F" "https://huggingface.co/Tesslate/OmniCoder-9B-GGUF/resolve/main/$F"
echo "скачано за $(( $(date +%s)-t0 )) с, размер $(du -h $F | cut -f1)"
echo "$SHA  $F" | sha256sum -c -
bash "$D/footprint.sh" "после шага 4"
