#!/bin/bash
echo "--- uptime/mem"; uptime; free -m | sed -n 2p
echo "--- /mnt/models"; mountpoint /mnt/models || echo "НЕ смонтирован"
ls -la /mnt/models/image/sdxl/ /mnt/models/image/qwen-image/ 2>&1 | head -40
echo "--- логи"; ls -la /tmp/*.log 2>/dev/null | head
echo "--- ~/fujion/comfy"; ls ~/fujion/comfy | head -30
echo "--- процессы"; ps aux | grep -E "llama|ComfyUI|curl|hf_get|civitai|media_jobs" | grep -v grep | head