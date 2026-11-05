#!/bin/bash
cd ~; echo "=== ~ (phoenix)"; ls -la | grep -v '^total' | awk '{print $1, $NF}' | column -t | head -40
echo "=== размеры"; du -sh ~/* ~/.[a-z]* 2>/dev/null | sort -h | tail -25
echo "=== ~/src"; ls ~/src; echo "=== ~/.local/bin"; ls -la ~/.local/bin | awk 'NR>1{print $NF, $(NF-2)}' | column -t
echo "=== /mnt/models"; find /mnt/models -maxdepth 2 | sort
echo "=== ~/models-c"; find ~/models-c -maxdepth 2 2>/dev/null
echo "=== работает сейчас"; ps -eo pid,pcpu,rss,args --sort=-pcpu | grep -E 'llama|opencode|curl|bench|download' | grep -v grep | cut -c1-140
echo "=== systemd"; systemctl list-units --type=service --no-pager 2>/dev/null | grep -E 'llama|relief|fujion' 
