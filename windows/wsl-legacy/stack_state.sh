#!/bin/bash
echo "--- cup_stack.log"; tail -30 /tmp/cup_stack.log
echo "--- mount"; mountpoint /mnt/models
echo "--- процессы"; pgrep -fa 'fujion-holder|llama-swap|dispatcher|web.py|bridge' | cut -c1-150
echo "--- порты"; ss -ltn | grep -E ':(7000|7010|8080|8090|8188)\b'
echo "--- файлы"; ls -la /mnt/models/image/sdxl/ /mnt/models/image/qwen-image/ 2>&1 | head -40