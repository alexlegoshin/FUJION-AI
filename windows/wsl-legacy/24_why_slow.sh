#!/bin/bash
# Почему генералист на стенде 1.6 ток/с вместо 6: флаги, VRAM, чтение с диска, CPU. Только чтение.
p=$(pgrep -f 'llama-server -m /mnt/models/llm/qwen3.6' | head -1)
echo "== флаги"; tr '\0' ' ' < /proc/$p/cmdline; echo
echo "== llama-swap"; systemctl is-active llama-swap; curl -s 127.0.0.1:8080/running 2>/dev/null | head -c 300; echo
echo "== GPU"; nvidia-smi --query-gpu=memory.used,utilization.gpu,power.draw --format=csv,noheader
echo "== RSS сервера / файловый кэш"; grep -E 'VmRSS|RssFile' /proc/$p/status
echo "== vmstat 1с x5 (bi = чтение с диска КБ/с)"; vmstat 1 5
echo "== топ CPU"; top -bn1 | head -15 | tail -9
echo "== страж кэша"; journalctl -u fujion-cache-guard --no-pager -n 3 2>/dev/null | tail -3
