#!/bin/bash
# Шаг 13 (N2/N3): монстр Qwen3.5-122B-A10B Q4_K_M (3 части, 76.5 ГБ) -> ~/models-nvme/llm (C:, NVMe — читается с диска потоком);
# без цензуры (Huihui abliterated, gemma-4 heretic) -> /mnt/models/llm (D:). tools/hf_get.sh.
models-up || exit 1; G=~/fujion/tools/hf_get.sh; L=/mnt/models/llm
M=~/models-nvme/llm/qwen3.5-122b-a10b-q4_k_m; R=unsloth/Qwen3.5-122B-A10B-GGUF
for i in 1 2 3; do bash $G $R Q4_K_M/Qwen3.5-122B-A10B-Q4_K_M-0000$i-of-00003.gguf $M; done
bash $G mradermacher/Huihui-Qwen3.6-35B-A3B-abliterated-GGUF Huihui-Qwen3.6-35B-A3B-abliterated.Q4_K_M.gguf $L
bash $G mradermacher/gemma-4-26B-A4B-it-ultra-uncensored-heretic-i1-GGUF gemma-4-26B-A4B-it-ultra-uncensored-heretic.i1-Q4_K_M.gguf $L
df -h / /mnt/models | tail -2
