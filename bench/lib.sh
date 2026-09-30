#!/bin/bash
# Общие функции стенда FUJION. Модели — /mnt/models/llm, сервер — llama.cpp, порт стенда 8081 (не мешает :8080).
# CUDA: только TITAN (GTX 960 — sm_52, под неё не собрано → падение «current device: 1»). profile.d читает только login-shell — грузим явно.
. /etc/profile.d/cuda.sh; export CUDA_VISIBLE_DEVICES=0
B="/home/phoenix/fujion/bench"
S=/home/phoenix/engines/llama.cpp/build/bin/llama-server
PORT=8081
declare -A MODEL=( [q4]=/mnt/models/llm/omnicoder-9b-q4_k_m.gguf [q6]=/mnt/models/llm/omnicoder-9b-q6_k.gguf [gen]=/mnt/models/llm/qwen3.6-35b-a3b-ud-q4_k_m.gguf )
# доп. флаги модели (генералист: эксперты первых N слоёв — в RAM; N подбирается gen_probe.sh)
# -t 6: 30.09 замер — при 8 потоках одно занятое ядро (агент) роняет вывод 12 -> 2.4 ток/с, при 6 держится 11.5–13
declare -A XFLAGS=( [gen]="--n-cpu-moe ${GEN_NCPUMOE:-27} -t ${GEN_THREADS:-6} -b 2048 -ub 2048" )
declare -A MODE=(
  [think06]="--temp 0.6 --top-p 0.95 --top-k 20 --min-p 0 --presence-penalty 0 --reasoning-budget 4096"
  [think035]="--temp 0.35 --top-p 0.95 --top-k 20 --min-p 0 --presence-penalty 0 --reasoning-budget 4096"
  [nothink]="--reasoning off --temp 0.7 --top-p 0.8 --top-k 20 --min-p 0 --presence-penalty 1.5"
)

# start_server <q4|q6> <ctx> <mode> <log> [доп. флаги] -> SP, возврат 0 если поднялся
start_server() {
  local m=$1 ctx=$2 mode=$3 log=$4; shift 4
  $S -m "${MODEL[$m]}" -c "$ctx" -ngl 99 -fa on -np 1 --jinja --host 127.0.0.1 --port $PORT ${MODE[$mode]} ${XFLAGS[$m]} "$@" > "$log" 2>&1 &
  SP=$!
  for i in $(seq 180); do
    curl -sf http://127.0.0.1:$PORT/health >/dev/null && return 0
    kill -0 $SP 2>/dev/null || return 1
    sleep 1
  done
  return 1
}
stop_server() { [ -n "$SP" ] && kill $SP 2>/dev/null; wait $SP 2>/dev/null; SP=; sleep 2; }
vram_mib() { nvidia-smi --query-gpu=memory.used --format=csv,noheader,nounits -i 0 | tr -d ' '; }
gpu_temp() { nvidia-smi --query-gpu=temperature.gpu --format=csv,noheader,nounits -i 0 | tr -d ' '; }

# сколько видеопамяти Windows вынесла в общую (RAM) — признак тихого переполнения
shared_mib() { /mnt/c/Windows/System32/WindowsPowerShell/v1.0/powershell.exe -NoProfile -Command "[int](((Get-Counter '\GPU Adapter Memory(*)\Shared Usage').CounterSamples | Measure-Object CookedValue -Sum).Sum/1MB)" 2>/dev/null | tr -d '\r'; }
