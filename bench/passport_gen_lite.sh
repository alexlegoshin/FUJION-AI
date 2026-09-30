#!/bin/bash
# N1: лёгкий стенд генералиста — 3 задачи без рассуждения + баг с рассуждением. Потом rescore.
B="/home/phoenix/fujion/bench"
install -m 644 "/home/phoenix/fujion/models/llama-swap.yaml" ~/.config/llama-swap/config.yaml; sed -i 's/\r$//' ~/.config/llama-swap/config.yaml
export TASK_TIMEOUT=1500
bash "$B/run_modes.sh" "gen:nothink" "t1_script t2_oop t3_bugfix"
bash "$B/run_modes.sh" "gen:think06" "t3_bugfix"
python3 "$B/rescore.py" | grep gen