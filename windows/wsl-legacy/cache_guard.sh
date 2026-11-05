#!/bin/bash
# Пока идут загрузки: каждые 2 мин сбрасывать чистый кэш страниц (занятые llama-server страницы модели не трогаются),
# чтобы WSL отдавала память Windows (autoMemoryReclaim). Лог — /var/log/fujion-cache-guard.log
L=/var/log/fujion-cache-guard.log
while pgrep -f 'download_|18_llm_download|19_media_download|hf_get.sh' >/dev/null; do
  b=$(free -m | awk 'NR==2{print $6}'); sync; echo 1 > /proc/sys/vm/drop_caches; a=$(free -m | awk 'NR==2{print $6}')
  echo "$(date +%H:%M) кэш $b -> $a МБ" >> $L; sleep 120
done
echo "$(date +%H:%M) загрузки закончились — стоп" >> $L
