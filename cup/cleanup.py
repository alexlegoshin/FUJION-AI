"""Уборка за собой (02.10, Алексей): кэши, истории агентов, журналы и логи внутри WSL — одной кнопкой, с подтверждением в ЦУП.

scan() — что и сколько накопилось; start(ids) — чистка в фоне (job), прогресс — job(id).
НИКОГДА не входят сюда: модели (/mnt/models, ~/models-nvme), код ~/fujion (кроме cup/cleanup.log-подобных), окружения (.venv),
движки (~/engines, кроме temp/output ComfyUI), ~/archive, папки проектов и Documents в Windows (их чистит Алексей сам).
Защита: (1) только обычные пути из списков ниже, никаких масок от пользователя; (2) realpath корня внутри разрешённых корней;
(3) ссылки не разворачиваются (удаляется сама ссылка); (4) каждая чистка пишется в cleanup.log (сам журнал не чистится).
Ценное (оценки и шаги, результаты ComfyUI) — только с отдельным флагом valuable."""
import glob, json, os, shutil, subprocess, threading, time, urllib.request

import registry

HOME = os.path.expanduser("~")
HERE = os.path.dirname(os.path.abspath(__file__))
LOG = os.path.join(HERE, "cleanup.log")
DISP = "http://127.0.0.1:8090"
ROOTS = [os.path.realpath(HOME + p) for p in ("/.cache", "/.bun/install/cache", "/.claude", "/.hermes", "/.kimi-code", "/.local/share/opencode",
                                              "/.local/state/opencode", "/workspaces", "/engines/ComfyUI/temp", "/engines/ComfyUI/output",
                                              "/engines/ComfyUI/input")] + [os.path.realpath("/tmp")]
H = lambda p: HOME + "/" + p

