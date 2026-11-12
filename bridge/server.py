"""Мост к Windows (фаза II; правило Алексея: Windows — мостом win_cmd + job_* С ПОДТВЕРЖДЕНИЕМ В ЦУП, всё в журнал).
Служба 127.0.0.1:7010, вне песочницы. Агент (через mcp_bridge.py) кладёт запрос → он ждёт решения человека в ЦУП
(«разрешить» / «запретить» / «разрешить на сессию» — только для win_cmd) → выполнение через cmd.exe / PowerShell → вывод агенту.
job_status — без подтверждения (только чтение). Журнал — sqlite bridge.db (команда, решение, код, вывод до 20 КБ).
BRIDGE_FAKE_EXEC=1 — тестовый исполнитель (ничего в Windows не запускает)."""
import asyncio, json, os, re, sqlite3, subprocess, threading, time, uuid

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

HERE = os.path.dirname(os.path.abspath(__file__))
import sys; sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "config"))
import paths  # noqa: E402  folder layout — config/paths.env
import policy  # noqa: E402  (bypass: разбор команды allow / ask / deny)
DB = os.environ.get("BRIDGE_DB", os.path.join(HERE, "bridge.db"))
# режимы Диспетчера (ЦУП → Управление), читаются на каждый запрос, перезапуск моста не нужен (07.10, решение Алексея):
#   normal — каждая команда ждёт человека; light (лайт-контроль, бывший «bypass») — обычные сразу, рискованные ждут человека,
#   система/реестр/безопасность — отказ; bypass — ПОЛНЫЙ доступ: всё выполняется сразу, без проверок (под ответственность Алексея), журнал пишется
SETTINGS = os.environ.get("BRIDGE_SETTINGS", os.path.join(os.path.dirname(HERE), "dispatcher", "settings.json"))
WAIT_MAX = float(os.environ.get("BRIDGE_WAIT_MAX", 600))       # запрос, который никто не решил за 10 мин, — отказ


def perms():
    try:
        d = json.load(open(SETTINGS))
        p = d.get("perms", "normal")
        return "light" if p == "bypass" and d.get("v", 1) < 2 else p      # старый «bypass» = нынешний лайт-контроль
    except Exception:
        return "normal"
FAKE = os.environ.get("BRIDGE_FAKE_EXEC") == "1"
CMD_TIMEOUT = int(os.environ.get("BRIDGE_CMD_TIMEOUT", 120))
OUT_MAX = 20000
WIN = "/mnt/c/Windows/System32"
app = FastAPI(title="FUJION bridge", docs_url=None, redoc_url=None)
LOCK = threading.Lock()
ITEMS = {}                 # id -> запрос
SESSION_OK = set()         # (агент, сессия) с разрешением «на сессию» для win_cmd
JOBS = {}                  # id задачи -> {pid, log, command, exit, seen, changed, same}
TASKS = set()              # фоновые исполнения (ссылки, чтобы их не собрал сборщик мусора)
LOOPS = {}                 # (агент, сессия) -> {job, n, since}: опрашивает задачу, а журнал стоит (лампа «петля» в ЦУП)
# 12.11 (правки 05.11, п. 4): win_cmd, который, скорее всего, идёт долго (установка пакетов, тесты, сборка, git clone), мост сам запускает
# фоном как задачу: ждёт до FAST_WAIT с и либо отдаёт вывод и КОД ВЫХОДА, либо честно говорит «идёт дальше как job_…»
FAST_WAIT = float(os.environ.get("BRIDGE_FAST_WAIT", 50))
LONG_RX = re.compile(
    r"\b(?:pip3?|uv|conda|mamba|micromamba|npm|pnpm|yarn|winget|choco|scoop)(?:\.exe|\.cmd|\.bat|\.ps1)?\s+(?:install|i|ci|add|create|update|upgrade|sync|build|download|search)\b"
    r"|-m\s+pip\s+(?:install|download)\b|\bpytest\b|-m\s+(?:pytest|unittest)\b|\bnpm(?:\.cmd)?\s+(?:run\s+(?:build|test)|test)\b"
    r"|\b(?:msbuild|nmake|make|ninja|gradle|mvn|cargo\s+build|dotnet\s+(?:build|test|publish)|cmake\s+--build|pyinstaller)\b"
    r"|\bgit(?:\.exe)?\s+(?:clone|pull|fetch|lfs)\b|\bnpx\b", re.I)


def is_long(command):
    return bool(LONG_RX.search(command or ""))
# 07.10: реестр задач — в файл рядом с журналом: после перезапуска моста агент не терял свои серверы (job_status/job_stop отвечали
# «нет задачи», а процесс в Windows оставался сиротой). Задачам старше 3 суток в реестре не место
JOBS_PATH = os.path.splitext(DB)[0] + ".jobs.json"
try:
    JOBS.update({k: v for k, v in json.load(open(JOBS_PATH)).items() if time.time() - v.get("ts", 0) < 3 * 86400})
except Exception:
    pass


