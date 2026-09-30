#!/bin/bash
# Шаг 11: OmniCoder-9B Q6_K + Q4_K_M -> /mnt/models/llm (D:). Докачка до размера + SHA256 из API HF (tools/hf_get.sh).
models-up || exit 1; G=~/fujion/tools/hf_get.sh; L=/mnt/models/llm
bash $G Tesslate/OmniCoder-9B-GGUF omnicoder-9b-q6_k.gguf   $L
bash $G Tesslate/OmniCoder-9B-GGUF omnicoder-9b-q4_k_m.gguf $L
df -h /mnt/models | tail -1
