#!/bin/bash
# hf_get.sh <repo> <путь в репо> <папка> [имя на диске] — скачать с докачкой до полного размера и сверить SHA256 (размер и SHA — из API HF).
# 30.09: curl рвал большие файлы посреди передачи (ссылка CDN истекает ~ через час), --retry на обрыв не срабатывал,
# и очередь шла дальше с недокачанным файлом. Теперь: цикл докачки, пока размер не совпадёт; каждый заход — новая ссылка.
# 4-й аргумент (необязательно) — своё имя файла на диске
repo=$1; path=$2; dst=$3; f="$dst/${4:-$(basename "$path")}"; mkdir -p "$dst"
# API: файл в корне репо — .../tree/main БЕЗ слэша (со слэшем HF отвечает 302 и пустым телом — 30.09 так сломалась очередь)
d=$(dirname "$path"); api="https://huggingface.co/api/models/$repo/tree/main"; [ "$d" = . ] || api="$api/$d"
read -r sha size < <(curl -sL -m 60 "$api" | python3 -c "
import json,sys; p=sys.argv[1]
for x in json.load(sys.stdin):
    if x.get('path')==p: print((x.get('lfs') or {}).get('oid','-'), x.get('size',0)); break" "$path")
[ -z "$size" ] || [ "$size" = 0 ] && { echo "НЕТ ФАЙЛА В API: $repo/$path — пропуск"; exit 1; }
# маленькие файлы не в LFS (json и т.п.) — SHA256 в API нет, проверка только по размеру
chk() { [ "$sha" = - ] && { [ "$(have)" = "$size" ] && echo OK || echo FAILED; } || echo "$sha  $f" | sha256sum -c - 2>&1 | awk '{print $NF}'; }
have() { stat -c %s "$f" 2>/dev/null || echo 0; }
[ "$(have)" -gt "$size" ] && { echo "БОЛЬШЕ ОЖИДАЕМОГО: $f ($(have) > $size) — не трогаю"; exit 1; }
if [ "$(have)" = "$size" ] && [ "$(chk)" = OK ]; then echo "уже есть: $(basename "$f")"; exit 0; fi
t0=$(date +%s); n=0
while [ "$(have)" -lt "$size" ] && [ $n -lt 60 ]; do
  n=$((n+1)); [ $n -gt 1 ] && { echo "  докачка #$n $(basename "$f"): $(( $(have)/1048576 )) из $(( size/1048576 )) МБ"; sleep 15; }
  curl -fL -C - --retry 5 --retry-all-errors --retry-delay 10 --speed-limit 102400 --speed-time 120 -s -S -o "$f" \
       "https://huggingface.co/$repo/resolve/main/$path"
done
[ "$(have)" = "$size" ] || { echo "ОШИБКА $path: $(have) из $size байт после $n попыток"; exit 1; }
ok=$(chk)
echo "$(date +%H:%M) $(basename "$f"): $(( ($(date +%s)-t0)/60 )) мин, $(du -h "$f" | cut -f1), попыток $n — SHA $ok"
[ "$ok" = OK ]
