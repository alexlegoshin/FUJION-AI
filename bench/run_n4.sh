#!/bin/bash
# N4: run_n4.sh <набор> <smoke|main|gen-hard a,b,c>  — счётчик :8090 + сетка агентов + отчёт. Продолжает с места обрыва.
source ~/fujion/bench/lib.sh; models-up >/dev/null || exit 1
export PATH=~/.local/bin:$PATH
N=$1; shift; R=$B/results/$N; mkdir -p $R
sed -i 's/\r$//' ~/fujion/models/llama-swap.yaml $B/*.py
systemctl is-active -q llama-swap || sudo -n systemctl start llama-swap
[ -f $R/grid.json ] || python3 $B/make_grid.py "$@" > $R/grid.json
pkill -f "bench/meter.py" 2>/dev/null; sleep 1
METER_LOGDIR=$R/meter python3 $B/meter.py 8090 > $R/meter.out 2>&1 & MP=$!
sleep 2; curl -sf 127.0.0.1:8090/_stats >/dev/null || { echo "счётчик не поднялся"; cat $R/meter.out; exit 1; }
# версии для manifest (повторяемость baseline)
python3 - $R <<'PY'
import json, subprocess, sys, hashlib, glob, os
R = sys.argv[1]; sh = lambda c: subprocess.run(c, shell=True, capture_output=True, text=True).stdout.strip()
tasks = {os.path.basename(d): hashlib.sha256(b"".join(open(f, "rb").read() for f in sorted(glob.glob(d + "/**/*", recursive=True)) if os.path.isfile(f))).hexdigest()[:12]
         for d in sorted(glob.glob("/home/phoenix/fujion/bench/tasks/*"))}
m = {"llama.cpp": sh("git -C ~/engines/llama.cpp rev-parse --short HEAD"), "llama-swap": sh("llama-swap --version 2>&1 | head -1"),
     "opencode": sh("opencode --version"), "claude": sh("claude --version"), "kimi": sh("~/.kimi-code/bin/kimi --version"),
     "prime": sh("prime-agent --version"), "hermes": sh("~/fujion/agents/hermes-agent/.venv/bin/hermes --version | head -1"),
     "fujion-ai": sh("git -C ~/fujion rev-parse --short HEAD"), "tasks_sha": tasks,
     "llama-swap.yaml_sha": hashlib.sha256(open("/home/phoenix/fujion/models/llama-swap.yaml", "rb").read()).hexdigest()[:12]}
json.dump(m, open(R + "/manifest.json", "w"), ensure_ascii=False, indent=1); print("manifest:", {k: v for k, v in m.items() if k != "tasks_sha"})
PY
python3 $B/run_agents.py $N $R/grid.json
kill $MP 2>/dev/null
python3 $B/report.py $N | tail -30
