#!/bin/bash
B="/home/phoenix/fujion/bench"; H=/home/phoenix/fujion/agents/hermes-agent
grep -n "def get_hermes_home" -A6 $H/hermes_cli/config.py | grep -oE 'HERMES_HOME|environ[^)]*\)' | head -2
export HERMES_HOME=/tmp/hermes_trap; mkdir -p $HERMES_HOME
cat > $HERMES_HOME/config.yaml <<Y
model:
  provider: "custom"
  base_url: "http://127.0.0.1:8095/v1"
  default: "trap"
  api_key: "trap"
Y
python3 "/home/phoenix/fujion/tools/prompt_trap.py" hermes 8095 >/dev/null & TP=$!; sleep 1
mkdir -p /tmp/trapws_h && cd /tmp/trapws_h
timeout 120 $H/.venv/bin/hermes -z "Write hello.py that prints hello" --provider custom -m trap > /tmp/trap_hermes.log 2>&1; echo "код $?"
kill $TP; tail -5 /tmp/trap_hermes.log | cut -c1-200
ls "$B/results/prompts" | grep -c hermes
python3 "/home/phoenix/fujion/tools/prompt_weigh.py" hermes
