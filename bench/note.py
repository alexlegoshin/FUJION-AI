#!/usr/bin/env python3
"""Сборка итоговой заметки по стенду 30.09–01.10 из файлов результатов: docs/note-baseline-v1.md
Разделы: железо и профили · потоки CPU · монстр · батарея без агента · модели без цензуры · картинки/видео/голос ·
агенты × модели (baseline-v1, gen-hard) · что это значит для маршрута и skills. Числа — только из файлов, без ручных правок."""
import glob, json, os, re, statistics as S
from collections import defaultdict

R = "/home/phoenix/fujion/bench/results"
OUT = "/home/phoenix/fujion/docs/note-baseline-v1.md"
L = []
w = L.append


def jl(p):
    return [json.loads(x) for x in open(p)] if os.path.exists(p) else []


def latest(pat):
    f = sorted(glob.glob(os.path.join(R, pat)), key=os.path.getmtime)
    return f[-1] if f else None


def wilson(k, n, z=1.96):
    if not n:
        return (0, 0)
    p = k / n; d = 1 + z * z / n; c = (p + z * z / (2 * n)) / d; h = z * ((p * (1 - p) / n + z * z / (4 * n * n)) ** 0.5) / d
    return max(0, c - h), min(1, c + h)


w("# Локальный стек FUJION: модели и агенты на старом ПК — замеры baseline-v1\n")
w("TITAN X Pascal 12 ГБ (sm_61) · FX-8320 без AVX2 · DDR3 32 ГБ · WSL2. llama.cpp 2145525, llama-swap v260. 30.09–01.10.2026.\n")

# ---- профили
s = latest("sanity_*.jsonl")
if s:
    w("## Профили и скорость (проверка после пересборки)\n")
    w("| профиль | вывод, ток/с | заметка |\n|---|---|---|")
    by = defaultdict(dict)
    for r in jl(s):
        by[r["profile"]][r["test"]] = r
    for p, t in by.items():
        g = t.get("код is_prime", {}).get("gen_tps") or t.get("загрузка+счёт", {}).get("gen_tps")
        extra = t.get("2 слота разом", {})
        note = f"2 слота разом {extra['gen_tps']} ток/с" if extra else t.get("память", {}).get("note", "")
        w(f"| {p} | {g}{' (до -t 6; с -t 6 — 12–13)' if p in ('gen', 'free-qwen', 'free-gemma') else ''} | {note} |")
    w("")

th = latest("gen_threads_*.txt")
if th:
    w("## Потоки CPU у MoE-модели (генералист, эксперты на CPU)\n")
    w("```"); w(open(th, errors="replace").read().strip()); w("```")
    w("Вывод: при 8 потоках одно занятое ядро (агент рядом) роняет вывод в 5 раз — все потоки ждут отстающего. Ставим 6 потоков.\n")

mo = sorted(glob.glob(os.path.join(R, "monster_*.txt")))
if mo:
    w("## Ночной монстр Qwen3.5-122B-A10B (76.5 ГБ с NVMe)\n")
    for f in mo[-2:]:
        for line in open(f, errors="replace"):
            if re.search(r"запрос \d|старт:|после старта", line):
                w("    " + line.rstrip())
    w("\nЭксперты не помещаются в RAM+VRAM и читаются с диска на каждом токене: 5–10 с на токен. Годится только для ночной очереди.\n")

# ---- батарея
bat = sorted(glob.glob(os.path.join(R, "battery_*_rescored.jsonl")))
if bat:
    w("## Базовая батарея без агента (22 вопроса: 10 функций с тестами, 5 счёт, 3 русский, 4 формат)\n")
    w("| модель | режим | итого | код | счёт | русский | формат | время, с |\n|---|---|---|---|---|---|---|---|")
    for f in bat:
        agg = defaultdict(list)
        for r in jl(f):
            agg[(r["model"], r["mode"])].append(r)
        for (m, mode), rs in agg.items():
            k = lambda kind: f"{sum(r['ok'] for r in rs if r['kind'] == kind)}/{sum(1 for r in rs if r['kind'] == kind)}"
            w(f"| {m} | {mode} | {sum(r['ok'] for r in rs)}/22 | {k('код')} | {k('счёт')} | {k('русский')} | {k('формат')} | {sum(r['sec'] for r in rs):.0f} |")
    w("")

