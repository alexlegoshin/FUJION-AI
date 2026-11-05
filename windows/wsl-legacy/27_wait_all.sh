#!/bin/bash
# Ждать окончания всех загрузок и проверок, потом вывести итоги логов.
while systemctl is-active -q fujion-monster-resume || systemctl is-active -q fujion-uncensored-verify || pgrep -f 19_media_download.sh >/dev/null; do sleep 30; done
echo "== монстр"; cat ~/workspaces/scratch/monster_resume.log
echo "== без цензуры"; cat ~/workspaces/scratch/uncensored_verify.log
echo "== медиа (процессы закончились)"; du -sh /mnt/models/{image,video,audio}/* 2>/dev/null
find /mnt/models/{image,video,audio} -type f -printf '%s %p\n' 2>/dev/null
df -h / /mnt/models | tail -2; date +%T
