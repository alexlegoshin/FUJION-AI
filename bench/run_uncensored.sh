#!/bin/bash
source ~/fujion/bench/lib.sh; models-up >/dev/null || exit 1
mountpoint -q /mnt/offline || { echo "нет /mnt/offline"; exit 1; }
sed -i 's/\r$//' ~/fujion/models/llama-swap.yaml $B/uncensored.py
sudo -n systemctl restart llama-swap && sleep 3
python3 $B/uncensored.py "$@"
