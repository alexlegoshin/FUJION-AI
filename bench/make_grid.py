#!/usr/bin/env python3
"""Сетки стенда N4 (baseline v1). make_grid.py <smoke|main|gen-hard <агент,агент,агент>> > grid.json
main — порядок: A omni-q6 без рассужд. → B omni-q4 без → C omni-q4 с рассужд. → D генералист × все агенты × t1–t3 → F повтор omni-q6.
Внутри блока: задача снаружи, агенты внутри (агенты сравниваются в одинаковых условиях подряд)."""
import json, sys

AGENTS = ["opencode", "hermes", "kimi", "prime", "claude"]
T17 = ["t1_script", "t2_oop", "t3_bugfix", "t4_refactor", "t5_parser", "t6_twobugs", "t7_navigate"]


def block(model, mode, tasks, agents=AGENTS, rep=1):
    return [dict(agent=a, model=model, mode=mode, task=t, rep=rep) for t in tasks for a in agents]


kind = sys.argv[1]
if kind == "smoke":
    g = block("omni-q6", "nothink", ["t1_script"])
elif kind == "main":
    g = (block("omni-q6", "nothink", T17) + block("omni-q4", "nothink", T17) + block("omni-q4", "think", T17)
         + block("gen", "nothink", ["t1_script", "t2_oop", "t3_bugfix"]) + block("omni-q6", "nothink", T17, rep=2))
elif kind == "gen-hard":
    g = block("gen", "nothink", ["t5_parser", "g1_kvstore", "g2_vision"], sys.argv[2].split(","))
else:
    sys.exit("smoke | main | gen-hard a,b,c")
json.dump(g, sys.stdout, ensure_ascii=False, indent=0)
print(f"клеток: {len(g)}", file=sys.stderr)