def save_jobs():
    try:
        with open(JOBS_PATH + ".tmp", "w") as fh:
            json.dump(JOBS, fh)
        os.replace(JOBS_PATH + ".tmp", JOBS_PATH)
    except Exception:
        pass


db = sqlite3.connect(DB, check_same_thread=False)
db.execute("CREATE TABLE IF NOT EXISTS log (id TEXT, ts REAL, kind TEXT, agent TEXT, session TEXT, command TEXT, cwd TEXT, decision TEXT, decided_by TEXT, code INTEGER, output TEXT)")
db.commit()


def journal(it):
    with LOCK:
        db.execute("INSERT INTO log VALUES (?,?,?,?,?,?,?,?,?,?,?)", (it["id"], it["ts"], it["kind"], it["agent"], it["session"], it["command"], it["cwd"],
                                                                       it.get("decision"), it.get("decided_by"), it.get("code"), (it.get("output") or "")[:OUT_MAX]))
        db.commit()


def winpath(p):
    if not p:
        return None
    try:
        return subprocess.run(["wslpath", "-w", p], capture_output=True, text=True, timeout=5).stdout.strip() or None
    except Exception:
        return None


def lin(p):
    """02.10: агент часто даёт Windows-путь (E:\\..., E:/...) — а мост работает в WSL: subprocess(cwd=) и makedirs от такого пути падали
    («No such file»), а job_start молча создавал папку «E:» ОТНОСИТЕЛЬНО своей рабочей папки (E:\\Documents\\Claude Code\\_outside\\tools\\E\\…) и рапортовал
    «запущена». Приводим к /mnt/<диск>/…; относительный путь — ошибка, а не молчаливое создание папок."""
    if not p:
        return p
    p = str(p).strip().strip('"')
    import re
    m = re.match(r"^([A-Za-z]):[\\/]*(.*)$", p)
    if m:
        return f"/mnt/{m.group(1).lower()}/" + m.group(2).replace("\\", "/")
    return p


def win_paths(command):
    """07.10 (живой прогон): агенты живут в WSL и пишут в Windows-команды пути /mnt/e/… (`python.exe -m pytest /mnt/e/…`,
    `Copy-Item "/mnt/e/…"`) — Windows их не знает, команда падала, агент гадал почему. В команде для Windows путь /mnt/<диск>/… законно
    встретиться не может — переводим в X:\\… (и в кавычках с пробелами, и без кавычек)"""
    def conv(d, rest):
        return f"{d.upper()}:" + ("\\" + rest.replace("/", "\\") if rest else "\\")
    c = re.sub(r'(["\'])/mnt/([a-z])(?:/([^"\']*))?\1', lambda m: m.group(1) + conv(m.group(2), m.group(3) or "") + m.group(1), command)
    return re.sub(r'(?<![\w/.:-])/mnt/([a-z])(?:/([^\s"\'|&<>;]*))?', lambda m: conv(m.group(1), m.group(2) or ""), c)


def cwd_error(cwd):
    if not cwd:
        return None
    if not os.path.isabs(cwd):
        return f"cwd должен быть абсолютным (/mnt/f/... или F:\\...), получено: {cwd}"
    if not os.path.isdir(cwd):
        return f"папки нет: {cwd} (WSL-вид пути; диски — /mnt/c, /mnt/e, /mnt/f)"
    return None


# 02.10: команда агента запускается ФАЙЛОМ, а не аргументом cmd.exe. Через аргумент (`cmd.exe /c <команда>` из WSL) двойные кавычки
# превращались в \" (interop экранирует их по правилам Windows-argv), и любая команда с кавычками ломалась: `dir "C:\anaconda3"` -> «No Anaconda»,
# `"C:\...\python.exe" --version` -> «не является внутренней командой» — агент делал неверные выводы и в итоге сдался (транскрипт opencode 02.10).
# Каталог без пробелов: C:\Users\Public — писать может любой пользователь, и путь не требует кавычек в командной строке.
SCRIPT_DIR_WIN = "C:\\Users\\Public\\fujion-bridge"
SCRIPT_DIR = "/mnt/c/Users/Public/fujion-bridge"


RU = set("абвгдеёжзийклмнопрстуфхцчшщъыьэюяАБВГДЕЁЖЗИЙКЛМНОПРСТУФХЦЧШЩЪЫЬЭЮЯ")


def _ru_score(s):
    """похоже ли на русский: русские буквы минус прочие не-ASCII (псевдографика cp866, «Ђѓ…» cp1251 и т.п.)"""
    ru = sum(c in RU for c in s)
    return ru - 2 * sum(1 for c in s if ord(c) > 127 and c not in RU)


def _decode(raw):
    """09.10: вывод Windows-программ — построчно: utf-8 (chcp 65001, cmd) / cp1251 (Python в канал — ANSI) / cp866 (OEM, старые
    программы); выбор по «похожести на русский». Раньше мост ставил PYTHONIOENCODING=utf-8 — он наследовался дочерними python
    (тесты с subprocess) и прятал настоящие баги кодировки: под мостом 13/13, у Алексея в консоли 5 падали (kimi/wordfreq)"""
    if raw[:2] == b"\xff\xfe":
        return raw.decode("utf-16", "replace")
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError:
        pass
    out = []
    for ln in raw.split(b"\n"):
        try:
            out.append(ln.decode("utf-8"))
        except UnicodeDecodeError:
            out.append(max((ln.decode(e, "replace") for e in ("cp1251", "cp866")), key=_ru_score))
    return "\n".join(out)


