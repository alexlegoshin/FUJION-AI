#!/bin/bash
# «Вес» промпта opencode: ловушка на :8095, opencode run с простой задачей, потом подсчёт.
B="/home/phoenix/fujion/bench"
python3 "/home/phoenix/fujion/tools/prompt_trap.py" opencode 8095 & TP=$!; sleep 1
export OPENCODE_CONFIG=/tmp/oc_trap.json
cat > $OPENCODE_CONFIG <<J
{ "\$schema": "https://opencode.ai/config.json", "autoupdate": false, "share": "disabled", "model": "trap/trap", "small_model": "trap/trap",
  "provider": { "trap": { "npm": "@ai-sdk/openai-compatible", "name": "trap", "options": { "baseURL": "http://127.0.0.1:8095/v1" },
    "models": { "trap": { "name": "trap", "limit": { "context": 65536, "output": 8192 } } } } } }
J
mkdir -p /tmp/trapws && cd /tmp/trapws && timeout 120 opencode run -m trap/trap "Write hello.py that prints hello" > /tmp/trap_oc.log 2>&1
kill $TP; ls "$B/results/prompts" | grep -c opencode
python3 "/home/phoenix/fujion/tools/prompt_weigh.py" opencode
