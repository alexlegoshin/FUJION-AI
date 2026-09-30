#!/bin/bash
B="/home/phoenix/fujion/bench"; export PATH=~/.local/bin:$PATH
mkdir -p ~/.prime/agent
cat > ~/.prime/agent/models.json <<J
{ "providers": { "trap": { "baseUrl": "http://127.0.0.1:8095/v1", "api": "openai-completions", "apiKey": "trap",
  "models": [ { "id": "trap", "name": "trap", "contextWindow": 65536, "maxTokens": 8192 } ] } } }
J
python3 "/home/phoenix/fujion/tools/prompt_trap.py" prime-agent 8095 >/dev/null & TP=$!; sleep 1
mkdir -p /tmp/trapws_p && cd /tmp/trapws_p
timeout 240 prime-agent -p --model trap/trap "Write hello.py that prints hello" < /dev/null > /tmp/trap_prime.log 2>&1; echo "код $?"
kill $TP; tail -6 /tmp/trap_prime.log | cut -c1-200
python3 "/home/phoenix/fujion/tools/prompt_weigh.py" prime-agent