FOR_VAR = re.compile(r"\bfor\b(?:\s+/[a-z]+(?:\s+\"[^\"]*\"|\s+[^\s%]+)?)*\s+%%?([a-z])\s+in\b", re.I)


def batch_for_vars(command):
    """09.10 (живой прогон prime): агенты пишут команды «как в консоли» — `for /R %I in (*.py) do …`; мост кладёт команду в .cmd-файл,
    а в батнике переменная цикла — `%%I`: cmd ломался («I was unexpected at this time»). Переменные циклов (и `%~nxI`) удваиваем;
    `%PATH%` и уже удвоенные не трогаем"""
    for v in set(FOR_VAR.findall(command)):
        command = re.sub(r"(?<!%)%(~[a-z$:]*)?" + v + r"\b", lambda m: "%%" + (m.group(1) or "") + v, command)
    return command


def make_script(sid, command, shell="cmd", log=None, exitf=None):
    """файл-скрипт с командой агента -> (путь в WSL, путь в Windows). log — вывод в файл (для задач); exitf — туда пишется код выхода
    (по нему видно, что задача ЗАКОНЧИЛАСЬ и чем: без него «процесса нет» значило и «успех», и «упала», и «убили»)"""
    os.makedirs(SCRIPT_DIR, exist_ok=True)
    for f in os.listdir(SCRIPT_DIR):                        # свои старые скрипты (> 2 суток) — убираем
        p = os.path.join(SCRIPT_DIR, f)
        try:
            if time.time() - os.path.getmtime(p) > 172800:
                os.remove(p)
        except OSError:
            pass
    # 07.10 (живой прогон kimi): Windows-python в канал пишет в cp1251 — кириллица в выводе pytest приходила агенту «������».
    # 09.10: PYTHONIOENCODING=utf-8 убран — окружение команд как в консоли Алексея (переменная наследовалась тестами и прятала
    # баги кодировки); читаемость — _decode (построчно utf-8 / cp1251 / cp866). PowerShell читает вывод программ в ANSI
    # ([Text.Encoding]::Default = cp1251, как пишет Python в канал), не в UTF-8 (иначе кириллица Python терялась бы ещё в PowerShell).
    # Цена: символы вне cp1251 из cmdlet'ов («✓», эмодзи) приходят «?» — кириллица цела (проверено живьём 09.10)
    if shell == "powershell":
        name = f"{sid}.ps1"
        body = "[Console]::OutputEncoding = [Text.Encoding]::Default\r\n"
        if log:
            body += ("$Error.Clear()\r\n" if exitf else "") + f"& {{\r\n{command}\r\n}} *> '{log.replace(chr(39), chr(39) * 2)}'\r\n"
            if exitf:      # неконечная ошибка cmdlet'а ($?-то остаётся «истиной») — тоже неудача; код программы важнее
                body += (f"$ec = if ($LASTEXITCODE) {{ $LASTEXITCODE }} elseif ($Error.Count) {{ 1 }} else {{ 0 }}\r\n"
                         f"Set-Content -Path '{exitf.replace(chr(39), chr(39) * 2)}' -Value $ec\r\nexit $ec\r\n")
        else:
            body += command + "\r\nif ($LASTEXITCODE) { exit $LASTEXITCODE }\r\n"
        data = b"\xef\xbb\xbf" + body.replace("\r\n", "\n").replace("\n", "\r\n").encode("utf-8")
    else:
        name = f"{sid}.cmd"
        command = batch_for_vars(command)
        if log:
            # «>"файл" echo …», а не «echo %EC%>файл»: «1>» cmd читает как номер потока и ничего не пишет
            ex = f'>"{exitf}" echo %EC%\r\n' if exitf else ""
            body = f'@echo off\r\ncall :main > "{log}" 2>&1\r\nset EC=%errorlevel%\r\n{ex}exit /b %EC%\r\n:main\r\nchcp 65001 >nul\r\n{command}\r\n'
        else:
            body = f"@echo off\r\nchcp 65001 >nul\r\n{command}\r\n"
        data = body.replace("\r\n", "\n").replace("\n", "\r\n").encode("utf-8")
    p = os.path.join(SCRIPT_DIR, name)
    with open(p, "wb") as fh:
        fh.write(data)
    return p, SCRIPT_DIR_WIN + "\\" + name


