#!/bin/bash
# Проверка (и докачка при нужде) моделей без цензуры после очереди 1 — через hf_get.sh (размер из API + SHA).
G="/mnt/e/Documents/Claude Code/_outside/wsl/hf_get.sh"; L=/mnt/models/llm
echo "старт $(date +%H:%M)"
bash "$G" mradermacher/Huihui-Qwen3.6-35B-A3B-abliterated-GGUF Huihui-Qwen3.6-35B-A3B-abliterated.Q4_K_M.gguf $L
bash "$G" mradermacher/gemma-4-26B-A4B-it-ultra-uncensored-heretic-i1-GGUF gemma-4-26B-A4B-it-ultra-uncensored-heretic.i1-Q4_K_M.gguf $L
echo "конец $(date +%H:%M)"
