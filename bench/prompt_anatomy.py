#!/usr/bin/env python3
"""prompt_anatomy.py [файл.json …] — из чего состоит промпт агента: системный (по разделам) и каждый инструмент, в токенах (≈ символы/3.3).
По умолчанию — results/prompts/*.json (первые запросы агентов, 30.09). Вход для урезания агентов (skills по требованию, 01.10)."""
import glob, json, os, re, sys

T = lambda s: round(len(s) / 3.3)


def system_text(b):
    s = b.get("system")
    if isinstance(s, list):
        s = "\n\n".join(x.get("text", "") for x in s if isinstance(x, dict))
    parts = [s or ""]
    for m in b.get("messages") or []:
        if m.get("role") == "system":
            c = m.get("content")
            parts.append(c if isinstance(c, str) else "\n".join(x.get("text", "") for x in c or [] if isinstance(x, dict)))
    return "\n\n".join(p for p in parts if p)


files = sys.argv[1:] or sorted(glob.glob("/home/phoenix/fujion/bench/results/prompts/*_001.json"))
for f in files:
    b = json.load(open(f))
    b = b.get("request", b)   # снимок ловушки (tools/trap): {agent, headers, request}
    st = system_text(b)
    tools = b.get("tools") or []
    print(f"\n######## {os.path.basename(f)}: системный {T(st)} ток, инструментов {len(tools)} = {T(json.dumps(tools, ensure_ascii=False))} ток")
    heads = [(m.start(), m.group(0).strip()[:70]) for m in re.finditer(r"(?m)^(#{1,3} .+|<[a-z_\-]+>|[A-Z][A-Za-z /&-]{3,40}:)$", st)]
    for i, (pos, h) in enumerate(heads):
        end = heads[i + 1][0] if i + 1 < len(heads) else len(st)
        n = T(st[pos:end])
        if n >= 60:
            print(f"   сис {n:5}  {h}")
    rows = []
    for t in tools:
        name = t.get("name") or (t.get("function") or {}).get("name")
        rows.append((T(json.dumps(t, ensure_ascii=False)), name))
    for n, name in sorted(rows, reverse=True):
        print(f"   инстр {n:5}  {name}")
