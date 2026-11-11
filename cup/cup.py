#!/usr/bin/env python3
r"""cup — ЦУП FUJION в командной строке (фаза II, шаг «сначала CLI»).
  cup status            всё сразу: WSL, диск моделей, llama-swap, Диспетчер, GPU, память, сторож, закрытая папка
  cup models            профили llama-swap и что загружено
  cup load <профиль>    загрузить модель (короткий запрос)      cup unload   выгрузить всё
  cup bench [набор]     ход стенда: сколько сделано, решено, последние прогоны, когда закончится
  cup log [N]           журнал Диспетчера (последние N запросов)
  cup chat [gemma]      чат без сети с моделью без цензуры
  cup agent <агент> [проект] [--check]   агент в песочнице (opencode|hermes|kimi|prime|claude), папка — любая подпапка F:\Documents (Programming/MyProject)"""
import datetime, json, os, re, sqlite3, subprocess, sys, time, urllib.request

HOME = os.path.expanduser("~")
SWAP, DISP = "http://127.0.0.1:8080", "http://127.0.0.1:8090"
PS = "/mnt/c/Windows/System32/WindowsPowerShell/v1.0/powershell.exe"
WINSTAT = r"\\wsl.localhost\Ubuntu-24.04\home\phoenix\fujion\cup\winstat.ps1"
C = {"ok": "\033[32m", "warn": "\033[33m", "bad": "\033[31m", "dim": "\033[2m", "b": "\033[1m", "0": "\033[0m"}
if not sys.stdout.isatty():
    C = {k: "" for k in C}


def get(url, timeout=3):
    try:
        with urllib.request.urlopen(url, timeout=timeout) as r:
            return json.load(r)
    except Exception:
        return None


def sh(cmd, timeout=15):
    try:
        return subprocess.run(cmd, shell=True, capture_output=True, text=True, timeout=timeout).stdout.strip()
    except Exception:
        return ""


SINK = None   # веб: собирать строки вместо печати


def line(state, name, text):
    if SINK is not None:
        SINK.append({"state": state, "name": name, "text": text}); return
    mark = {"ok": "●", "warn": "▲", "bad": "✖", "dim": "·"}[state]
    print(f"  {C[state]}{mark}{C['0']} {name:<16} {text}")


def running(state="ready"):
    j = get(SWAP + "/running")
    return [m.get("model") for m in (j or {}).get("running", []) if m.get("state", "ready") == state] if j else None


_STATUS_LOCK = __import__("threading").Lock()


def collect_status():
    """для веба: те же проверки, что cup status, списком словарей (01.10: под замком — два опроса сразу писали в один SINK, лампы двоились)"""
    global SINK
    with _STATUS_LOCK:
        SINK = []
        try:
            status(header=False)
            return list(SINK)
        finally:
            SINK = None


def models_data():
    import yaml
    cfg = yaml.safe_load(open(f"{HOME}/fujion/models/llama-swap.yaml"))
    r, s = running() or [], (running("starting") or []) + ([LOADING["model"]] if LOADING else [])
    return [{"id": k, "name": v.get("name", ""), "loaded": k in r and k not in s, "loading": k in s, "ttl": v.get("ttl")} for k, v in cfg["models"].items()]


def bench_data(name=None):
    import glob, statistics
    runs = sorted(glob.glob(f"{HOME}/fujion/bench/results/*/runs.jsonl"), key=os.path.getmtime)
    if name:
        runs = [f"{HOME}/fujion/bench/results/{name}/runs.jsonl"]
    if not runs or not os.path.exists(runs[-1]):
        return None
    f = runs[-1]; name = f.split("/")[-2]
    rows = [json.loads(l) for l in open(f)]
    grid = f"{HOME}/fujion/bench/results/{name}/grid.json"
    tot = len(json.load(open(grid))) if os.path.exists(grid) else len(rows)
    med = statistics.median([r["wall"] for r in rows]) if rows else 0
    keep = ("cell", "agent", "model", "mode", "task", "solved", "passed", "total", "wall", "requests", "why", "first_prompt", "prefill_s", "gen_s", "agent_s")
    return {"name": name, "done": len({r["cell"] for r in rows}), "total": tot, "solved": sum(r["solved"] for r in rows),
            "stuck": sum("застрял" in r["why"] for r in rows), "median_s": med, "eta_h": round((tot - len(rows)) * (med + 10) / 3600, 1),
            "rows": [{k: r.get(k) for k in keep} for r in rows]}


def log_data(n=50):
    db = f"{HOME}/fujion/dispatcher/journal.db"
    if not os.path.exists(db):
        return []
    con = sqlite3.connect(db)
    cols = ["ts", "agent", "session", "turn", "model", "rule", "prompt_n", "cache_n", "gen_n", "sec", "status", "esc_why", "note"]
    return [dict(zip(cols, r)) for r in con.execute(f"SELECT {', '.join(cols)} FROM requests ORDER BY id DESC LIMIT ?", (n,))]


