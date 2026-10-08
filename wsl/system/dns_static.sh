#!/bin/bash
# DNS в WSL без посредника WSL (01.10, решение Алексея): посредник NAT 172.21.224.1 залипает — getaddrinfo EAI_AGAIN
# (26.09 pkg.pr.new, 01.10 hp.com / yandex.ru у агента). Статический resolv.conf: 1.1.1.1, 8.8.8.8.
# Запуск от root: wsl -d Ubuntu-24.04 -u root -- bash ~/fujion/wsl/system/dns_static.sh ; потом wsl --shutdown.
# Откат: в /etc/wsl.conf убрать [network] generateResolvConf=false, rm /etc/resolv.conf, mv /etc/resolv.conf.wsl-link-01.10 /etc/resolv.conf
set -e
if ! grep -q '^generateResolvConf' /etc/wsl.conf; then
  printf '\n[network]\ngenerateResolvConf=false\n' >> /etc/wsl.conf
fi
if [ -L /etc/resolv.conf ]; then
  mv /etc/resolv.conf /etc/resolv.conf.wsl-link-01.10        # ссылка на /mnt/wsl/resolv.conf — сохранена для отката
fi
printf '# FUJION 01.10: статический DNS (посредник WSL залипал). Откат — см. ~/fujion/wsl/system/dns_static.sh\nnameserver 1.1.1.1\nnameserver 8.8.8.8\noptions timeout:2 attempts:2\n' > /etc/resolv.conf
cat /etc/wsl.conf; echo ---; cat /etc/resolv.conf
