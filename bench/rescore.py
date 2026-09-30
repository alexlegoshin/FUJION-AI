#!/usr/bin/env python3
# Пересчёт результатов стенда по рабочим папкам ~/workspaces/bench-runs (скрытые тесты + время по отметкам). Пишет results/rescore_*.txt
import os, re, shutil, subprocess, datetime, glob
B = "/home/phoenix/fujion/bench"
W = os.path.expanduser("~/workspaces/bench-runs")
dirs = sorted(d for d in os.listdir(W) if re.match(r"\d{6}_[a-z0-9]+_\w+_t\d_\w+", d))
def ts(d): return datetime.datetime.strptime(d[:6], "%H%M%S")
lines = []
for i, d in enumerate(dirs):
    _, m, mode, t1, t2 = d.split("_", 4); task = f"{t1}_{t2}"
    p = os.path.join(W, d)
    end = ts(dirs[i + 1]) if i + 1 < len(dirs) else datetime.datetime.strptime(
        datetime.datetime.fromtimestamp(os.path.getmtime(os.path.join(p, ".opencode.log"))).strftime("%H%M%S"), "%H%M%S")
    sec = int((end - ts(d)).total_seconds())
    shutil.copy(os.path.join(B, "tasks", task, "hidden_test.py"), p)
    r = subprocess.run(["python3", "-m", "unittest", "hidden_test"], cwd=p, capture_output=True, text=True, timeout=120)
    out = r.stderr + r.stdout
    ran = re.search(r"Ran (\d+) test", out); tot = int(ran.group(1)) if ran else 0
    bad = sum(int(x) for x in re.findall(r"(?:failures|errors)=(\d+)", out))
    ok = tot - bad if tot else 0
    log = open(os.path.join(p, ".opencode.log"), errors="ignore").read()
    steps = len(re.findall(r"\$ |Write |Edit |Read ", log))
    lines.append(f"{m} {mode:9} {task:10} скрытые {ok:2}/{tot:<2} ~{sec:4d} с  шагов~{steps:3d}{'  ТАЙМАУТ?' if sec >= 590 else ''}")
out = "\n".join(lines)
print(out)
open(os.path.join(B, "results", f"rescore_{datetime.datetime.now():%Y%m%d_%H%M}.txt"), "w").write(out + "\n")