def status(header=True):
    if header:
        print(f"{C['b']}ЦУП FUJION{C['0']}  {datetime.datetime.now():%d.%m %H:%M}")
    up = sh("cut -d. -f1 /proc/uptime")
    line("ok", "WSL", f"работает {int(up) // 3600} ч {int(up) % 3600 // 60} мин" if up else "?")
    mnt = sh("findmnt -n -o SIZE,USED /mnt/models")
    line("ok" if mnt else "bad", "диск моделей", f"/mnt/models {mnt}" if mnt else "НЕ подключён → models-up")
    act = sh("systemctl is-active llama-swap")
    r, s = running(), list(dict.fromkeys((running("starting") or []) + ([LOADING["model"]] if LOADING else [])))
    txt = f"{act}, загружена: {', '.join(r) if r else '—'}" + (f", загружается: {', '.join(s)}…" if s else "")
    line(("warn" if s else "ok") if act == "active" else "bad", "llama-swap", txt if act == "active" else act)
    d = get(DISP + "/admin/state")
    if d:
        line("warn" if d.get("yielding_to_windows") else "ok", "Диспетчер", ":8090" + (" — УСТУПИЛ WINDOWS" if d.get("yielding_to_windows") else "")
             + f", политика {d.get('policy', '?')}, сессий {len(d.get('sessions', {}))}")
    else:
        line("dim", "Диспетчер", "не запущен")
    meter = get("http://127.0.0.1:8089/_stats")   # 01.10: счётчик стенда переехал на :8089
    if meter:
        line("ok", "счётчик стенда", f":8089, прогон {meter.get('id')}, запросов {meter.get('requests')}")
    # полный путь: у служб systemd в PATH нет /usr/lib/wsl/lib — лампа TITAN X пропадала (01.10)
    g = sh("/usr/lib/wsl/lib/nvidia-smi --query-gpu=memory.used,memory.total,utilization.gpu,temperature.gpu,power.draw --format=csv,noheader,nounits -i 0")
    if g:
        u, t, util, temp, pw = [x.strip() for x in g.split(",")]
        line("warn" if int(temp) >= 80 else "ok", "TITAN X", f"VRAM {int(u) / 1024:.1f}/{int(t) / 1024:.0f} ГБ, загрузка {util} %, {temp} °C, {float(pw):.0f} Вт")
    mem = sh("free -g | awk '/Mem:/{print $3\"/\"$2\" ГБ, кэш \"$6\" ГБ\"}'")
    line("ok", "RAM WSL", mem)
    try:   # 01.10: winstat.ps1 — память Windows + FX-8320 (загрузка, частота; сокет — LHM IT8721F)
        out = subprocess.run([PS, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", WINSTAT], capture_output=True, timeout=25, cwd="/mnt/c/Windows").stdout
        w = json.loads(out.decode("utf-8", "replace").strip().lstrip("﻿") or "{}")
    except Exception:
        w = {}
    if w.get("cpu_load") is not None:
        sock = w.get("socket_c") or ""
        try:
            sc = float(re.sub(r"[^\d,.]", "", sock).replace(",", "."))
        except ValueError:
            sc = None
        line("bad" if sc and sc >= 80 else "warn" if (sc and sc >= 70) or w["cpu_load"] >= 95 else "ok", "FX-8320",
             f"загрузка {w['cpu_load']} %, {w.get('cpu_mhz')} МГц" + (f", сокет {sc:.0f} °C" if sc else ""))
    if w.get("win_free_kb"):
        free, tot = w["win_free_kb"] / 1048576, w["win_total_kb"] / 1048576
        # пороги как у Диспетчера (01.10: 2/3 ГБ; при полной WSL у Windows ~4–5 ГБ свободно — норма)
        line("bad" if free < 2 else "warn" if free < 3 else "ok", "RAM Windows", f"свободно {free:.1f} из {tot:.0f} ГБ" + (" — мало, Диспетчер уступит" if free < 2 else ""))
    gl = sh("tail -1 /mnt/c/ProgramData/FUJION/guard.log")
    m = re.match(r"(\S+)\s+пульс: (.*)", gl)
    if m:
        age = time.time() - datetime.datetime.fromisoformat(m.group(1)).timestamp()
        line("ok" if age < 180 else "bad", "сторож", f"{m.group(2)} ({age:.0f} с назад)")
    else:
        line("warn", "сторож", gl[:90] or "лог не найден")
    try:
        fa = time.time() - os.path.getmtime("/mnt/c/ProgramData/FUJION/guard_relief.flag")
        if fa < 300:
            line("bad", "АВАРИЯ", f"флаг разгрузки {fa:.0f} с назад — модели гасятся")
    except OSError:
        pass
    ro = sh("findmnt -n -o OPTIONS /mnt/offline")
    line("ok" if ro.startswith("ro") else "warn", "Offline-папка", "только чтение" if ro.startswith("ro") else "не подключена")
    runs = sorted(__import__("glob").glob(f"{HOME}/fujion/bench/results/*/runs.jsonl"), key=os.path.getmtime)
    if runs and time.time() - os.path.getmtime(runs[-1]) < 3600:
        name = runs[-1].split("/")[-2]
        n = sum(1 for _ in open(runs[-1]))
        grid = f"{HOME}/fujion/bench/results/{name}/grid.json"
        tot = len(json.load(open(grid))) if os.path.exists(grid) else "?"
        line("ok", "стенд", f"{name}: {n}/{tot} прогонов (cup bench)")


def models():
    import yaml
    cfg = yaml.safe_load(open(f"{HOME}/fujion/models/llama-swap.yaml"))
    r = running() or []
    for k, v in cfg["models"].items():
        mark = f"{C['ok']}● загружена{C['0']}" if k in r else ""
        print(f"  {k:<11} {v.get('name', '')[:70]:<70} {mark}")


LOADING = {}   # пульт: {"model", "ts"} пока идёт загрузка с кнопки — статус не слетает между опросами llama-swap


def load(p):
    LOADING.update(model=p, ts=time.time())
    try:
        return _load(p)
    finally:
        LOADING.clear()


def _load(p):
    t = time.time()
    body = json.dumps({"model": p, "messages": [{"role": "user", "content": "ok"}], "max_tokens": 1}).encode()
    try:
        urllib.request.urlopen(urllib.request.Request(SWAP + "/v1/chat/completions", body, {"Content-Type": "application/json"}), timeout=900).read()
        print(f"{p} загружена за {time.time() - t:.0f} с")
        return None
    except Exception as e:
        # 500 «aborted» = загрузку перебил другой запрос (другая модель / выгрузка)
        print(f"не вышло: {e}")
        return str(e)


def bench(name=None):
    import glob, statistics
    runs = sorted(glob.glob(f"{HOME}/fujion/bench/results/*/runs.jsonl"), key=os.path.getmtime)
    if name:
        runs = [f"{HOME}/fujion/bench/results/{name}/runs.jsonl"]
    if not runs:
        print("прогонов нет"); return
    f = runs[-1]; name = f.split("/")[-2]
    rows = [json.loads(l) for l in open(f)]
    grid = f"{HOME}/fujion/bench/results/{name}/grid.json"
    tot = len(json.load(open(grid))) if os.path.exists(grid) else len(rows)
    done = {r["cell"] for r in rows}
    left = tot - len(done)
    med = statistics.median([r["wall"] for r in rows]) if rows else 0
    print(f"{C['b']}{name}{C['0']}: {len(done)}/{tot}, решено {sum(r['solved'] for r in rows)}, застреваний {sum('застрял' in r['why'] for r in rows)}, "
          f"медиана {med:.0f} с → осталось ~{left * (med + 10) / 3600:.1f} ч (генералист дольше)")
    for r in rows[-8:]:
        s = f"{C['ok']}РЕШИЛ{C['0']}" if r["solved"] else f"{C['warn']}нет  {C['0']}"
        print(f"  {r['cell']:44} {s} {r['passed']}/{r['total']}  {r['wall']:5.0f} с  запросов {r['requests']:2}  {r['why']}")


def log(n=20):
    db = f"{HOME}/fujion/dispatcher/journal.db"
    if not os.path.exists(db):
        print("журнала Диспетчера ещё нет"); return
    con = sqlite3.connect(db)
    for row in con.execute("SELECT ts, agent, session, turn, model, rule, prompt_n, cache_n, gen_n, sec, status, esc_why, note FROM requests ORDER BY id DESC LIMIT ?", (n,)):
        ts, ag, ses, turn, model, rule, pn, cn, gn, sec, st, esc, note = row
        print(f"  {datetime.datetime.fromtimestamp(ts):%H:%M:%S} {str(ag):9} ход {turn} {str(model):10} {str(pn):>6}+{str(cn):<6} → {str(gn):>5} ток {sec or 0:6.1f} с {st} {esc or ''} {note or ''}"[:200])


def main():
    a = sys.argv[1:] or ["status"]
    cmd = a[0]
    if cmd == "status":
        status()
    elif cmd == "models":
        models()
    elif cmd == "load" and len(a) > 1:
        load(a[1])
    elif cmd == "unload":
        get(SWAP + "/unload", 30); print("выгружено")
    elif cmd == "bench":
        bench(a[1] if len(a) > 1 else None)
    elif cmd == "log":
        log(int(a[1]) if len(a) > 1 else 20)
    elif cmd == "agent":
        os.execvp("python3", ["python3", f"{HOME}/fujion/sandbox/agent.py"] + a[1:])
    elif cmd == "chat":
        os.execvp("python3", ["python3", f"{HOME}/fujion/tools/offline_chat.py", "-m", "free-gemma" if a[1:2] == ["gemma"] else "free-qwen"])
    else:
        print(__doc__)


if __name__ == "__main__":
    main()
