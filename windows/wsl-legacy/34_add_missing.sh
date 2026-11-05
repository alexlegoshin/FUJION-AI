#!/bin/bash
# Файлы, которые зеркала отслеживали, но наши/их .gitignore отсекли -> git add -f (поглощение целиком).
R=~/fujion; A=~/archive/2026-09-30/agents-git; cd $R
for p in agents/claude-code:claude-code agents/hermes-agent:hermes-agent agents/kimi-code:kimi-code agents/opencode:opencode agents/prime-agent:prime-agent skills/common:skills-common; do
  d=${p%%:*}; g=$A/${p##*:}.git
  git --git-dir=$g ls-files | sort > /tmp/up.txt
  git diff --cached --name-only -- $d | sed "s#^$d/##" | sort > /tmp/ix.txt
  comm -23 /tmp/up.txt /tmp/ix.txt | sed "s#^#$d/#" > /tmp/miss.txt
  n=$(wc -l < /tmp/miss.txt); [ $n = 0 ] && continue
  gone=0; while read -r f; do [ -e "$f" ] || [ -L "$f" ] || { gone=$((gone+1)); echo "    нет на диске: $f"; }; done < /tmp/miss.txt
  grep -v '^$' /tmp/miss.txt | while read -r f; do [ -e "$f" ] || [ -L "$f" ] && echo "$f"; done | xargs -d '\n' -r git add -f --
  echo "$d: добавлено принудительно $((n-gone)), отсутствует на диске $gone"
done
echo "итого в индексе: $(git diff --cached --name-only | wc -l) файлов, $(git diff --cached --name-only -z | du -ch --files0-from=- | tail -1 | cut -f1)"
