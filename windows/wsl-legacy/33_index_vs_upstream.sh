#!/bin/bash
# Сверка: в индексе fujion-ai по каждому агенту — те же файлы, что были в зеркале, или лишнее (наши сборки)? Только чтение.
R=~/fujion; A=~/archive/2026-09-30/agents-git; cd $R
ls -d ~/models-nvme/llm/*; ls ~ | tr '\n' ' '; echo
for p in agents/claude-code:claude-code agents/hermes-agent:hermes-agent agents/kimi-code:kimi-code agents/opencode:opencode agents/prime-agent:prime-agent skills/common:skills-common; do
  d=${p%%:*}; g=$A/${p##*:}.git
  git --git-dir=$g ls-files 2>/dev/null | sort > /tmp/up.txt
  [ -s /tmp/up.txt ] || git --git-dir=$g ls-tree -r --name-only HEAD | sort > /tmp/up.txt
  git diff --cached --name-only -- $d | sed "s#^$d/##" | sort > /tmp/ix.txt
  extra=$(comm -13 /tmp/up.txt /tmp/ix.txt | wc -l); miss=$(comm -23 /tmp/up.txt /tmp/ix.txt | wc -l)
  sz=$(git diff --cached --name-only -z -- $d | du -ch --files0-from=- | tail -1 | cut -f1)
  echo "$d: в зеркале $(wc -l < /tmp/up.txt), в индексе $(wc -l < /tmp/ix.txt) ($sz), лишних $extra, пропало $miss"
  comm -13 /tmp/up.txt /tmp/ix.txt | awk -F/ '{print "    + "$1"/"$2}' | sort | uniq -c | sort -rn | head -5
  comm -23 /tmp/up.txt /tmp/ix.txt | head -3 | sed 's/^/    - /'
done
