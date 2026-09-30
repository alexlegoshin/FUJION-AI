#!/bin/bash
# Базовая батарея (без агента): run_battery.sh <модель:режим ...>
source ~/fujion/bench/lib.sh; models-up >/dev/null || exit 1
sed -i 's/\r$//' $B/battery.py
systemctl is-active -q llama-swap || sudo -n systemctl start llama-swap
python3 $B/battery.py "$@"
