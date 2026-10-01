#!/usr/bin/env python3
"""build_index.py — каталоги skills для агентов (01.10, идея Алексея: инструменты — малый постоянный набор, skills — по требованию).

Раскладка:  skills/common/skills/<имя>/SKILL.md   — универсальные (база anthropics/skills)
            skills/<агент>/<…>/<имя>/SKILL.md     — свои skills агента (вынесены из агента, оригиналы на месте)
Выход:      skills/INDEX-<агент>.md               — имя · одна строка «когда применять» · путь (агент читает при сомнении)
            skills/RULE-<агент>.md                 — короткое правило для системного промпта: где skills и как выбирать (по имени)
В промпт идёт только RULE (имена через запятую + правило) — список меняется лишь при смене skills, кэш промпта цел."""
import glob, os, re

S = os.path.dirname(os.path.abspath(__file__))
AGENTS = ["opencode", "hermes", "kimi", "prime", "claude-code"]


def front(path):
    t = open(path, encoding="utf-8", errors="replace").read()
    m = re.match(r"^---\s*\n(.*?)\n---", t, re.S)
    meta = {}
    if m:
        cur = None
        for line in m.group(1).splitlines():
            kv = re.match(r"^([A-Za-z_-]+):\s*(.*)$", line)
            if kv:
                cur = kv.group(1); meta[cur] = kv.group(2).strip().strip('"\'')
            elif cur and line.startswith((" ", "\t")):
                meta[cur] = (meta[cur] + " " + line.strip()).strip()
    name = meta.get("name") or os.path.basename(os.path.dirname(path))
    desc = re.sub(r"\s+", " ", meta.get("description", "")).strip(" >|")
    return name, desc


def collect(root):
    out = []
    for p in sorted(glob.glob(os.path.join(root, "**", "SKILL.md"), recursive=True)):
        name, desc = front(p)
        out.append((name, desc, p))
    return out


common = collect(os.path.join(S, "common", "skills"))
for a in AGENTS:
    own = collect(os.path.join(S, a))
    seen, items = set(), []
    for name, desc, p in own + common:          # своё агента важнее общего при совпадении имён
        if name in seen:
            continue
        seen.add(name); items.append((name, desc, p))
    items.sort(key=lambda x: x[0])
    idx = [f"# Skills для {a}: {len(items)} (общие {len(common)}, свои {len(own)})", "",
           "Формат: имя — когда применять — файл. Прочитай SKILL.md, только если задача подходит.", ""]
    for name, desc, p in items:
        d = desc if len(desc) <= 220 else desc[:217].rsplit(" ", 1)[0] + "…"
        idx.append(f"- **{name}** — {d or '(без описания)'} — `{p}`")
    open(os.path.join(S, f"INDEX-{a}.md"), "w", encoding="utf-8").write("\n".join(idx) + "\n")
    names = ", ".join(n for n, _, _ in items)
    rule = (f"## Skills\n"
            f"Reusable instructions (skills) are files, not tools. Available skills: {names}.\n"
            f"Rule: before starting a task, check whether one of these names clearly fits it. If yes, read that skill's SKILL.md "
            f"first and follow it (it may point to more files in its folder). If unsure what a skill is for, read the one-line "
            f"catalog {os.path.join(S, f'INDEX-{a}.md')}. Do not read skills that do not fit the task.\n"
            f"Where: {os.path.join(S, a)}/**/<name>/SKILL.md (this agent's own) and {os.path.join(S, 'common', 'skills')}/<name>/SKILL.md (shared).\n")
    open(os.path.join(S, f"RULE-{a}.md"), "w", encoding="utf-8").write(rule)
    print(f"{a:12} skills {len(items):3} (свои {len(own):2}) · правило ≈ {round(len(rule) / 3.3)} ток · каталог ≈ {round(len(chr(10).join(idx)) / 3.3)} ток")
