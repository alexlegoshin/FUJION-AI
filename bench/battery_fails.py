#!/usr/bin/env python3
"""battery_fails.py <battery_*.jsonl> — какие вопросы провалены и что ответили (проверка самой автопроверки)."""
import json, sys
for l in open(sys.argv[1]):
    r = json.loads(l)
    if not r["ok"]:
        print(f"{r['model']:10} {r['mode']:7} {r['kind']:7} {r['name']:12} → {r['answer'][:220]!r}\n")
