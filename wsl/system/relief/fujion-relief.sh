#!/bin/bash
# FUJION relief: сторож Windows на ступени 1 кладёт флаг -> гасим нейросети в WSL (llama.cpp, llama-swap, ComfyUI).
# Флаг пишет SYSTEM (C:\ProgramData\FUJION\guard_relief.flag); реагируем на новый mtime, не старше FRESH секунд.
FLAG="${FLAG:-/mnt/c/ProgramData/FUJION/guard_relief.flag}"
PAT="${PAT:-llama-(server|swap|cli|bench|mtmd-cli)|ComfyUI}"
LOG="${LOG:-/var/log/fujion-relief.log}"
INT="${INT:-2}"; FRESH="${FRESH:-300}"
log(){ echo "$(date +%FT%T)  $*" >> "$LOG"; }
for i in $(seq 30); do [ -d "$(dirname "$FLAG")" ] && break; sleep 1; done
last=$(stat -c %Y "$FLAG" 2>/dev/null || echo 0)
log "старт, флаг $FLAG (mtime $last), шаблон: $PAT"
while :; do
  m=$(stat -c %Y "$FLAG" 2>/dev/null || echo 0)
  if [ "$m" -gt "$last" ]; then
    last=$m
    age=$(( $(date +%s) - m ))
    why=$(head -c 300 "$FLAG" 2>/dev/null | sed 's/^\xEF\xBB\xBF//' | tr -d '\r\n')
    if [ "$age" -gt "$FRESH" ]; then log "флаг старый (${age} с), пропуск: $why"; else
      pids=$(pgrep -f -- "$PAT" | tr '\n' ' ')
      log "ФЛАГ: $why | процессы: ${pids:-нет}"
      if [ -n "$pids" ]; then
        pkill -TERM -f -- "$PAT"; sleep 5
        pkill -KILL -f -- "$PAT" && log "  добиты KILL"
        log "  погашено: $pids"
      fi
    fi
  fi
  sleep "$INT"
done
