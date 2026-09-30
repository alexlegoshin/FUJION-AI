#!/bin/bash
# Замер «сколько весит»: диск Linux, RAM, видеопамять
echo "== $(date '+%H:%M:%S') $1"
df -h / | awk 'NR==2{print "  Linux /: занято "$3" из "$2" (свободно "$4")"}'
[ -d /mnt/models ] && df -h /mnt/models | awk 'NR==2{print "  /mnt/models: занято "$3" из "$2}'
free -g | awk '/Mem:/{print "  RAM Linux: занято "$3" ГБ, кэш "$6" ГБ, всего "$2" ГБ"}'
nvidia-smi --query-gpu=index,name,memory.used,memory.total --format=csv,noheader | sed 's/^/  GPU /'
