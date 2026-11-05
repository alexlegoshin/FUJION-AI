#!/bin/bash
# Этап 2в: временные ссылки -> архив, живая проверка (llama-swap + omni-q6 + токенизатор), коммит, дерево.
set -u
R=~/fujion; A=~/archive/2026-09-30
readelf -d ~/engines/llama.cpp/build/bin/llama-server | grep -q 'engines/llama.cpp/build/bin' || { echo "новая сборка не готова — стоп"; exit 1; }
echo "== временные ссылки -> $A/links"
mkdir -p $A/links; for l in ~/src/llama.cpp ~/bench_ws ~/models; do [ -L $l ] && mv $l $A/links/ && echo "  $l"; done
[ -d ~/src ] && [ -z "$(ls -A ~/src)" ] && rmdir ~/src && echo "  ~/src (пустая) убрана"
[ -d $A/llama.cpp-build-src-path/build ] && mv $A/llama.cpp-build-src-path/build $A/llama.cpp-build-partial-1316 && echo "  недособранная попытка 13:16 -> архив отдельно"
echo "== живая проверка"
models-up >/dev/null && sudo -n systemctl start llama-swap && sleep 3
curl -s -m 180 127.0.0.1:8080/v1/chat/completions -H 'Content-Type: application/json' \
  -d '{"model":"omni-q6","messages":[{"role":"user","content":"17*23=? Answer with the number only."}],"max_tokens":20}' \
  | python3 -c 'import json,sys; r=json.load(sys.stdin); print("  omni-q6:", r["choices"][0]["message"]["content"].strip(), "|", round(r["timings"]["predicted_per_second"],1), "ток/с")'
sudo -n systemctl stop llama-swap
echo "  токенизатор: $(~/engines/llama.cpp/build/bin/llama-tokenize -m /mnt/models/llm/omnicoder-9b-q4_k_m.gguf -p 'привет мир' --ids --log-disable 2>/dev/null | tail -1)"
grep -rlE 'src/llama\.cpp|models-c|bench_ws' $R --exclude-dir=agents --exclude-dir=.git --exclude-dir=results 2>/dev/null | sed 's/^/  СТАРЫЙ ПУТЬ: /'
echo "== коммит"
cd $R && git add -A && git commit -q -m "fujion-ai: начальная раскладка локального ИИ-стека FUJION

Агенты (opencode, hermes-agent, kimi-code, prime-agent, claude-code) и skills поглощены из зеркал целиком,
upstream и коммиты — agents/UPSTREAM.md. Конфиги агентов, профили llama-swap, стенд и паспорта, инструменты
(hf_get с докачкой и SHA), шаги установки WSL 01–14, службы, сторож, ТЗ Диспетчера.

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>" && git log --oneline | head -1
echo "  файлов $(git ls-files | wc -l), .git $(du -sh .git | cut -f1), чисто: $(git status --porcelain | wc -l) изменений"
echo "== дерево"
for top in ~/fujion ~/engines ~/models-nvme ~/workspaces ~/archive /mnt/models; do
  echo "$top  ($(du -sh $top 2>/dev/null | cut -f1))"
  find $top -mindepth 1 -maxdepth 2 -not -name '.*' -not -path '*/.*' -not -name node_modules \( -type d -o -type l \) | sort | while read -r d; do
    rel=${d#$top/}; ind="  "; [[ $rel == */* ]] && ind="      " && rel=${rel#*/}; printf '%s%s\n' "$ind" "$rel"; done | head -60
done
echo "~ верхний уровень: $(ls ~ | tr '\n' ' ')"
