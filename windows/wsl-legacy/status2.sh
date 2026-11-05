#!/bin/bash
echo "стенд генералиста:"; ls ~/workspaces/bench-runs | grep gen | sed 's/^/  /'
python3 ~/fujion/bench/rescore.py 2>/dev/null | grep gen | sed 's/^/  /'
echo "загрузки:"; for f in ~/models-c/*/*.gguf /mnt/models/llm/*.gguf; do printf '  %-60s %6.1f ГБ\n' "$(basename $f)" $(echo "$(stat -c %s $f)/1000000000" | bc -l); done
tail -3 "/mnt/e/Documents/Claude Code/_outside/wsl/18_llm_download.log" | sed 's/^/  /'
tail -2 /var/log/fujion-cache-guard.log 2>/dev/null | sed 's/^/  кэш: /'
