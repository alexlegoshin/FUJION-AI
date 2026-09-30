#!/bin/bash
B="/home/phoenix/fujion/bench"
export PATH=~/.local/bin:$PATH
command -v claude >/dev/null || { curl -fsSL https://claude.ai/install.sh | bash > /tmp/claude_install.log 2>&1; }
claude --version 2>&1 | head -1
python3 "/home/phoenix/fujion/tools/prompt_trap.py" claude-code 8095 >/dev/null & TP=$!; sleep 1
mkdir -p /tmp/trapws_c && cd /tmp/trapws_c
ANTHROPIC_BASE_URL=http://127.0.0.1:8095 ANTHROPIC_AUTH_TOKEN=trap DISABLE_TELEMETRY=1 CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC=1 \
  timeout 120 claude -p "Write hello.py that prints hello" > /tmp/trap_claude.log 2>&1; echo "код $?"
kill $TP; tail -3 /tmp/trap_claude.log | cut -c1-200
python3 "/home/phoenix/fujion/tools/prompt_weigh.py" claude-code
