#!/bin/bash
# 08.10: ставит /usr/local/sbin/fujion-swap и sudo-правило phoenix -> только эта команда (как fujion-dropcache). Запуск от root.
set -e
install -m 0755 -o root -g root "$(dirname "$0")/fujion-swap" /usr/local/sbin/fujion-swap
echo 'phoenix ALL=(root) NOPASSWD: /usr/local/sbin/fujion-swap' > /etc/sudoers.d/fujion-swap
chmod 0440 /etc/sudoers.d/fujion-swap
visudo -cf /etc/sudoers.d/fujion-swap
/usr/local/sbin/fujion-swap status
# swapon -a включает то, что в fstab; у WSL подкачку подключает сама WSL (/dev/sdc) — проверяем, что swapon -a её вернёт
grep -q '^/dev/sdc' /etc/fstab || echo '/dev/sdc none swap sw 0 0' >> /etc/fstab