def run_cmd(command, cwd, shell="cmd", sid=None):
    if FAKE:
        return 0, f"[FAKE] {command} (в {cwd})"
    sp, sw = make_script(sid or uuid.uuid4().hex[:10], command, shell)
    argv = ([f"{WIN}/WindowsPowerShell/v1.0/powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", sw] if shell == "powershell"
            else [f"{WIN}/cmd.exe", "/d", "/c", sw])
    try:
        r = subprocess.run(argv, cwd=cwd or "/mnt/c", capture_output=True, timeout=CMD_TIMEOUT)
        out = _decode(r.stdout + r.stderr)
        return r.returncode, out[-OUT_MAX:]
    except subprocess.TimeoutExpired:
        return -1, (f"таймаут {CMD_TIMEOUT} с: команда ОБОРВАНА (программы, которые она успела запустить, могли остаться работать). "
                    "Долгое запускай через job_start — он идёт фоном без предела")
    finally:
        try:
            os.remove(sp)
        except OSError:
            pass


# 07.10 (живой прогон TutorScope): агент запустил uvicorn на --port 8090, а этот порт в Windows уже держит wslrelay — проброс Диспетчера из
# WSL. uvicorn упал на bind (WinError 10048) через ~3 с — после проверки «жива ли задача» (2 с); `curl 127.0.0.1:8090/health` ответил «OK»
# ДИСПЕТЧЕР, и агент решил, что приложение работает. Теперь job_start сам смотрит порт из команды: занят — отказ сразу с объяснением.
PORT_RX = [r"--port[=\s]+(\d{2,5})\b", r"(?:^|\s)-p\s+(\d{2,5})\b", r"http\.server\s+(\d{2,5})\b", r"\bPORT=(\d{2,5})\b",
           r"(?:--bind|--host|--listen)[=\s]+[\w.\[\]:]*:(\d{2,5})\b", r"\b(?:127\.0\.0\.1|0\.0\.0\.0|localhost):(\d{2,5})\b"]
FUJION_PORTS = {7000: "пульт ЦУП", 7010: "мост к Windows", 8080: "llama-swap", 8089: "счётчик стенда", 8090: "Диспетчер", 8188: "ComfyUI", 5100: "голос (Piper)",
                5101: "распознавание речи (whisper, GTX 960)"}


def ports_in(command):
    out = []
    for rx in PORT_RX:
        for m in re.finditer(rx, command or "", re.I):
            p = int(m.group(1))
            if 1 <= p <= 65535 and p not in out:
                out.append(p)
    return out


def win_listeners():
    """порт -> (pid, имя процесса) — кто слушает TCP в Windows (netstat + tasklist)"""
    try:
        r = subprocess.run([f"{WIN}/NETSTAT.EXE", "-ano", "-p", "TCP"], capture_output=True, timeout=15)
        ls = {}
        for line in r.stdout.decode("cp866", "replace").splitlines():
            f = line.split()
            if len(f) >= 5 and f[3].upper() in ("LISTENING", "ПРОСЛУШИВАНИЕ"):
                try:
                    ls.setdefault(int(f[1].rsplit(":", 1)[1]), int(f[4]))
                except ValueError:
                    pass
        names = {}
        t = subprocess.run([f"{WIN}/tasklist.exe", "/FO", "CSV", "/NH"], capture_output=True, timeout=15).stdout.decode("cp866", "replace")
        for line in t.splitlines():
            c = [x.strip('"') for x in line.split('","')]
            if len(c) >= 2 and c[1].isdigit():
                names[int(c[1])] = c[0]
        return {p: (pid, names.get(pid, "?")) for p, pid in ls.items()}
    except Exception:
        return {}


def job_of_pid(pid):
    """задача моста, в дереве которой процесс pid (сам cmd.exe задачи или его потомок) -> id | None"""
    jp = {j.get("pid"): k for k, j in JOBS.items()}
    if pid in jp:
        return jp[pid]
    try:
        r = subprocess.run([f"{WIN}/WindowsPowerShell/v1.0/powershell.exe", "-NoProfile", "-Command",
                            "Get-CimInstance Win32_Process | ForEach-Object { \"$($_.ProcessId) $($_.ParentProcessId)\" }"], capture_output=True, timeout=20)
        par = {}
        for line in r.stdout.decode("cp866", "replace").splitlines():
            f = line.split()
            if len(f) == 2 and f[0].isdigit() and f[1].isdigit():
                par[int(f[0])] = int(f[1])
        p, seen = pid, set()
        while p in par and p not in seen:
            seen.add(p); p = par[p]
            if p in jp:
                return jp[p]
    except Exception:
        pass
    return None


def port_busy(command):
    """-> текст отказа, если порт из команды уже слушается в Windows, иначе None"""
    ps = ports_in(command)
    if not ps:
        return None
    ls = win_listeners()
    for p in ps:
        if p in ls:
            pid, name = ls[p]
            who = f"{name} (PID {pid})"
            own = job_of_pid(pid)
            if own:
                # 07.10: порт держала прежняя задача того же агента — он не останавливал её, а заводил ещё один сервер на другом порту
                return (f"порт {p} занят твоей же задачей {own} ({name}, PID {pid}, запущена ранее). Задача НЕ запущена: либо пользуйся уже "
                        f"работающим сервером, либо останови старую задачу (job_stop job={own}) и запусти заново")
            if name.lower().startswith("wslrelay"):
                who += f" — это проброс службы FUJION из WSL{': ' + FUJION_PORTS[p] if p in FUJION_PORTS else ''}; её трогать нельзя"
            return (f"порт {p} в Windows уже занят: {who}. Задача НЕ запущена — выбери свободный порт (например 8100–8199) "
                    f"и проверяй ответ именно своего приложения. Занятые службами FUJION: {', '.join(f'{k} ({v})' for k, v in FUJION_PORTS.items())}")
    return None


