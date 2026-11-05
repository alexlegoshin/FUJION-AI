#!/bin/bash
echo "=== стенд генералиста (рабочие папки)"; ls ~/workspaces/bench-runs | grep gen
python3 ~/fujion/bench/rescore.py 2>/dev/null | grep gen
echo "=== что крутится"; ps -eo pid,etimes,pcpu,rss,args --sort=-pcpu | grep -E 'llama-server|opencode run|curl -fL' | grep -v grep | awk '{printf "%s  %dмин  CPU %s%%  RAM %dМБ  %s\n",$1,$2/60,$3,$4/1024,substr($0,index($0,$5),70)}'
echo "=== загрузки"; ls -la ~/models-c/*/ | awk 'NR>1{printf "  %s %.1f ГБ\n",$NF,$5/1e9}'; ls -la /mnt/models/llm | awk 'NR>3{printf "  %s %.1f ГБ\n",$NF,$5/1e9}'
echo "=== память/GPU"; free -g | awk 'NR==2{print "  RAM WSL: занято "$3" ГБ, кэш "$6" ГБ, всего "$2}'; nvidia-smi --query-gpu=utilization.gpu,memory.used,power.draw,temperature.gpu,fan.speed --format=csv,noheader -i 0
