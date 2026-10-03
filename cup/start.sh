#!/bin/bash
# Старт стека FUJION для ЦУП (зовёт FUJION_ЦУП.cmd из Windows через скрытый VBS — окна нет). Процесс остаётся
# «держателем» (fujion-holder): пока он жив, WSL не гасит службы. Вывод — /tmp/cup_stack.log. Выключить всё — FUJION_стоп.cmd.
. /etc/profile.d/cuda.sh; export PATH=~/.local/bin:/usr/lib/wsl/lib:$PATH
echo "[1/5] диск моделей"; models-up >/dev/null && echo "      /mnt/models подключён" || echo "      НЕ подключён"
echo "[2/5] llama-swap"
# ComfyUI держит видеокарту (медиа в ЦУП или тесты) — llama-swap не поднимаем, его вернёт сам выход из ComfyUI (01.10)
if pgrep -f '[m]ain.py --listen 127.0.0.1 --port 8188' >/dev/null; then echo "      пропущен: работает ComfyUI"
else systemctl is-active -q llama-swap || sudo -n systemctl start llama-swap; systemctl is-active llama-swap; fi
echo "[3/5] Диспетчер"
# 01.10: запускается всегда; политика — dispatcher.yaml → policy.name (рабочая — fujion)
systemctl is-active -q dispatcher || sudo -n systemctl start dispatcher; systemctl is-active dispatcher
echo "[4/5] мост к Windows (127.0.0.1:7010)"
if ! curl -sf -m 2 127.0.0.1:7010/pending >/dev/null; then
  setsid nohup ~/fujion/dispatcher/.venv/bin/python ~/fujion/bridge/server.py > /tmp/bridge.log 2>&1 < /dev/null &
  sleep 2
fi
curl -sf -m 2 127.0.0.1:7010/pending >/dev/null && echo "      работает" || echo "      НЕ запустился — /tmp/bridge.log"
echo "[5/5] пульт http://localhost:7000"
if ! pgrep -f "[c]up/web.py" >/dev/null; then
  setsid nohup ~/fujion/dispatcher/.venv/bin/python ~/fujion/cup/web.py > /tmp/cup_web.log 2>&1 < /dev/null &
  sleep 3
fi
curl -sf -m 3 127.0.0.1:7000/api/status >/dev/null && echo "      работает" || echo "      НЕ отвечает — /tmp/cup_web.log"
# держатель: один на всех — повторный запуск ЦУП второго не плодит
if pgrep -f "[f]ujion-holder" >/dev/null; then echo "держатель WSL уже есть"; exit 0; fi
echo "держатель WSL: fujion-holder (скрытый)"
exec -a fujion-holder sleep infinity