# id, группа, название, что это, риск (normal | valuable), элементы
#   элемент: ("clear", каталог) — удалить содержимое, каталог оставить; ("rm", путь) — удалить файл/папку;
#            ("trunc", маска) — обнулить файлы; ("tmp", маска) — удалить старше часа
FS = [
    ("agent_sessions", "Агенты", "История агентов",
     "Сессии и журналы claude-code, opencode, hermes, kimi (переписки, tool-output, shell-снимки). Окружения агентов, ключи и настройки остаются.", "normal",
     [("clear", H(".claude/" + d)) for d in ("projects", "session-env", "shell-snapshots", "jobs", "sessions", "file-history", "todos", "backups")]
     + [("rm", H(".claude/history.jsonl"))]
     + [("rm", H(".local/share/opencode/" + f)) for f in ("opencode.db", "opencode.db-wal", "opencode.db-shm", "opencode-dev.db", "opencode-dev.db-wal", "opencode-dev.db-shm")]
     + [("clear", H(".local/share/opencode/tool-output")), ("clear", H(".local/share/opencode/log")), ("rm", H(".local/state/opencode/prompt-history.jsonl"))]
     + [("rm", H(".hermes/" + f)) for f in ("state.db", "state.db-wal", "state.db-shm")] + [("clear", H(".hermes/logs")), ("clear", H(".hermes/terminal-sessions"))]
     + [("clear", H(".kimi-code/" + d)) for d in ("sessions", "file-history", "logs")] + [("rm", H(".kimi-code/session_index.jsonl"))]),
    ("agent_cfg", "Агенты", "Конфиги запусков агентов", "Временные конфиги, которые cup agent создаёт на каждый запуск (workspaces/agent-cfg).", "normal",
     [("clear", H("workspaces/agent-cfg"))]),
    ("logs", "Логи и временное", "Логи и остатки тестов", "/tmp: *.log обнуляются, tmp*-файлы и папки старше часа удаляются (остатки тестов Диспетчера).", "normal",
     [("trunc", "/tmp/*.log"), ("tmp", "/tmp/tmp*")]),
    ("bench_runs", "Логи и временное", "Прогоны стенда (workspaces)", "Рабочие папки прогонов стенда агентов (bench-runs). Результаты в ~/fujion/bench/results не трогаются.", "normal",
     [("clear", H("workspaces/bench-runs"))]),
    ("uv_cache", "Кэши установщиков", "Кэш uv", "Скачанные пакеты Python. Окружения (.venv) целы; при следующей установке пакеты скачаются заново.", "normal",
     [("clear", H(".cache/uv"))]),
    ("bun_cache", "Кэши установщиков", "Кэш bun", "Скачанные пакеты JavaScript (bun install). Следующая установка скачает заново.", "normal",
     [("clear", H(".bun/install/cache"))]),
    ("pip_cache", "Кэши установщиков", "Кэш pip", "Скачанные колёса pip.", "normal", [("clear", H(".cache/pip"))]),
    ("comfy_temp", "Медиа", "Временные файлы ComfyUI", "Превью и промежуточные файлы.", "normal", [("clear", H("engines/ComfyUI/temp"))]),
    ("comfy_output", "Медиа", "Результаты и входные файлы ComfyUI", "Всё, что сгенерировано и загружено в ComfyUI (output, input). Копии в F:\\Pictures и F:\\Videos не трогаются.", "valuable",
     [("clear", H("engines/ComfyUI/output")), ("clear", H("engines/ComfyUI/input"))]),
]
DISPATCHER = [  # id, название, что это, риск
    ("transcripts", "Переписки сессий (Диспетчер)", "Последние переписки агентов и чатов, которые Диспетчер держит для «Транскрипта» и «Продолжить».", "normal"),
    ("journal", "Журнал запросов (Диспетчер)", "Каждый запрос к моделям и советы-оценки (таблицы requests, advice).", "normal"),
    ("consults", "Консультации монстра", "Очередь, ответы и приложенные переписки (dispatcher/consults). Копии в F:\\Documents\\Agents_Utilities\\Monster остаются.", "normal"),
    ("state", "Ступени, адреса и фиксации", "Лестница сессий, адреса запусков, фиксации моделей — в памяти и в state.json. Окно консультанта и режимы не трогаются.", "normal"),
    ("steps", "Шаги, оценки и телеметрия", "Таблица шагов (типы задач, сложность, время, токены) и твои оценки — данные для выводов о маршрутизации.", "valuable"),
]
EXTRA = [("chats", "Чаты и сессии", "Чаты ЦУП", "Разговоры вкладки «Чат» — вместе со следами в Диспетчере (транскрипт, журнал, текст оценок).", "normal"),
         ("launches", "Агенты", "Список запусков агентов", "Карточки на вкладке «Агенты» (реестр cup.db). «Продолжить» для них пропадёт.", "normal"),
         ("page_cache", "Память", "Кэш страниц WSL", "Освобождает оперативную память под Windows (файлы на диске не трогает).", "normal")]
ALL_IDS = [c[0] for c in FS] + [d[0] for d in DISPATCHER] + [e[0] for e in EXTRA]
VALUABLE = {c[0] for c in FS if c[4] == "valuable"} | {d[0] for d in DISPATCHER if d[3] == "valuable"}
NONVALUABLE = [i for i in ALL_IDS if i not in VALUABLE]
NEEDS_IDLE_AGENTS = {"agent_sessions", "agent_cfg", "launches"}


# ---------------------------------------------------------------- проверка путей и замер
def _inside(p):
    """путь (без разворота последнего звена) внутри разрешённых корней: родитель — realpath, не сам корень"""
    parent = os.path.realpath(os.path.dirname(os.path.abspath(p)))
    full = os.path.join(parent, os.path.basename(p))
    return any(full == r or full.startswith(r + os.sep) for r in ROOTS)


def _size(p):
    n = b = 0
    try:
        if os.path.islink(p) or os.path.isfile(p):
            return 1, os.lstat(p).st_size
        stack = [p]
        while stack:
            d = stack.pop()
            with os.scandir(d) as it:
                for e in it:
                    try:
                        if e.is_dir(follow_symlinks=False):
                            stack.append(e.path)
                        else:
                            n += 1; b += e.stat(follow_symlinks=False).st_size
                    except OSError:
                        pass
    except OSError:
        pass
    return n, b


