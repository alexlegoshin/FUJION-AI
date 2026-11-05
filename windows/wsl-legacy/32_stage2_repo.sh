#!/bin/bash
# Этап 2б: монстр -> ~/models-nvme; новые шаги установки; поглощение зеркал (.git -> архив, upstream записан); git init.
# COMMIT=1 — сделать коммит; без него — только подготовка и отчёт, что попадёт в репозиторий.
set -u
R=~/fujion; A=~/archive/2026-09-30; S="/mnt/e/Documents/Claude Code/_outside/wsl"
echo "== монстр -> ~/models-nvme/llm"
if [ -d ~/models-c/qwen3.5-122b-a10b-q4_k_m ]; then
  mkdir -p ~/models-nvme/llm && mv ~/models-c/qwen3.5-122b-a10b-q4_k_m ~/models-nvme/llm/ && rmdir ~/models-c && echo "  перенесён"
fi
du -sh ~/models-nvme/llm/*
echo "== шаги установки 03, 11–14 и hf_get.sh -> репозиторий"
for f in "$S"/stage2/*.sh; do install -m 755 "$f" $R/wsl/install/; sed -i 's/\r$//' $R/wsl/install/$(basename "$f"); echo "  $(basename "$f")"; done
install -m 755 "$S/hf_get.sh" $R/tools/hf_get.sh
for f in $R/wsl/install/*.sh $R/tools/*.sh; do bash -n "$f" || echo "  ОШИБКА синтаксиса $f"; done
sed -i 's#| 11–14 | загрузка моделей со сверкой SHA256 (OmniCoder, генералист, монстр и без цензуры, картинки/видео/голос) | phoenix |#| 11–14 | загрузка моделей через `tools/hf_get.sh` (докачка до размера + SHA256): OmniCoder, генералист, монстр (`~/models-nvme`, C:) и без цензуры, картинки/видео/голос | phoenix |#' $R/wsl/install/README.md

echo "== поглощение зеркал: .git -> $A/agents-git, upstream -> agents/UPSTREAM.md"
U=$R/agents/UPSTREAM.md
[ -f $U ] || printf '# Откуда взяты агенты\n\nКод агентов поглощён в этот репозиторий целиком (30.09.2026). История зеркал — в `~/archive/2026-09-30/agents-git/` на FUJION.\nЛицензии — в папке каждого агента (LICENSE), сохранены как есть.\n\n| Папка | Зеркало | Коммит |\n|---|---|---|\n' > $U
mkdir -p $A/agents-git
for d in $R/agents/* $R/skills/common; do
  [ -d $d/.git ] || continue
  n=$(basename $d); [ $n = common ] && n=skills-common
  url=$(git -C $d remote get-url origin); c=$(git -C $d rev-parse HEAD)
  echo "| \`${d#$R/}\` | $url | \`${c:0:12}\` |" >> $U
  mv $d/.git $A/agents-git/$n.git && echo "  $n: $url @ ${c:0:12}"
done
for d in $R/agents/*; do [ -d $d ] && { ls $d | grep -qiE '^(LICENSE|LICENCE|COPYING)' && echo "  лицензия есть: $(basename $d)" || echo "  НЕТ ЛИЦЕНЗИИ: $(basename $d)"; }; done
echo "== hermes после снятия .git"; $R/agents/hermes-agent/.venv/bin/hermes --version 2>&1 | head -1

echo "== git init"
cd $R; [ -d .git ] || git init -q -b main
git add -A
echo "  файлов в индексе: $(git diff --cached --name-only | wc -l)"
echo "  объём: $(git diff --cached --name-only -z | du -ch --files0-from=- 2>/dev/null | tail -1 | cut -f1)"
echo "  крупнейшие:"; git diff --cached --name-only -z | xargs -0 ls -l 2>/dev/null | sort -k5 -rn | head -8 | awk '{printf "    %6.1f МБ %s\n", $5/1048576, $9}'
echo "  по папкам:"; git diff --cached --name-only | awk -F/ '{print $1"/"$2}' | sort | uniq -c | sort -rn | head -12
echo "  подозрительное (ключи/токены/.env):"; git diff --cached --name-only | grep -iE '\.env$|secret|token|\.pem$|id_rsa|credentials' | head
if [ "${COMMIT:-0}" = 1 ]; then
  git commit -q -m "fujion-ai: начальная раскладка локального ИИ-стека FUJION

Агенты (opencode, hermes-agent, kimi-code, prime-agent, claude-code) поглощены из зеркал целиком,
upstream — agents/UPSTREAM.md. Конфиги агентов, профили llama-swap, стенд, инструменты, шаги установки WSL,
сторож, ТЗ Диспетчера.

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>" && git log --oneline | head -2 && du -sh .git
fi
