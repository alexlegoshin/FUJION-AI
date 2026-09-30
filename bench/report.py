#!/usr/bin/env python3
"""report.py <набор> — таблицы по results/<набор>/runs.jsonl (агенты × модели) в Markdown: results/<набор>/report.md"""
import json, statistics as S, sys
from collections import defaultdict

name = sys.argv[1]
R = f"/home/phoenix/fujion/bench/results/{name}"
rows = [json.loads(l) for l in open(f"{R}/runs.jsonl")]
AG = ["opencode", "hermes", "kimi", "prime", "claude"]
med = lambda xs: S.median(xs) if xs else None
fmt = lambda x, d=0: "—" if x is None else (f"{x:.{d}f}" if isinstance(x, float) else str(x))

by = defaultdict(list)
for r in rows:
    by[(r["model"] + ("+думает" if r["mode"] == "think" else ""), r["agent"])].append(r)
models = sorted({k[0] for k in by}, key=lambda m: ["omni-q6", "omni-q4", "omni-q4+думает", "gen"].index(m) if m in ["omni-q6", "omni-q4", "omni-q4+думает", "gen"] else 9)
out = [f"# Стенд агентов «{name}» — {len(rows)} прогонов\n",
       "Решено = все скрытые тесты задачи пройдены. Время — медиана по прогонам клетки. Префилл/генерация — время модели, «агент» — всё остальное (запуск, инструменты, паузы между запросами).\n"]

out.append("## 1. Решаемость (решено / прогонов)\n")
out.append("| модель \\ агент | " + " | ".join(AG) + " |"); out.append("|---" * (len(AG) + 1) + "|")
for m in models:
    out.append(f"| {m} | " + " | ".join(f"{sum(r['solved'] for r in by[(m, a)])}/{len(by[(m, a)])}" if by[(m, a)] else "—" for a in AG) + " |")

out.append("\n## 2. Медианное время прогона, с\n")
out.append("| модель \\ агент | " + " | ".join(AG) + " |"); out.append("|---" * (len(AG) + 1) + "|")
for m in models:
    out.append(f"| {m} | " + " | ".join(fmt(med([r['wall'] for r in by[(m, a)]])) for a in AG) + " |")

out.append("\n## 3. Куда уходит время (медианы по всем задачам, с): префилл / генерация / агент · запросов · промпт первого запроса · доля кэша\n")
out.append("| модель | агент | префилл | генерация | агент | запросов | промпт-1, ток | кэш, % | вызовов инстр. | застреваний |")
out.append("|---|---|---|---|---|---|---|---|---|---|")
for m in models:
    for a in AG:
        rs = by[(m, a)]
        if not rs:
            continue
        cache = [r["cached_tokens"] / max(1, r["cached_tokens"] + r["prompt_tokens"]) * 100 for r in rs]
        out.append(f"| {m} | {a} | {fmt(med([r['prefill_s'] for r in rs]))} | {fmt(med([r['gen_s'] for r in rs]))} | {fmt(med([r['agent_s'] for r in rs]))} | "
                   f"{fmt(med([r['requests'] for r in rs]))} | {fmt(med([r['first_prompt'] or 0 for r in rs]))} | {fmt(med(cache))} | "
                   f"{fmt(med([r['tool_calls'] for r in rs]))} | {sum('застрял' in r['why'] for r in rs)} |")

out.append("\n## 4. По задачам (решено / прогонов, все модели)\n")
tasks = sorted({r["task"] for r in rows})
out.append("| задача \\ агент | " + " | ".join(AG) + " |"); out.append("|---" * (len(AG) + 1) + "|")
for t in tasks:
    cell = lambda a: [r for r in rows if r["task"] == t and r["agent"] == a]
    out.append(f"| {t} | " + " | ".join(f"{sum(r['solved'] for r in cell(a))}/{len(cell(a))}" if cell(a) else "—" for a in AG) + " |")

out.append("\n## 5. Сбои (не решено: причина)\n")
for r in rows:
    if not r["solved"]:
        out.append(f"- {r['cell']}: {r['passed']}/{r['total']}, {r['why']}, {r['wall']:.0f} с, запросов {r['requests']}, ошибок API {r['errors']}")
open(f"{R}/report.md", "w").write("\n".join(out) + "\n")
print("\n".join(out[:40])); print(f"... → {R}/report.md")