def _expand(items):
    out = []
    for mode, p in items:
        if mode in ("trunc", "tmp"):
            out += [(mode, f) for f in glob.glob(p)]
        else:
            out.append((mode, p))
    return out


def _old(p, hours=1):
    try:
        return time.time() - os.lstat(p).st_mtime > hours * 3600
    except OSError:
        return False


def measure(items):
    n = b = 0
    for mode, p in _expand(items):
        if not os.path.lexists(p) or not _inside(p):
            continue
        if mode == "clear":
            if os.path.isdir(p):
                for e in os.listdir(p):
                    a, c = _size(os.path.join(p, e)); n += a; b += c
        elif mode == "tmp" and not _old(p):
            continue
        else:
            a, c = _size(p); n += a; b += c
    return n, b


def _rm(p):
    if os.path.islink(p) or os.path.isfile(p):
        os.unlink(p)
    elif os.path.isdir(p):
        shutil.rmtree(p, ignore_errors=True)


def apply(items):
    """-> (файлов, байт) освобождено"""
    n = b = 0
    for mode, p in _expand(items):
        if not os.path.lexists(p) or not _inside(p):
            continue
        if mode == "clear":
            if os.path.isdir(p) and not os.path.islink(p):
                for e in os.listdir(p):
                    q = os.path.join(p, e)
                    a, c = _size(q); n += a; b += c
                    _rm(q)
        elif mode == "trunc":
            if os.path.isfile(p) and not os.path.islink(p):
                b += os.path.getsize(p); n += 1
                open(p, "w").close()
        elif mode == "tmp":
            if _old(p):
                a, c = _size(p); n += a; b += c; _rm(p)
        else:
            a, c = _size(p); n += a; b += c; _rm(p)
    return n, b


# ---------------------------------------------------------------- Диспетчер, реестр, память
def _disp(path, body=None, timeout=60):
    req = urllib.request.Request(DISP + path, json.dumps(body).encode() if body is not None else None, {"Content-Type": "application/json"},
                                 method="POST" if body is not None else "GET")
    return json.load(urllib.request.urlopen(req, timeout=timeout))


def agents_running():
    """окна агентов в песочнице (bwrap --unshare-pid) — их историю и конфиги чистить нельзя"""
    r = subprocess.run(["pgrep", "-fc", "bwrap .*--unshare-pid"], capture_output=True, text=True)
    try:
        return int(r.stdout.strip() or 0)
    except ValueError:
        return 0


def _cached_bytes():
    for line in open("/proc/meminfo"):
        if line.startswith("Cached:"):
            return int(line.split()[1]) * 1024
    return 0


def scan():
    ag = agents_running()
    try:
        d = _disp("/admin/cleanup")
    except Exception:
        d = None
    cats = []
    for cid, grp, title, what, risk, items in FS:
        n, b = measure(items)
        cats.append(dict(id=cid, group=grp, title=title, what=what, risk=risk, count=n, bytes=b))
    for cid, title, what, risk in DISPATCHER:
        x = (d or {}).get(cid)
        cats.append(dict(id=cid, group="Диспетчер", title=title, what=what, risk=risk, count=(x or {}).get("count"), bytes=(x or {}).get("bytes"),
                         extra=(f"оценок человека: {x.get('ratings')}" if x and cid == "steps" else None), unavailable=d is None))
    ch = registry.counts()
    for cid, grp, title, what, risk in EXTRA:
        if cid == "chats":
            cats.append(dict(id=cid, group=grp, title=title, what=what, risk=risk, count=ch["chats"], bytes=None))
        elif cid == "launches":
            cats.append(dict(id=cid, group=grp, title=title, what=what, risk=risk, count=ch["launches"], bytes=None))
        else:
            cats.append(dict(id=cid, group=grp, title=title, what=what, risk=risk, count=None, bytes=_cached_bytes()))
    for c in cats:
        if c["id"] in NEEDS_IDLE_AGENTS and ag:
            c["blocked"] = f"сейчас запущено агентов: {ag} — закрой их окна"
        if c.get("unavailable"):
            c["blocked"] = "Диспетчер не отвечает"
    return {"cats": cats, "agents_running": ag, "db_bytes": (d or {}).get("db_bytes"), "all_ids": NONVALUABLE}


