#!/bin/bash
# Шаг 12 (N1): генералист Qwen3.6-35B-A3B UD-Q4_K_M + mmproj-F16 (зрение) -> /mnt/models/llm (D:). tools/hf_get.sh.
models-up || exit 1; G=~/fujion/tools/hf_get.sh; L=/mnt/models/llm; R=unsloth/Qwen3.6-35B-A3B-GGUF
bash $G $R Qwen3.6-35B-A3B-UD-Q4_K_M.gguf $L qwen3.6-35b-a3b-ud-q4_k_m.gguf
bash $G $R mmproj-F16.gguf                $L qwen3.6-35b-a3b-mmproj-f16.gguf
df -h /mnt/models | tail -1
