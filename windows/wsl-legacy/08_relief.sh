#!/bin/bash
# Шаг 8 (root): служба fujion-relief + локальный тест на временном флаге.
set -e
S="/mnt/e/Documents/Claude Code/_outside/wsl/relief"
install -m 755 "$S/fujion-relief.sh" /usr/local/sbin/fujion-relief.sh
sed -i 's/\r$//' /usr/local/sbin/fujion-relief.sh
install -m 644 "$S/fujion-relief.service" /etc/systemd/system/fujion-relief.service
sed -i 's/\r$//' /etc/systemd/system/fujion-relief.service
echo "== локальный тест (временный флаг /tmp)"
rm -f /tmp/t.flag /tmp/r.log
( exec -a llama-server sleep 300 ) & D1=$!
( exec -a ComfyUI-test sleep 300 ) & D2=$!
FLAG=/tmp/t.flag LOG=/tmp/r.log INT=1 /usr/local/sbin/fujion-relief.sh & W=$!
sleep 2; echo "$(date +%FT%T)  тест: сокет 81 °C" > /tmp/t.flag
sleep 9
kill $W 2>/dev/null || true
cat /tmp/r.log
for p in $D1 $D2; do if kill -0 $p 2>/dev/null; then echo "ЖИВ $p — ПРОВАЛ"; kill $p; else echo "погашен $p — ок"; fi; done
echo "== служба"
systemctl daemon-reload
systemctl enable --now fujion-relief.service
sleep 2; systemctl is-active fujion-relief.service; tail -2 /var/log/fujion-relief.log
