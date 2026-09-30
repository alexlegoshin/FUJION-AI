#!/bin/bash
# Очередь после основной сетки: gen-hard (3 лучших агента по блоку omni-q6) → батарея с рассуждением → отчёты.
B=~/fujion/bench; R=$B/results
while pgrep -f 'run_agents.py baseline-v1' >/dev/null; do sleep 60; done
echo "== сетка baseline-v1 закончилась $(date +%T)"
BEST=$(python3 - <<'PY'
import json, statistics as S
from collections import defaultdict
rows = [json.loads(l) for l in open("/home/phoenix/fujion/bench/results/baseline-v1/runs.jsonl")]
by = defaultdict(list)
for r in rows:
    if r["model"] == "omni-q6" and r["mode"] == "nothink":
        by[r["agent"]].append(r)
rank = sorted(by, key=lambda a: (-sum(r["solved"] for r in by[a]), S.median([r["wall"] for r in by[a]])))
print(",".join(rank[:3]))
PY
)
echo "== лучшие агенты на omni-q6: $BEST → gen-hard"
bash $B/run_n4.sh gen-hard gen-hard "$BEST"
echo "== батарея с рассуждением $(date +%T)"
bash $B/run_battery.sh omni-q6:think omni-q4:think gen:think free-qwen:think free-gemma:think
python3 $B/battery_rescore.py $(ls -t $R/battery_*.jsonl | grep -v rescored | head -2)
python3 $B/report.py baseline-v1 > /dev/null; python3 $B/report.py gen-hard > /dev/null
echo "== очередь закончена $(date +%T)"
