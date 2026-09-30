#!/bin/bash
cd ~/fujion/dispatcher
for port in 18080 18090; do p=$(ss -ltnp 2>/dev/null | awk -v P=":$port" '$4 ~ P {print $6}' | grep -o 'pid=[0-9]*' | cut -d= -f2); [ -n "$p" ] && kill $p && echo "убит хвост $p на $port"; done
pgrep -af 'test_b|fake_upstream|dispatcher/app.py|app.py' | grep -v pgrep | head
export DISPATCHER_TEST=1 DISPATCHER_PORT=18091 DISPATCHER_UPSTREAM=http://127.0.0.1:18081 DISPATCHER_JOURNAL=/tmp/dbg.db
timeout 8 .venv/bin/python app.py > /tmp/dbg_app.log 2>&1 &
sleep 4; curl -s -m 3 127.0.0.1:18091/admin/state | head -c 300; echo; cat /tmp/dbg_app.log | tail -20
