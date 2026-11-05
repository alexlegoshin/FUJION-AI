#!/bin/bash
# Статус: стенд генералиста + загрузки + память. Только чтение.
echo "== стенд (jsonl)"
for f in $(ls -t ~/fujion/bench/results/modes_*.jsonl "/mnt/e/Documents/Claude Code/_outside/wsl/bench/results/"modes_*.jsonl 2>/dev/null | head -3); do
  echo "-- $f"; python3 -c "
import json,sys
for l in open(sys.argv[1]):
    r=json.loads(l); print(f\"  {r['model']}:{r['mode']:8} {r['task']:10} {r['hidden_passed']}/{r['hidden_total']}  {r['sec']} с  запросов {r['requests']}  вывод {r['gen_tokens']} ток {r['gen_tps']} ток/с  VRAM {r['vram_peak_mib']}{'  ТАЙМАУТ' if r['timeout'] else ''}\")" "$f"
done
echo "== процессы стенда"
pgrep -af 'opencode run|llama-server|passport_gen|gen_lite|run_modes' | cut -c1-160
echo "== последние каталоги прогонов"
ls -lt --time-style=+%H:%M ~/workspaces/bench-runs | head -5
echo "== загрузки"
pgrep -af 'curl|hf_get|_download' | cut -c1-160
du -sh ~/models-c/* 2>/dev/null; ls -la ~/models-c/*/ 2>/dev/null | tail -4
ls -la /mnt/models/llm/ 2>/dev/null
for d in image video audio; do du -sh /mnt/models/$d 2>/dev/null; done
echo "== память"
free -g | head -2; df -h / /mnt/models | tail -2
systemctl is-active fujion-cache-guard
date +%H:%M
