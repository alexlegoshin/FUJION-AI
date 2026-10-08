#!/bin/bash
# 08.10 (живой прогон монстра): vm.swappiness 60 -> 10. Подкачка WSL — G:\WSL\swap.vhdx (медленный HDD); при монстре (эксперты 72 ГБ
# через mmap, WSL 23.5 ГБ) ядро со swappiness 60 сохраняло файловый кэш, выталкивая в подкачку память процессов — Диспетчер, пульт,
# агенты переставали отвечать (G: 1000 % занят, давление на ввод-вывод 99 %). С 10 жертвуется кэш, процессы остаются в памяти.
# Запуск от root: wsl -d Ubuntu-24.04 -u root -- bash ~/fujion/wsl/system/swappiness.sh   Откат: rm /etc/sysctl.d/99-fujion-swappiness.conf; sysctl -w vm.swappiness=60
set -e
echo "vm.swappiness = 10" > /etc/sysctl.d/99-fujion-swappiness.conf
sysctl -w vm.swappiness=10
cat /proc/sys/vm/swappiness
