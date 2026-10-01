#!/bin/bash
# Старт стека FUJION для ЦУП (зовёт FUJION_ЦУП.cmd из Windows). Держит сессию WSL, пока открыт (иначе WSL гасит службы).
. /etc/profile.d/cuda.sh; export PATH=~/.local/bin:$PATH
echo "[1/4] диск моделей"; models-up >/dev/null && echo "      /mnt/models подключён" || echo "      НЕ подключён"
echo "[2/4] llama-swap"; systemctl is-active -q llama-swap || sudo -n systemctl start llama-swap; systemctl is-active llama-swap
echo "[3/4] Диспетчер"
# 01.10: запускается всегда; политика — dispatcher.yaml → policy.name (сейчас passive: только журнал сессий для H1)
systemctl is-active -q dispatcher || sudo -n systemctl start dispatcher; systemctl is-active dispatcher
echo "[4/4] пульт http://localhost:7000 — это окно держит WSL; закрыть = выключить пульт (модели и службы доживут до простоя WSL)"
pgrep -f "cup/web.py" >/dev/null && { echo "      пульт уже работает"; exec sleep infinity; }
exec ~/fujion/dispatcher/.venv/bin/python ~/fujion/cup/web.py
