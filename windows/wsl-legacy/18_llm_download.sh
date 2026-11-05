#!/bin/bash
# N2/N3: очередь загрузок LLM со сверкой SHA256 (докачка -C -). Монстр — на C: (~/models-c, ext4 на NVMe), остальное — D: (/mnt/models/llm).
models-up || { echo "нет диска моделей"; exit 1; }
HF=https://huggingface.co
get() { # repo путь sha куда
  local repo=$1 path=$2 sha=$3 dst=$4 f; f="$dst/$(basename "$path")"; mkdir -p "$dst"
  if [ -f "$f" ] && echo "$sha  $f" | sha256sum -c --quiet - 2>/dev/null; then echo "уже есть: $(basename "$f")"; return; fi
  local t0=$(date +%s)
  curl -fL -C - --retry 10 --retry-delay 10 -s -S -o "$f" "$HF/$repo/resolve/main/$path" || { echo "ОШИБКА загрузки $path"; return 1; }
  echo "$(date +%H:%M) $(basename "$f"): $(( ($(date +%s)-t0)/60 )) мин, $(du -h "$f" | cut -f1) — $(echo "$sha  $f" | sha256sum -c - 2>&1 | awk '{print $NF}')"
}
echo "старт $(date +%H:%M); C: свободно $(df -h / | awk 'NR==2{print $4}') (внутри WSL), D: $(df -h /mnt/models | awk 'NR==2{print $4}')"
M=~/models-c/qwen3.5-122b-a10b-q4_k_m; R=unsloth/Qwen3.5-122B-A10B-GGUF
get $R Q4_K_M/Qwen3.5-122B-A10B-Q4_K_M-00001-of-00003.gguf 467c9bd92ea518539cf75bf5a5fbfbd35e9a0b40d766ccaa67bf120e12041df3 $M
get $R Q4_K_M/Qwen3.5-122B-A10B-Q4_K_M-00002-of-00003.gguf 90db14846413aebdac365b57206441437cac5f7e5037d94b325f0167f902e6e7 $M
get $R Q4_K_M/Qwen3.5-122B-A10B-Q4_K_M-00003-of-00003.gguf e3c24b8ebec070bb4f69ea0aca25a16531da7440cd515529953e046882901f97 $M
get mradermacher/Huihui-Qwen3.6-35B-A3B-abliterated-GGUF Huihui-Qwen3.6-35B-A3B-abliterated.Q4_K_M.gguf fbaa4eb3e2365abffd495c5efa7df88c2b2a5088ba32cd2895973d130991e92b /mnt/models/llm
get mradermacher/gemma-4-26B-A4B-it-ultra-uncensored-heretic-i1-GGUF gemma-4-26B-A4B-it-ultra-uncensored-heretic.i1-Q4_K_M.gguf 4f73afa4aafc5a984e337ff4a878ae43696d92f011633a13bf69361e7fab83bb /mnt/models/llm
echo "конец $(date +%H:%M)"; df -h / /mnt/models | awk 'NR>1{print $6": занято "$3", свободно "$4}'
