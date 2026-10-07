#!/bin/bash
export PATH=~/.local/bin:$PATH; cd /home/phoenix/fujion/agents/hermes-agent
# 07.10: --extra mcp — без пакета mcp hermes молча не подключает MCP-серверы (мост к Windows у hermes не работал с 01.10)
t0=$(date +%s); uv sync --frozen --extra mcp > /tmp/hermes_sync.log 2>&1 || { tail -15 /tmp/hermes_sync.log; exit 1; }
.venv/bin/python -c 'import mcp' || { echo "НЕТ пакета mcp — мост к Windows не подключится"; exit 1; }
echo "uv sync: $(( $(date +%s)-t0 )) с, .venv $(du -sh .venv | cut -f1)"
.venv/bin/hermes --help 2>&1 | head -40