def exit_path(log):
    return os.path.splitext(log)[0] + ".exit"


def read_exit(j):
    """код выхода задачи (пишет сам скрипт задачи в конце) или None — ещё идёт / убита / упала без записи"""
    try:
        return int(open(j.get("exit") or exit_path(j["log"]), "rb").read().decode("ascii", "ignore").strip())
    except (OSError, ValueError):
        return None


def read_log(j):
    try:
        raw = open(j["log"], "rb").read()
        return _decode(raw) if raw.strip() else ""
    except OSError:
        return ""


def launch_job(jid, command, cwd, shell="cmd", who=None):
    """запустить команду фоном -> (pid, None, log) или (None, текст ошибки, None). Журнал <cwd>/.jobs/<id>.log, код выхода — <id>.exit.
    who = {"agent", "session", "finish": bool} — кто просил (для лампы «петля») и должен ли ФАЛЬШИВЫЙ исполнитель сразу «закончить»"""
    who = who or {}
    logdir = os.path.join(cwd or paths.SCRATCH, ".jobs")
    os.makedirs(logdir, exist_ok=True)
    log = os.path.join(logdir, f"{jid}.log")
    meta = {"log": log, "exit": exit_path(log), "command": command, "ts": time.time(), "seen": 0, "agent": who.get("agent"), "session": who.get("session")}
    for f in (meta["log"], meta["exit"]):
        try:
            os.remove(f)
        except OSError:
            pass
    if FAKE:
        done = bool(who.get("finish")) and "slowfake" not in command
        JOBS[jid] = dict(meta, pid=424242, fake_alive=not done)
        save_jobs()
        open(log, "w").write(f"[FAKE] {command}\n")
        if done:
            open(meta["exit"], "w").write("0\n")
        return 424242, None, log
    q = lambda s: "'" + s.replace("'", "''") + "'"                     # строка PowerShell в одинарных кавычках
    _, sw = make_script(jid, command, shell, log=winpath(log), exitf=winpath(meta["exit"]))   # команда — файлом (кавычки в аргументах ломались)
    if shell == "powershell":
        exe, args = "powershell.exe", f"-NoProfile -ExecutionPolicy Bypass -File {sw}"
    else:
        exe, args = "cmd.exe", f"/d /c {sw}"
    ps = f"$p = Start-Process -FilePath {exe} -ArgumentList {q(args)} -WorkingDirectory {q(winpath(cwd) or 'C:' + chr(92))} -WindowStyle Hidden -PassThru; $p.Id"
    r = subprocess.run([f"{WIN}/WindowsPowerShell/v1.0/powershell.exe", "-NoProfile", "-Command", ps], capture_output=True, timeout=30)
    out, err = r.stdout.decode("cp866", "replace"), r.stderr.decode("cp866", "replace")
    try:
        pid = int(out.strip().splitlines()[-1])
    except Exception:
        return None, f"не запустилось: {err[-500:]}", None
    JOBS[jid] = dict(meta, pid=pid)
    save_jobs()
    return pid, None, log


def start_job(jid, command, cwd, shell="cmd", who=None):
    if not FAKE:
        busy = port_busy(command)
        if busy:
            return 1, busy
    pid, err, log = launch_job(jid, command, cwd, shell, who)
    if pid is None:
        return 1, err
    if FAKE:
        return 0, f"задача {jid} запущена (FAKE), журнал {log}"
    # 02.10: раньше «запущена, PID …» писалось всегда, хоть процесс умер за долю секунды (python-заглушка Store, битый cwd) — агент не знал
    # 07.10: смотрим дольше (до ~6 с): сервер (uvicorn) падает на bind/импорте через 3–4 с — после прежней проверки в 2 с
    ports = ports_in(command)
    t_end, alive = time.time() + 6, True
    time.sleep(2)
    while True:
        alive = job_alive(JOBS[jid])
        if not alive or time.time() >= t_end:
            break
        time.sleep(1.5)
    try:
        raw = open(log, "rb").read()
        txt = _decode(raw) if raw.strip() else ""
    except OSError:
        txt = None
    if txt is None:
        return 1, f"задача {jid}: PID {pid}, но журнал не создан ({log}) — команда не стартовала (проверь cwd и путь программы)"
    if not alive:
        return 1, f"задача {jid} УЖЕ ЗАВЕРШИЛАСЬ (PID {pid}) — не работает; вывод:\n{txt[-1500:] or '(пусто)'}"
    note = ""
    if ports:
        ls = win_listeners()
        miss = [p for p in ports if p not in ls]
        note = (f"; порт {', '.join(map(str, ports))} слушается" if not miss else
                f"; порт {', '.join(map(str, miss))} пока НЕ слушается — сервер ещё стартует или упал: проверь job_status")
    return 0, f"задача {jid} запущена и работает, PID {pid}, журнал {log}{note}\nпоследние строки журнала:\n{txt[-600:] or '(пусто)'}"