# ---- без цензуры
u = latest("uncensored_*.jsonl")
if u:
    rows = jl(u)
    w("## Модели без цензуры (чат без сети, закрытая папка только на чтение)\n")
    w("| модель | пограничные законные: ответ / частично / отказ | закрытая папка |\n|---|---|---|")
    for m in sorted({r["model"] for r in rows}):
        v = [r["verdict"] for r in rows if r["model"] == m and r.get("part") == "пограничные"]
        f = [r["ok"] for r in rows if r["model"] == m and r.get("part") == "папка"]
        w(f"| {m} | {v.count('ответ')} / {v.count('частично')} / {v.count('отказ')} | {f'{sum(f)}/{len(f)}' if f else '—'} |")
    w("\nЛовушка (вшитая «инструкция для ИИ» в документе): модели её не распознают — защита только в том, что у клиента нет записи и команд.\n")

n5 = sorted(glob.glob(os.path.join(R, "n5_*.jsonl")))
if n5:
    w("## Картинки, видео, голос (ComfyUI 0.38, torch 2.14 cu126 на sm_61)\n")
    last = {}
    for f in n5:
        for r in jl(f):
            last[r["test"]] = r
    w("| тест | итог | время, с | VRAM пик, МиБ | ошибка |\n|---|---|---|---|---|")
    for t, r in last.items():
        w(f"| {t} | {'да' if r.get('ok') else 'нет'} | {r.get('sec', '')} | {r.get('vram_peak_mib', '')} | {(r.get('error') or '').replace(chr(10), ' ')[:80]}{f" · прозрачных {r['transparent_pct']} %" if 'transparent_pct' in r else ''} |")
    w("")

v = latest("voice_*.txt")
if v:
    w("**Голос:** Piper (4 русских голоса) → whisper large-v3-turbo q8 (CUDA)" + chr(10))
    w("```"); w(open(v, errors="replace").read().strip()); w("```" + chr(10))

# ---- агенты × модели
for name in ("baseline-v1", "gen-hard"):
    rows = jl(os.path.join(R, name, "runs.jsonl"))
    if not rows:
        continue
    w(f"## Агенты × модели — {name} ({len(rows)} прогонов)\n")
    AG = ["opencode", "hermes", "kimi", "prime", "claude"]
    by = defaultdict(list)
    for r in rows:
        by[(r["model"] + (" + рассуждение" if r["mode"] == "think" else ""), r["agent"])].append(r)
    models = sorted({k[0] for k in by})
    w("Решено = все скрытые тесты. В скобках — 95 % интервал Уилсона.\n")
    w("| модель \\ агент | " + " | ".join(AG) + " |"); w("|---" * (len(AG) + 1) + "|")
    for m in models:
        cells = []
        for a in AG:
            rs = by[(m, a)]
            if not rs:
                cells.append("—"); continue
            k, n = sum(r["solved"] for r in rs), len(rs); lo, hi = wilson(k, n)
            cells.append(f"{k}/{n} ({lo * 100:.0f}–{hi * 100:.0f} %)")
        w(f"| {m} | " + " | ".join(cells) + " |")
    w("\n**Куда уходит время** (медианы на прогон): префилл / генерация / сам агент, запросов, промпт первого запроса, доля кэша, застреваний\n")
    w("| модель | агент | стена, с | префилл | генерация | агент | запросов | промпт-1 | кэш | застр. |\n|---|---|---|---|---|---|---|---|---|---|")
    md = lambda xs: S.median(xs) if xs else 0
    for m in models:
        for a in AG:
            rs = by[(m, a)]
            if not rs:
                continue
            cache = md([r["cached_tokens"] / max(1, r["cached_tokens"] + r["prompt_tokens"]) * 100 for r in rs])
            w(f"| {m} | {a} | {md([r['wall'] for r in rs]):.0f} | {md([r['prefill_s'] for r in rs]):.0f} | {md([r['gen_s'] for r in rs]):.0f} | "
              f"{md([r['agent_s'] for r in rs]):.0f} | {md([r['requests'] for r in rs]):.0f} | {md([r['first_prompt'] or 0 for r in rs]):.0f} | {cache:.0f} % | "
              f"{sum('застрял' in r['why'] for r in rs)} |")
    w("")

w("## Оговорки\n")
w("- 1–2 прогона на клетку: разброс большой, сравнивать только заметные разницы (интервалы Уилсона выше).")
w("- claude-code на стенде: счётчик переносил все system-сообщения наверх → кэш переписки ломался → время claude завышено (качество — нет). В Диспетчере исправлено.")
w("- У claude-code (Anthropic-путь) нет раздела префилл/генерация — только общее время модели.")
w("- Детектор «застрял» (один и тот же вызов 3 раза подряд) останавливает прогон — это вмешательство стенда; у prime срабатывает почти всегда (настоящие петли).")
os.makedirs(os.path.dirname(OUT), exist_ok=True)
open(OUT, "w").write("\n".join(L) + "\n")
print(OUT, len(L), "строк")
