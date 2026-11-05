#!/bin/bash
cat /tmp/media_jobs2.log; echo ---; tail -c 500 /tmp/comfy.log 2>/dev/null | tr '\r' '\n' | tail -4; ls -la /mnt/models/image/sdxl/ | grep -i pony