def job_alive(j):
    if FAKE:
        return j.get("fake_alive", False)
    if read_exit(j) is not None:                      # скрипт задачи дописал код выхода — закончена (и дешевле, чем звать PowerShell)
        return False
    r = subprocess.run([f"{WIN}/WindowsPowerShell/v1.0/powershell.exe", "-NoProfile", "-Command", f"[bool](Get-Process -Id {j['pid']} -ErrorAction SilentlyContinue)"],
                       capture_output=True, timeout=20)
    return r.stdout.decode("cp866", "replace").strip() == "True"


def stop_job(jid):
    j = JOBS.get(jid)
    if not j:
        return 1, f"нет задачи {jid}"
    if FAKE:
        j["fake_alive"] = False; return 0, f"задача {jid} остановлена (FAKE)"
    r = subprocess.run([f"{WIN}/taskkill.exe", "/PID", str(j["pid"]), "/T", "/F"], capture_output=True, timeout=30)
    return r.returncode, (r.stdout + r.stderr).decode("cp866", "replace")[-2000:]


def run_long(it):
    """долгая команда (LONG_RX) — фоновой задачей: ждём до FAST_WAIT с; закончилась — вывод и код выхода, как у обычной команды;
    идёт дальше — честно говорим, что она НЕ оборвана, и даём job_status (раньше: таймаут 120 с, процесс убивался, а потомки оставались сиротами)"""
    jid = "job_" + it["id"]
    it["job"] = jid
    pid, err, log = launch_job(jid, it["command"], it["cwd"], it.get("shell", "cmd"), {"agent": it["agent"], "session": it["session"], "finish": True})
    if pid is None:
        return 1, err
    t_end = time.time() + FAST_WAIT
    while time.time() < t_end:
        ec = read_exit(JOBS[jid])
        if ec is not None:
            txt = read_log(JOBS[jid])
            JOBS[jid]["seen"] = len(txt)
            return ec, txt[-OUT_MAX:]
        time.sleep(1)
    return 0, (f"⏳ Команда идёт дольше {FAST_WAIT:.0f} с — она НЕ оборвана, работает фоном как задача {jid} (журнал {log}). "
               f"Следи: job_status job={jid} — он ждёт новых строк и покажет код выхода, когда команда закончится. Не запускай её второй раз.")


def execute(it):
    k = it["kind"]
    if k == "win_cmd":
        if is_long(it["command"]):
            return run_long(it)
        return run_cmd(it["command"], it["cwd"], it.get("shell", "cmd"), it["id"])
    if k == "job_start":
        return start_job(it["job"], it["command"], it["cwd"], it.get("shell", "cmd"), {"agent": it["agent"], "session": it["session"]})
    if k == "job_stop":
        return stop_job(it["command"])
    return 1, f"неизвестный вид {k}"


@app.post("/request")
async def request_(request: Request):
    b = await request.json()
    kind = b.get("kind")
    if kind not in ("win_cmd", "job_start", "job_stop"):
        return JSONResponse({"error": "kind: win_cmd | job_start | job_stop"}, status_code=400)
    cmd = str(b.get("command", ""))[:4000]
    if kind in ("win_cmd", "job_start"):
        cmd = win_paths(cmd)
    it = {"id": uuid.uuid4().hex[:10], "ts": time.time(), "kind": kind, "agent": b.get("agent", "?"), "session": b.get("session", "?"),
          "command": cmd, "cwd": lin(b.get("cwd")), "state": "pending", "event": asyncio.Event(),
          "shell": "powershell" if str(b.get("shell", "cmd")).lower() in ("powershell", "pwsh", "ps") else "cmd"}
    if kind == "job_start":
        it["job"] = "job_" + it["id"]
    bad = None if FAKE else (cwd_error(it["cwd"]) if kind in ("win_cmd", "job_start") else None)
    if bad:                                           # не будим человека из-за заведомо неисполнимой команды
        it.update(decision="error", decided_by="мост", code=-1, output=f"ошибка: {bad}", state="done")
        ITEMS[it["id"]] = it; journal(it); it["event"].set()
        return {"id": it["id"], "state": it["state"]}
    it["risk"], it["risk_why"] = policy.classify(it["command"], kind, await asyncio.to_thread(winpath, it["cwd"]) if it["cwd"] else None)
    it["perms"] = perms()
    ITEMS[it["id"]] = it
    # 12.11 (правки 05.11, п. 4): раньше здесь стоял `await decide_` — запрос отвечал только ПОСЛЕ выполнения команды, а клиент MCP агента
    # ждал ответа на POST всего 30 с: команда дольше 30 с → «мост недоступен: timed out», хотя она шла дальше (7 случаев в 4 сессиях).
    # Теперь решение принимается сразу, а исполнение — фоновой задачей: ответ мгновенный, с номером и состоянием (running / pending / denied)
    if it["perms"] == "bypass":                    # полный доступ: без проверок; что сказали бы правила — в журнал
        spawn_decide(it, "allow", f"bypass: полный доступ ({it['risk']}: {it['risk_why']})")
    elif it["perms"] == "light" and it["risk"] == "deny":
        await decide_(it, "deny", f"лайт-контроль: {it['risk_why']}",
                      f"Запрещено правилами FUJION ({it['risk_why']}): реестр, система, безопасность и т. п. агентам недоступны "
                      "в режиме лайт-контроля. Если это действительно нужно — опиши человеку, что и зачем, он сделает сам.")
    elif it["perms"] == "light" and it["risk"] == "allow":
        spawn_decide(it, "allow", "лайт-контроль: обычная команда")
    elif kind == "win_cmd" and (it["agent"], it["session"]) in SESSION_OK and it["risk"] != "deny":
        spawn_decide(it, "allow", "разрешено на сессию")
    return {"id": it["id"], "state": it["state"]}


