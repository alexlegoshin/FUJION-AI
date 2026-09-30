#!/bin/bash
# fujion-offline-mount: закрытая папка моделей без цензуры E:\Documents\Agents\Offline -> /mnt/offline ТОЛЬКО ДЛЯ ЧТЕНИЯ.
# Правило Алексея 27.09: модели без цензуры — без сети, без записи, только список/чтение/поиск в этой папке.
SRC=/mnt/e/Documents/Agents/Offline; DST=/mnt/offline
for i in $(seq 60); do [ -d "$SRC" ] && break; sleep 1; done
[ -d "$SRC" ] || { echo "нет $SRC"; exit 1; }
mkdir -p $DST
mountpoint -q $DST || mount --bind "$SRC" $DST
mount -o remount,bind,ro $DST
touch $DST/.rw_test 2>/dev/null && { echo "ОШИБКА: $DST доступна на запись"; rm -f $DST/.rw_test; umount $DST; exit 1; }
echo "$DST: только чтение, $(ls $DST | wc -l) объектов"
