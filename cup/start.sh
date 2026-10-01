#!/bin/bash
# Старт стека FUJION для ЦУП (зовёт FUJION_ЦУП.cmd из Windows). Держит сессию WSL, пока открыт (иначе WSL гасит службы).
. /etc/profile.d/cuda.sh; export PATH=~/.local/bin:$PATH
echo "[1/5] диск моделей"; models-up >/dev/null && echo "      /mnt/models подключён" || echo "      НЕ подключён"
echo "[2/5] llama-swap"; systemctl is-active -q llama-swap || sudo -n systemctl start llama-swap; systemctl is-active llama-swap
echo "[3/5] Диспетчер"
# 01.10: запускается всегда; политика — dispatcher.yaml → policy.name (рабочая — fujion)
systemctl is-active -q dispatcher || sudo -n systemctl start dispatcher; systemctl is-active dispatcher
echo "[4/5] мост к Windows (127.0.0.1:7010): команды агентов ждут «Разрешить» в ЦУП"
if ! curl -sf -m 2 127.0.0.1:7010/pending >/dev/null; then
  setsid nohup ~/fujion/dispatcher/.venv/bin/python ~/fujion/bridge/server.py > /tmp/bridge.log 2>&1 < /dev/null &
  sleep 2
fi
curl -sf -m 2 127.0.0.1:7010/pending >/dev/null && echo "      работает" || echo "      НЕ запустился — /tmp/bridge.log"
echo "[5/5] пульт http://localhost:7000 — это окно держит WSL; закрыть = выключить пульт (модели и службы доживут до простоя WSL)"
pgrep -f "cup/web.py" >/dev/null && { echo "      пульт уже работает"; exec sleep infinity; }
exec ~/fujion/dispatcher/.venv/bin/python ~/fujion/cup/web.py