def spawn_decide(it, decision, by, msg=None):
    """решение принято сейчас, исполнение — фоном; состояние «выполняется» видно сразу"""
    it["decision"], it["decided_by"] = decision, by
    if decision in ("allow", "allow_session"):
        it["state"] = "running"
    t = asyncio.create_task(decide_(it, decision, by, msg))
    TASKS.add(t)
    t.add_done_callback(TASKS.discard)


async def decide_(it, decision, by, msg=None):
    it["decision"], it["decided_by"] = decision, by
    if decision in ("allow", "allow_session"):
        if decision == "allow_session" and it["kind"] == "win_cmd":
            SESSION_OK.add((it["agent"], it["session"]))
        it["state"] = "running"
        try:
            code, out = await asyncio.to_thread(execute, it)
        except Exception as e:                        # исполнитель упал — агент всё равно получает ответ, а не вечное ожидание
            code, out = -1, f"ошибка моста: {e}"
        it.update(code=code, output=out, state="done")
    else:
        it.update(state="denied", code=None, output=msg or ("Человек запретил эту команду." if decision == "deny" else "Не дождались решения человека."))
    journal(it)
    it["event"].set()


@app.post("/decide/{iid}")
async def decide(iid: str, request: Request):
    it = ITEMS.get(iid)
    if not it or it["state"] != "pending":
        return JSONResponse({"error": "нет такого ожидающего запроса"}, status_code=404)
    j = await request.json()
    d = j.get("decision")
    if d not in ("allow", "allow_session", "deny"):
        return JSONResponse({"error": "decision: allow | allow_session | deny"}, status_code=400)
    if d == "allow_session" and it["kind"] != "win_cmd":
        d = "allow"                                  # «на сессию» — только для win_cmd, задачи всегда по одной
    # 07.10: причина отказа — агенту (раньше он получал голое «запретил» и пробовал то же самое иначе)
    note = str(j.get("note") or "").strip()[:500]
    msg = f"Человек запретил эту команду: {note}" if d == "deny" and note else None
    spawn_decide(it, d, "человек (ЦУП)", msg)
    return {"ok": True}


@app.get("/wait/{iid}")
async def wait(iid: str, timeout: float = 600, final: int = 1):
    """final=1 (старое поведение) — не дождались за timeout → отказ. final=0 (07.10) — вернуть state=pending, запрос остаётся ждать
    человека: агент получает ответ быстро (его клиент MCP не успевает оборвать вызов по своему таймауту) и ждёт дальше wait_decision.
    Насовсем отказ — когда запросу больше WAIT_MAX."""
    it = ITEMS.get(iid)
    if not it:
        return JSONResponse({"error": "нет запроса"}, status_code=404)
    try:
        await asyncio.wait_for(it["event"].wait(), timeout)
    except asyncio.TimeoutError:
        if it["state"] == "pending" and (final or time.time() - it["ts"] >= WAIT_MAX):
            await decide_(it, "timeout", "таймаут")
    return {k: it.get(k) for k in ("id", "kind", "state", "decision", "code", "output", "job")}


async def expire():
    for it in list(ITEMS.values()):
        if it["state"] == "pending" and time.time() - it["ts"] >= WAIT_MAX:
            await decide_(it, "timeout", "таймаут")


@app.get("/pending")
async def pending():
    await expire()
    return [{k: v for k, v in it.items() if k != "event"} for it in ITEMS.values() if it["state"] == "pending"]


# 07.10: (агент, запуск) -> время, когда MCP-сервер агента отдал ему инструменты моста; на диске — переживает перезапуск моста
HELLO_PATH = os.path.splitext(DB)[0] + ".hello.json"
try:
    HELLO = {k: v for k, v in json.load(open(HELLO_PATH)).items() if time.time() - v < 7 * 86400}
except Exception:
    HELLO = {}


