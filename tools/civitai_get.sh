#!/bin/bash
# Файл с Civitai с докачкой и проверкой SHA256 (ссылка CDN временная — при обрыве берём новую через API).
# civitai_get.sh <версия> <fileId> <SHA256> <куда>      пример: Pony V6 XL — 290640 228616 67AB2F… /mnt/models/image/sdxl/ponyDiffusionV6XL.safetensors
set -u
VER=$1; FID=$2; SHA=${3,,}; DST=$4
SIZE=$(curl -s -m 30 "https://civitai.com/api/v1/model-versions/$VER" | python3 -c "import json,sys; d=json.load(sys.stdin); print(int(next(f['sizeKB'] for f in d['files'] if f['id']==$FID)*1024))")
echo "нужно байт: ~$SIZE -> $DST"
for i in $(seq 1 40); do
  have=$(stat -c %s "$DST.part" 2>/dev/null || echo 0)
  [ "$have" -ge $((SIZE - 2048)) ] && break
  echo "попытка $i: есть $((have / 1048576)) МиБ"
  curl -L -s --retry 5 --retry-all-errors -C - -o "$DST.part" "https://civitai.com/api/download/models/$VER?fileId=$FID" || sleep 5
done
got=$(sha256sum "$DST.part" | cut -d' ' -f1)
if [ "$got" = "$SHA" ]; then mv "$DST.part" "$DST"; echo "SHA256 совпал — $DST"; else echo "SHA256 НЕ совпал: $got != $SHA (файл оставлен как .part)"; exit 1; fi