# ---------------------------------------------------------------- чистка (фоновая задача)
JOBS = {}
LOCK = threading.Lock()


def _log(entry):
    try:
        with open(LOG, "a", encoding="utf-8") as f:
            f.write(json.dumps(dict(ts=time.strftime("%Y-%m-%d %H:%M:%S"), **entry), ensure_ascii=False) + "\n")
    except OSError:
        pass


def check(ids, ack, valuable=False, phrase=None):
    """-> текст ошибки или None (проверки на стороне сервера — не только кнопки в ЦУП)"""
    if not ack:
        return "нужно подтверждение"
    bad = [i for i in ids if i not in ALL_IDS]
    if not ids or bad:
        return f"неизвестные категории: {bad}" if bad else "не выбрано ничего"
    if set(ids) & VALUABLE and not valuable:
        return "в выбранном есть ценное (оценки и шаги / результаты ComfyUI) — нужен отдельный флаг valuable"
    if set(NONVALUABLE) <= set(ids) and (phrase or "").strip().lower() != "снести":
        return "полная очистка: введи слово «снести»"
    ag = agents_running()
    blocked = [i for i in ids if i in NEEDS_IDLE_AGENTS and ag]
    if blocked:
        return f"запущены агенты ({ag}) — закрой их окна, затем чисти: {', '.join(blocked)}"
    return None


def start(ids):
    with LOCK:
        if any(j["state"] == "running" for j in JOBS.values()):
            raise RuntimeError("уборка уже идёт")
        jid = "c" + str(int(time.time()))
        JOBS[jid] = dict(id=jid, state="running", ids=list(ids), cur=None, done={}, started=time.time())
    threading.Thread(target=_run, args=(jid, list(ids)), daemon=True).start()
    return jid


def _run(jid, ids):
    job = JOBS[jid]
    order = [i for i in ALL_IDS if i in ids]               # порядок как в списке: сначала мелкое и Диспетчер, большие кэши — позже
    order.sort(key=lambda i: i in ("uv_cache", "bun_cache", "pip_cache"))
    disp = [i for i in order if i in {d[0] for d in DISPATCHER}]
    try:
        if disp:
            job["cur"] = "Диспетчер"
            r = _disp("/admin/cleanup", {"what": disp}, timeout=120)
            for k, v in (r.get("done") or {}).items():
                job["done"][k] = dict(count=v.get("count"), bytes=v.get("bytes"))
        for i in order:
            if i in disp:
                continue
            job["cur"] = i
            if i == "chats":
                n = 0
                for cid in registry.all_chat_ids():
                    try:
                        _disp("/admin/forget", {"chat": cid}, timeout=30)
                    except Exception:
                        pass
                    n += 1
                registry.wipe_chats()
                job["done"][i] = dict(count=n, bytes=None)
            elif i == "launches":
                job["done"][i] = dict(count=registry.wipe_launches(), bytes=None)
            elif i == "page_cache":
                before = _cached_bytes()
                subprocess.run(["sudo", "-n", "/usr/local/sbin/fujion-dropcache"], capture_output=True, timeout=60)
                job["done"][i] = dict(count=None, bytes=max(0, before - _cached_bytes()))
            else:
                items = next(c[5] for c in FS if c[0] == i)
                n, b = apply(items)
                job["done"][i] = dict(count=n, bytes=b)
        job["state"] = "done"
    except Exception as e:
        job["state"] = "error"; job["error"] = str(e)[:300]
    job["cur"] = None; job["finished"] = time.time()
    _log({"what": ids, "result": job["done"], "state": job["state"], "error": job.get("error")})


def job(jid):
    return JOBS.get(jid)
