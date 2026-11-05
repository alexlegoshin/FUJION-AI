#!/bin/bash
# N4: клоны агентов из зеркал Алексея (depth 1) в ~/src. Токен — через gh.exe Windows (credential helper), в Linux не копируется.
cd ~/src
for r in hermes-agent kimi-code prime-agent claude-code skills; do
  if [ -d "$r" ]; then echo "$r: уже есть"; continue; fi
  t0=$(date +%s); git clone -q --depth 1 "https://github.com/alexlegoshin/$r.git" && echo "$r: $(( $(date +%s)-t0 )) с, $(du -sh $r | cut -f1), коммит $(git -C $r log -1 --format='%h %cd' --date=short)"
done
