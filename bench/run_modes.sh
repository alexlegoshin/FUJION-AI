#!/bin/bash
# A3-lite, часть 2: агентные задачи через opencode в разных режимах. Использование: run_modes.sh "q6:think06 q6:think035 q6:nothink q4:think06 q4:nothink" [задачи]
source "/home/phoenix/fujion/bench/lib.sh"
models-up || { echo "нет диска моделей"; exit 1; }
CONFIGS=${1:-"q6:think06 q6:think035 q6:nothink q4:think06 q4:nothink"}
TASKS=${2:-"t1_script t2_oop t3_bugfix"}
RJ="$B/results/modes_$(date +%Y%m%d_%H%M).jsonl"
# opencode ходит на :8080 — стенд временно подменяет baseURL на свой порт через отдельный конфиг
export OPENCODE_CONFIG=/tmp/oc_bench.json
cat > $OPENCODE_CONFIG <<J
{ "\$schema": "https://opencode.ai/config.json", "autoupdate": false, "share": "disabled", "model": "bench/omnicoder-9b",
  "provider": { "bench": { "npm": "@ai-sdk/openai-compatible", "name": "bench", "options": { "baseURL": "http://127.0.0.1:$PORT/v1" },
    "models": { "omnicoder-9b": { "name": "OmniCoder bench", "limit": { "context": 32768, "output": 8192 } } } } } }
J
for cfg in $CONFIGS; do
  m=${cfg%%:*}; mode=${cfg##*:}; SL=/tmp/srv_${m}_${mode}.log
  start_server $m 32768 $mode "$SL" || { echo "$cfg: сервер не поднялся"; continue; }
  for t in $TASKS; do
    W=~/workspaces/bench-runs/$(date +%H%M%S)_${m}_${mode}_$t; mkdir -p "$W"; cp -r "$B/tasks/$t/seed/." "$W/" 2>/dev/null
    n0=$(wc -l < "$SL"); PEAK=/tmp/peak_$$; echo "0 0" > $PEAK
    ( while :; do v=$(vram_mib); g=$(gpu_temp); read pv pg < $PEAK; echo "$(( v>pv ? v : pv )) $(( g>pg ? g : pg ))" > $PEAK; sleep 2; done ) & MON=$!
    t0=$(date +%s)
    (cd "$W" && timeout ${TASK_TIMEOUT:-600} opencode run -m bench/omnicoder-9b "$(cat "$B/tasks/$t/prompt.txt")" > "$W/.opencode.log" 2>&1); rc=$?
    dt=$(( $(date +%s)-t0 )); kill $MON 2>/dev/null; read vpk gpk < $PEAK
    cp "$B/tasks/$t/hidden_test.py" "$W/"; hid=$(cd "$W" && timeout 120 python3 -m unittest hidden_test 2>&1 | tail -3 | tr '\n' ' ')
    tail -n +$((n0+1)) "$SL" > /tmp/seg.log
    python3 - "$RJ" "$m" "$mode" "$t" "$rc" "$dt" "$vpk" "$gpk" "$hid" "$W" <<'PY'
import sys, re, json
rj, m, mode, t, rc, dt, vpk, gpk, hid, w = sys.argv[1:]
seg = open("/tmp/seg.log", errors="ignore").read()
gen = [(float(a), int(b)) for a, b in re.findall(r"\s eval time =\s*([\d.]+) ms /\s*(\d+) tokens", seg)]
pp = [(float(a), int(b)) for a, b in re.findall(r"prompt eval time =\s*([\d.]+) ms /\s*(\d+) tokens", seg)]
ran = re.search(r"Ran (\d+) test", hid); total = int(ran.group(1)) if ran else 0
f = re.search(r"failures=(\d+)", hid); e = re.search(r"errors=(\d+)", hid)
bad = (int(f.group(1)) if f else 0) + (int(e.group(1)) if e else 0)
passed = total - bad if total else 0
if total == 0 and "Error" in hid: total, passed = -1, 0
r = dict(model=m, mode=mode, task=t, rc=int(rc), timeout=int(rc) == 124, sec=int(dt), requests=len(pp),
         gen_tokens=sum(b for _, b in gen), gen_tps=round(sum(b for _, b in gen) / max(1e-9, sum(a for a, _ in gen) / 1000), 1),
         prompt_tokens=sum(b for _, b in pp), hidden_passed=passed, hidden_total=total, vram_peak_mib=int(vpk), gpu_peak_c=int(gpk),
         budget_hits=len(re.findall(r"budget", seg, re.I)), workspace=w)
open(rj, "a").write(json.dumps(r, ensure_ascii=False) + "\n")
print(f"{m}:{mode:9} {t:10} скрытые {passed}/{total}  {int(dt):4d} с  запросов {len(pp):3d}  вывод {r['gen_tokens']:6d} ток  {r['gen_tps']} ток/с  VRAM {vpk}  GPU {gpk}°C{'  ТАЙМАУТ' if r['timeout'] else ''}")
PY
  done
  stop_server
done
echo "результат: $RJ"
