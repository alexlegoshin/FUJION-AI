#!/bin/bash
# Старт стека FUJION для ЦУП (зовёт FUJION_ЦУП.cmd из Windows через скрытый VBS — окна нет). Процесс остаётся
# «держателем» (fujion-holder): пока он жив, WSL не гасит службы. Вывод — /tmp/cup_stack.log. Выключить всё — FUJION_стоп.cmd.
. /etc/profile.d/cuda.sh; export PATH=~/.local/bin:/usr/lib/wsl/lib:$PATH
# 08.10: стадии — и в заставку загрузки ЦУП (Windows: C:\Users\Public\fujion-cup\stage.txt, FujionSplash.exe читает раз в 0.1 с)
STAGE=/mnt/c/Users/Public/fujion-cup/stage.txt
stage() { [ -n "$1" ] && echo "$1"; [ -d "${STAGE%/*}" ] && printf '%s' "$2" > "$STAGE" 2>/dev/null; return 0; }
# ждать ответа адреса до N с (вместо фиксированных sleep)
wait_url() { for _ in $(seq $(( $2 * 4 ))); do curl -sf -m 1 "$1" >/dev/null && return 0; sleep 0.25; done; return 1; }

stage "[1/5] диск моделей" "[1/5] диск моделей — подключаю D:\\WSL\\models.vhdx"
models-up >/dev/null && echo "      /mnt/models подключён" || { echo "      НЕ подключён"; stage "" "[1/5] диск моделей НЕ подключён — модели будут недоступны"; sleep 1; }
# ComfyUI держит видеокарту (медиа в ЦУП или тесты) — llama-swap не поднимаем, его вернёт сам выход из ComfyUI (01.10)
if pgrep -f '[m]ain.py --listen 127.0.0.1 --port 8188' >/dev/null; then
  stage "[2/5] llama-swap" "[2/5] llama-swap — пропущен: видеокарту держит ComfyUI"; echo "      пропущен: работает ComfyUI"
else
  stage "[2/5] llama-swap" "[2/5] llama-swap — запускаю раздачу моделей"
  systemctl is-active -q llama-swap || sudo -n systemctl start llama-swap; systemctl is-active llama-swap
fi
# 11.11: the main instruction of local agents is the shared file AGENTS.md in the agents' common folder (they may edit it).
# The snapshot is refreshed only on a fresh start of the Dispatcher: the launcher and the Dispatcher must see the same text
# (config/slim.py → shared_notes). Every distinct version is kept in SNAPSHOTS/AGENTS.
. ~/fujion/config/paths.env
if ! systemctl is-active -q dispatcher; then
  [ -s "$SHARED/AGENTS.md" ] || { mkdir -p "$SHARED" && cp ~/fujion/config/prompts/AGENTS.default.md "$SHARED/AGENTS.md"; }
  cp "$SHARED/AGENTS.md" ~/fujion/config/prompts/.agents-snapshot.md
  h=$(sha1sum "$SHARED/AGENTS.md" | cut -c1-8); mkdir -p "$SNAPSHOTS/AGENTS"
  [ -e "$SNAPSHOTS/AGENTS/AGENTS_$h.md" ] || cp "$SHARED/AGENTS.md" "$SNAPSHOTS/AGENTS/AGENTS_$h.md"
fi
stage "[3/5] Диспетчер" "[3/5] Диспетчер — запускаю службу"
# 01.10: запускается всегда; политика — dispatcher.yaml → policy.name (рабочая — fujion)
systemctl is-active -q dispatcher || sudo -n systemctl start dispatcher; systemctl is-active dispatcher
stage "" "[3/5] Диспетчер — жду ответа на :8090"
wait_url 127.0.0.1:8090/health 15 || echo "      Диспетчер не ответил за 15 с"
stage "[4/5] мост к Windows (127.0.0.1:7010)" "[4/5] мост к Windows — запускаю"
if ! curl -sf -m 2 127.0.0.1:7010/pending >/dev/null; then
  setsid nohup ~/fujion/dispatcher/.venv/bin/python ~/fujion/bridge/server.py > /tmp/bridge.log 2>&1 < /dev/null &
  wait_url 127.0.0.1:7010/pending 10
fi
curl -sf -m 2 127.0.0.1:7010/pending >/dev/null && echo "      работает" || echo "      НЕ запустился — /tmp/bridge.log"
stage "[5/5] пульт http://localhost:7000" "[5/5] пульт ЦУП — запускаю"
if ! curl -sf -m 2 127.0.0.1:8137/ >/dev/null; then
  setsid nohup bash ~/fujion/cup/search_start.sh > /tmp/fujion-search.log 2>&1 < /dev/null &
fi
if ! pgrep -f "[c]up/web.py" >/dev/null; then
  setsid nohup ~/fujion/dispatcher/.venv/bin/python ~/fujion/cup/web.py > /tmp/cup_web.log 2>&1 < /dev/null &
  wait_url 127.0.0.1:7000/api/status 15
fi
curl -sf -m 3 127.0.0.1:7000/api/status >/dev/null && echo "      работает" || echo "      НЕ отвечает — /tmp/cup_web.log"
stage "" "[5/5] пульт отвечает — Windows открывает окно"
# держатель: один на всех — повторный запуск ЦУП второго не плодит
if pgrep -f "[f]ujion-holder" >/dev/null; then echo "держатель WSL уже есть"; exit 0; fi
echo "держатель WSL: fujion-holder (скрытый)"
exec -a fujion-holder sleep infinity
