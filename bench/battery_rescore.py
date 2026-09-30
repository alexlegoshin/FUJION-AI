#!/usr/bin/env python3
"""battery_rescore.py <battery_*.jsonl ...> — пересчёт после правки проверки «ошибки» (30.09) + сводка по модели/режиму.
Пишет рядом *_rescored.jsonl; исходник не трогает."""
import json, re, sys
from collections import defaultdict

RX = r"(?=.*надел)(?=.*пош[её]л)(?=.*(по-быстрому|быстро|поскорее|поспешно|скорее))"
for fn in sys.argv[1:]:
    rows = [json.loads(l) for l in open(fn)]
    for r in rows:
        if r["name"] == "ошибки":
            r["ok"] = bool(re.search(RX, r["answer"].lower(), re.S))
    out = fn.replace(".jsonl", "_rescored.jsonl")
    open(out, "w").write("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows))
    agg = defaultdict(list)
    for r in rows:
        agg[(r["model"], r["mode"])].append(r)
    for (m, mode), rs in agg.items():
        by = defaultdict(list)
        for r in rs:
            by[r["kind"]].append(r["ok"])
        print(f"{m:10} {mode:7} ИТОГО {sum(r['ok'] for r in rs):2}/{len(rs)} | " + " · ".join(f"{k} {sum(v)}/{len(v)}" for k, v in by.items())
              + f" | {sum(r['sec'] for r in rs):.0f} с, вывод {sum(r['gen_tokens'] or 0 for r in rs)} ток")
    print("→", out)
