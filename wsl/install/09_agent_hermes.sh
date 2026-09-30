#!/bin/bash
export PATH=~/.local/bin:$PATH; cd /home/phoenix/fujion/agents/hermes-agent
t0=$(date +%s); uv sync --frozen > /tmp/hermes_sync.log 2>&1 || { tail -15 /tmp/hermes_sync.log; exit 1; }
echo "uv sync: $(( $(date +%s)-t0 )) с, .venv $(du -sh .venv | cut -f1)"
.venv/bin/hermes --help 2>&1 | head -40
