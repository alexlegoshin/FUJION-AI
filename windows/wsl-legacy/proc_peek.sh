#!/bin/bash
ps -eo pid,etimes,stat,pcpu,cmd | grep -E 'hf_get|curl|sha256|media_jobs2|run_comfy|main.py|comfy' | grep -v grep | cut -c1-170
free -m | sed -n 2p; cat /tmp/media_jobs2.log | tail -3