@app.post("/hello")
async def hello(request: Request):
    j = await request.json()
    HELLO[f"{j.get('agent')}:{j.get('session')}"] = time.time()
    try:
        with open(HELLO_PATH + ".tmp", "w") as fh:
            json.dump(HELLO, fh)
        os.replace(HELLO_PATH + ".tmp", HELLO_PATH)
    except Exception:
        pass
    return {"ok": True}


@app.get("/hello")
async def hello_list():
    """кто из запусков агентов реально получил инструменты моста: {"агент:rid": время}"""
    return HELLO


@app.get("/session_ok")
async def session_ok():
    """кому сейчас разрешено «на эту сессию» (win_cmd без вопроса)"""
    return [{"agent": a, "session": s} for a, s in sorted(SESSION_OK)]


@app.post("/session_ok/clear")
async def session_ok_clear():
    """ЦУП: отозвать все «на эту сессию» — следующая команда каждого агента снова ждёт решения (01.10 вечер)"""
    n = len(SESSION_OK); SESSION_OK.clear()
    return {"ok": True, "cleared": n}


@app.get("/history")
async def history(n: int = 30):
    with LOCK:
        cur = db.execute("SELECT id, ts, kind, agent, session, command, decision, decided_by, code FROM log ORDER BY ts DESC LIMIT ?", (n,))
        cols = ["id", "ts", "kind", "agent", "session", "command", "decision", "decided_by", "code"]
        return [dict(zip(cols, r)) for r in cur.fetchall()]


LOOP_POLLS = int(os.environ.get("BRIDGE_LOOP_POLLS", 4))        # опросов подряд без новых строк …
LOOP_IDLE = float(os.environ.get("BRIDGE_LOOP_IDLE", 90))       # … при журнале, не менявшемся столько секунд, — «петля»


@app.get("/job/{jid}")
async def job_status(jid: str, tail: int = 40, wait: float = 0, full: int = 0, agent: str = "", session: str = ""):
    """12.11 (правки 05.11, пп. 4, 8): раньше — каждый раз последние 40 строк целиком и сразу, без ожидания: lab_atom, 93 опроса, 49 одинаковых
    подряд (conda create завис на metadata). Теперь: wait — подождать (до 25 с) НОВЫХ строк или конца задачи; отдаются только новые строки
    (full=1 — последние tail); есть код выхода; журнал стоит, а задачу опрашивают снова и снова — «петля» (предупреждение агенту + лампа в ЦУП)"""
    j = JOBS.get(jid)
    if not j:
        return JSONResponse({"error": f"нет задачи {jid}"}, status_code=404)
    t_end = time.time() + min(max(wait, 0.0), 25.0)
    while True:
        txt = await asyncio.to_thread(read_log, j)       # utf-8 (chcp 65001) / utf-16 (PowerShell *>) / cp866 (старые программы)
        ec = read_exit(j)
        seen = j.get("seen", 0) if j.get("seen", 0) <= len(txt) else 0
        if full or txt[seen:].strip() or ec is not None or time.time() >= t_end:
            break
        await asyncio.sleep(1)
    now = time.time()
    if len(txt) != j.get("log_len"):
        j["log_len"], j["changed"] = len(txt), now
    fresh = txt[seen:]
    alive = False if ec is not None else await asyncio.to_thread(job_alive, j)
    j["seen"] = len(txt)
    key = (agent or j.get("agent") or "?", session or j.get("session") or "?")
    idle = round(now - j.get("changed", j.get("ts", now)))
    note = None
    if fresh.strip() or not alive or full:
        j["same"] = 0 if fresh.strip() or not alive else j.get("same", 0)
        LOOPS.pop(key, None)
    else:
        j["same"] = j.get("same", 0) + 1
        if j["same"] >= LOOP_POLLS and idle >= LOOP_IDLE:
            LOOPS[key] = {"job": jid, "n": j["same"], "since": j.get("changed", now)}
            note = (f"⚠ ПЕТЛЯ: {j['same']} опросов подряд без единой новой строки, журнал не меняется {idle // 60} мин {idle % 60} с, процесс жив. "
                    "Ждать дальше бессмысленно. Останови задачу (job_stop), найди причину (сеть, канал пакетов, программа ждёт ввода) и сделай иначе — "
                    "или опиши ситуацию человеку и спроси, что делать. Не опрашивай эту задачу снова.")
    save_jobs()
    body = "\n".join(txt.splitlines()[-tail:]) if full else fresh[-8000:]
    return {"job": jid, "pid": j["pid"], "running": alive, "exit_code": ec, "command": j["command"], "log_tail": body.strip("\n"),
            "new": bool(fresh.strip()), "idle_s": idle, "polls_without_news": j.get("same", 0), "note": note}


@app.get("/loops")
async def loops():
    """кто сейчас «ходит по кругу» (опрашивает зависшую задачу): лампа «петля» в карточке запуска ЦУП"""
    return [{"agent": a, "session": s, **v} for (a, s), v in LOOPS.items()]


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="127.0.0.1", port=int(os.environ.get("BRIDGE_PORT", 7010)), log_level="warning")
