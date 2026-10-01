#!/usr/bin/env python3
"""ratings_report.py [журнал.db] — оценки человека (кнопки ЦУП) из журнала Диспетчера → для анализа:
  docs/ratings/ratings.csv  — все оценки со связкой (агент, модель, рассуждение, форма, ступень, база, политика, ход)
  docs/ratings/summary.md   — доля успеха (справилась + нормально) с интервалом Уилсона по связкам и по ступеням.
Оценки в журнале не удаляются никогда; отчёт пересобирается целиком."""
import csv, os, sqlite3, sys, time

DB = sys.argv[1] if len(sys.argv) > 1 else "/home/phoenix/fujion/dispatcher/journal.db"
OUT = "/home/phoenix/fujion/docs/ratings"


def wilson(k, n, z=1.96):
    if not n:
        return "—"
    p = k / n; d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d; h = z * ((p * (1 - p) / n + z * z / (4 * n * n)) ** 0.5) / d
    return f"{max(0, c - h) * 100:.0f}–{min(1, c + h) * 100:.0f} %"


db = sqlite3.connect(DB)
try:
    cur = db.execute("SELECT * FROM ratings ORDER BY id")
except sqlite3.OperationalError:
    sys.exit("оценок ещё нет")
cols = [d[0] for d in cur.description]
rows = [dict(zip(cols, r)) for r in cur.fetchall()]
os.makedirs(OUT, exist_ok=True)
with open(f"{OUT}/ratings.csv", "w", newline="", encoding="utf-8") as f:
    w = csv.DictWriter(f, fieldnames=cols); w.writeheader(); w.writerows(rows)


def table(keys, title):
    g = {}
    for r in rows:
        k = tuple(r.get(x) for x in keys)
        d = g.setdefault(k, {"good": 0, "ok": 0, "bad": 0})
        d[r["verdict"]] = d.get(r["verdict"], 0) + 1
    out = [f"## {title}\n", "| " + " | ".join(keys) + " | оценок | справилась | нормально | не справилась | успех (95 %) |",
           "|" + "---|" * (len(keys) + 5)]
    for k, d in sorted(g.items(), key=lambda x: -sum(x[1].values())):
        n = d["good"] + d["ok"] + d["bad"]
        out.append("| " + " | ".join("—" if v is None else str(v) for v in k) +
                   f" | {n} | {d['good']} | {d['ok']} | {d['bad']} | {(d['good'] + d['ok']) / n * 100:.0f} % ({wilson(d['good'] + d['ok'], n)}) |")
    return "\n".join(out) + "\n"


md = [f"# Оценки человека — {len(rows)} шт. (на {time.strftime('%d.%m.%Y %H:%M')})\n",
      "Успех = «справилась» + «нормально». Интервал Уилсона 95 %: при малом числе оценок он широкий — выводы только по нему.\n",
      table(["agent", "model", "think", "form"], "По связкам агент × модель × рассуждение × форма"),
      table(["rung_label"], "По ступеням лестницы"),
      table(["agent"], "По агентам"),
      table(["policy"], "По политикам")]
open(f"{OUT}/summary.md", "w", encoding="utf-8").write("\n".join(md))
print(f"оценок {len(rows)} → {OUT}/ratings.csv, {OUT}/summary.md")
