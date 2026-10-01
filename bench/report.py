#!/usr/bin/env python3
"""report.py <набор> — таблицы по results/<набор>/runs.jsonl (агенты × модели) в Markdown: results/<набор>/report.md"""
import json, statistics as S, sys
from collections import defaultdict

name = sys.argv[1]
R = f"/home/phoenix/fujion/bench/results/{name}"
rows = [json.loads(l) for l in open(f"{R}/runs.jsonl")]
AG = ["opencode", "hermes", "kimi", "prime", "claude"]
med = lambda xs: S.median(xs) if xs else None


def wilson(k, n, z=1.96):
    """95 % интервал Уилсона для доли k/n (ТЗ §16: статистика, а не точки)"""
    if n == 0:
        return None
    p = k / n; d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d; h = z * ((p * (1 - p) / n + z * z / (4 * n * n)) ** 0.5) / d
    return max(0.0, c - h), min(1.0, c + h)


def frac(rs):
    k, n = sum(r["solved"] for r in rs), len(rs)
    if not n:
        return "—"
    lo, hi = wilson(k, n)
    return f"{k}/{n} ({lo * 100:.0f}–{hi * 100:.0f} %)"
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
    out.append(f"| {m} | " + " | ".join(frac(by[(m, a)]) for a in AG) + " |")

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

# --- 01.10: исходы, база, видимые тесты, мощность (по разбору Claude Chat) ---
import os, re, shutil, subprocess, tempfile
B = "/home/phoenix/fujion/bench"


def outcome(r):
    if "outcome" in r:
        return r["outcome"]
    if r["solved"]:
        return "solved"
    return "censored" if r["why"].startswith("таймаут") else ("false_done" if r["why"] == "сам завершил" else "stuck")


def seed_score(t):
    """балл скрытых тестов на НЕТРОНУТОМ проекте: от него и считать прогресс"""
    w = tempfile.mkdtemp()
    try:
        if os.path.isdir(f"{B}/tasks/{t}/seed"):
            shutil.copytree(f"{B}/tasks/{t}/seed", w, dirs_exist_ok=True)
        shutil.copy(f"{B}/tasks/{t}/hidden_test.py", w)
        o = subprocess.run(["timeout", "120", "python3", "-m", "unittest", "hidden_test"], cwd=w, capture_output=True, text=True)
        o = o.stdout + o.stderr
        n = int((re.search(r"Ran (\d+) test", o) or [0, 0])[1])
        bad = sum(int(x) for x in re.findall(r"(?:failures|errors)=(\d+)", o.strip().splitlines()[-1] if o.strip() else ""))
        return n - bad, n
    finally:
        shutil.rmtree(w, ignore_errors=True)


vis = {}
if os.path.exists(f"{R}/visible.jsonl"):
    vis = {json.loads(l)["cell"]: json.loads(l)["visible"] for l in open(f"{R}/visible.jsonl")}
vis_of = lambda r: r.get("visible") or vis.get(r["cell"], "?")
work = [r for r in rows if r["agent"] != "prime"]

out.append("\n## 6. Исходы (без prime): таймаут = цензура, не провал\n")
oc = defaultdict(int)
for r in work:
    oc[outcome(r)] += 1
known_fail = oc["false_done"] + oc["stuck"]
out.append(f"- решено {oc['solved']}, ложное «готово» {oc['false_done']}, застрял {oc['stuck']}, **не досчитано (таймаут) {oc['censored']}** — из {len(work)}")
if known_fail:
    out.append(f"- среди неудач с известным исходом ложное «готово» — **{oc['false_done']} из {known_fail}**")
fd = [r for r in work if outcome(r) == "false_done"]
vc = defaultdict(int)
for r in fd:
    vc[vis_of(r)] += 1
out.append(f"- что видел агент при ложном «готово» (его тесты в репозитории): зелёные {vc['green']}, красные {vc['red']}, тестов нет {vc['none']}, неизвестно {vc['?']}")
out.append("  → проверка «готово» по видимым агенту тестам поймала бы не больше " + str(vc['red'] + vc['none']) + f" из {len(fd)} (и то «тестов нет» — лишь повод их потребовать)")

out.append("\n## 7. База: балл нетронутого проекта (прогресс считать от него)\n")
out.append("| задача | нетронутый | медиана прогонов | решено |"); out.append("|---|---|---|---|")
for t in tasks:
    k, n = seed_score(t)
    rs = [r for r in rows if r["task"] == t and r["total"] > 0]
    out.append(f"| {t} | {k}/{n} | {fmt(med([r['passed'] for r in rs]))}/{rs[0]['total'] if rs else '—'} | {sum(r['solved'] for r in rows if r['task'] == t)}/{sum(1 for r in rows if r['task'] == t)} |")

out.append("\n## 8. Q6 против Q4 (без рассуждения, без prime): парный тест Мак-Немара\n")
key = {(r["agent"], r["task"], r["model"]): r["solved"] for r in work if r["mode"] == "nothink"}
pairs = [(a, t) for (a, t, m) in key if m == "omni-q6" and (a, t, "omni-q4") in key]
b6 = sum(key[(a, t, "omni-q6")] and not key[(a, t, "omni-q4")] for a, t in pairs)
b4 = sum(key[(a, t, "omni-q4")] and not key[(a, t, "omni-q6")] for a, t in pairs)
if pairs:
    from math import comb
    n = b6 + b4; p = min(1.0, 2 * sum(comb(n, i) for i in range(min(b6, b4) + 1)) / 2 ** n) if n else 1.0
    out.append(f"- пар {len(pairs)}; решено Q6 {sum(key[(a, t, 'omni-q6')] for a, t in pairs)}, Q4 {sum(key[(a, t, 'omni-q4')] for a, t in pairs)}; "
               f"расходятся {n} ({n / len(pairs) * 100:.0f} %): лучше Q6 {b6}, лучше Q4 {b4}; точный p = {p:.2f}")

out.append("\n## 9. Что эти данные способны различить\n")
cells = [len(v) for v in by.values() if v]
nc = int(med(cells)) if cells else 0
if nc:
    mdd = (1.96 + 0.84) * (2 * 0.25 / nc) ** 0.5
    out.append(f"- прогонов на клетку (медиана) {nc} → при α = 0.05 и мощности 80 % клетки различимы, только если доли расходятся на ~{min(100, mdd * 100):.0f} пп и больше.")
out.append("- Формулировка: «разницы такого размера не обнаружено», а не «равны». Сравнивать не клетки попарно, а одну модель на всех данных "
           "(логистическая регрессия «решено ~ фактор + агент + задача»).")

open(f"{R}/report.md", "w").write("\n".join(out) + "\n")
print("\n".join(out[:40])); print(f"... → {R}/report.md")
