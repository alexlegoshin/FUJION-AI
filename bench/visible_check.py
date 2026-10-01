#!/usr/bin/env python3
"""visible_check.py <набор> — что «видел бы» агент в конце прогона: его собственные тесты в репозитории (НЕ скрытые тесты стенда).
Для каждого прогона: visible = green | red | none (в проекте нет тестов, видимых агенту). Пишет results/<набор>/visible.jsonl.
Зачем (01.10): верхняя оценка того, сколько ложных «готово» может поймать проверка Диспетчера, которой можно только то,
что видит сам агент. Скрытые тесты здесь не участвуют (hidden_test.py из копии удаляется)."""
import json, os, re, shutil, subprocess, sys, tempfile

B = "/home/phoenix/fujion/bench"


def visible(ws):
    """Запустить тесты, лежащие в рабочей папке агента (без hidden_test.py). -> (green|red|none, сводка)"""
    w = tempfile.mkdtemp()
    try:
        shutil.copytree(ws, w, dirs_exist_ok=True, ignore=shutil.ignore_patterns("hidden_test.py", ".agent.log", "__pycache__"))
        cmd = ["python3", "-m", "unittest", "discover", "-s", "tests", "-t", "."] if os.path.isdir(f"{w}/tests") else \
              ["python3", "-m", "unittest", "discover", "-s", ".", "-p", "test*.py"]
        try:
            r = subprocess.run(["timeout", "120"] + cmd, cwd=w, capture_output=True, text=True, timeout=150)
        except subprocess.TimeoutExpired:
            return "red", "зависли"
        out = r.stdout + r.stderr
        m = re.search(r"Ran (\d+) test", out)
        n = int(m.group(1)) if m else 0
        if n == 0:
            return "none", "тестов нет"
        return ("green" if r.returncode == 0 else "red"), f"{n} тестов, " + out.strip().splitlines()[-1][:80]
    finally:
        shutil.rmtree(w, ignore_errors=True)


if __name__ == "__main__":
    R = f"{B}/results/{sys.argv[1]}"
    with open(f"{R}/visible.jsonl", "w") as f:
        for l in open(f"{R}/runs.jsonl"):
            r = json.loads(l)
            v, s = visible(r["workspace"]) if os.path.isdir(r["workspace"]) else ("?", "нет папки")
            f.write(json.dumps({"cell": r["cell"], "visible": v, "visible_tail": s}, ensure_ascii=False) + "\n")
            print(f"{r['cell']:45} {'РЕШИЛ' if r['solved'] else '     '} {r['why'][:14]:14} видимые: {v:5} {s}")
