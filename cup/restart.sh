#!/bin/bash
# Run as root: restart the control panel, the Dispatcher and (with the argument `bridge`) the Windows bridge — after code changes.
# The panel goes first: it holds the Dispatcher's event stream. Panel and bridge run as transient units, so no wsl.exe window is held.
chmod +x /home/phoenix/fujion/cup/cup.py /home/phoenix/fujion/cup/start.sh /home/phoenix/fujion/sandbox/agent.py /home/phoenix/fujion/sandbox/trash_rm.py
fuser -k 7000/tcp >/dev/null 2>&1; sleep 1          # сначала пульт: он держит поток событий Диспетчера
systemctl restart dispatcher && echo "dispatcher: $(systemctl is-active dispatcher)"
if [ "$1" = "bridge" ]; then
  fuser -k 7010/tcp >/dev/null 2>&1; sleep 1
  systemd-run --uid=phoenix --setenv=HOME=/home/phoenix --working-directory=/home/phoenix/fujion/bridge --unit "bridge-$(date +%H%M%S)" \
    /home/phoenix/fujion/dispatcher/.venv/bin/python /home/phoenix/fujion/bridge/server.py
fi
systemd-run --uid=phoenix --setenv=HOME=/home/phoenix --working-directory=/home/phoenix/fujion/cup --unit "cup-web-$(date +%H%M%S)" \
  /home/phoenix/fujion/dispatcher/.venv/bin/python /home/phoenix/fujion/cup/web.py
sleep 5
echo "bridge: $(curl -s -m 3 127.0.0.1:7010/pending)"
echo "settings: $(curl -s -m 3 127.0.0.1:7000/api/d/settings)"
curl -s -m 3 127.0.0.1:7000/api/d/steps/scales | head -c 200; echo
