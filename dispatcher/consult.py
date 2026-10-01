"""Ночной консультант (решение Алексея 01.10, (д)): монстр не в лестнице агента — он слишком медленный (секунды на токен),
а отвечает на вопросы из очереди ночью. Может ТОЛЬКО смотреть файлы проекта (список, чтение, поиск — выполняет Диспетчер,
путь строго внутри папки проекта), ничего не меняет и не запускает. Итог — отчёт (диагноз, план, риски) в
dispatcher/consults/<id>.md и в ЦУП; агент или человек читает его утром.

Очередь — таблица consults (sqlite журнала). Запуск: ночное окно (consult.night) + тишина у агентов (idle_min) + Windows не
просит память; или вручную из ЦУП (/admin/consult/run). Уступка Windows посреди работы — вопрос возвращается в очередь."""
import asyncio, datetime as dt, json, os, re, sqlite3, threading, time

TOOLS = [
    {"type": "function", "function": {"name": "list_dir", "description": "List files and folders of a project directory (relative path).",
                                      "parameters": {"type": "object", "properties": {"path": {"type": "string"}}, "required": ["path"]}}},
    {"type": "function", "function": {"name": "read_file", "description": "Read lines of a project file (relative path). Max 200 lines per call.",
                                      "parameters": {"type": "object", "properties": {"path": {"type": "string"}, "start": {"type": "integer"},
                                                                                     "lines": {"type": "integer"}}, "required": ["path"]}}},
    {"type": "function", "function": {"name": "grep", "description": "Search a regular expression in project files (relative path, default whole project).",
                                      "parameters": {"type": "object", "properties": {"pattern": {"type": "string"}, "path": {"type": "string"}},
                                                     "required": ["pattern"]}}},
]
SYSTEM = ("Ты — ночной консультант. Тебе передают задачу, с которой не справились агенты днём. Ты можешь только СМОТРЕТЬ файлы "
          "проекта инструментами list_dir, read_file, grep; ничего не меняешь и ничего не запускаешь. Работай экономно: каждое слово "
          "дорого. Посмотри только нужное. Итог дай по-русски, коротко, тремя разделами:\n"
          "1. Диагноз — почему не получалось.\n2. План — шаги исправления с файлами и строками.\n3. Риски — что проверить после.")
COLS = ["id", "ts", "session", "project", "question", "status", "started", "finished", "steps", "report", "note", "attempts"]
OUT_CAP = 8000


class Jail:
    """путь строго внутри папки проекта: realpath, симлинки наружу и .. запрещены; на /mnt — без учёта регистра"""
    def __init__(self, root):
        self.root = os.path.realpath(root)

    def resolve(self, rel):
        p = os.path.realpath(os.path.join(self.root, rel or "."))
        a, b = (p.lower(), self.root.lower()) if p.startswith("/mnt/") else (p, self.root)
        if a != b and not a.startswith(b.rstrip("/") + "/"):
            raise PermissionError(f"вне папки проекта: {rel}")
        return p

    def list_dir(self, path="."):
        p = self.resolve(path)
        items = sorted(os.listdir(p))[:300]
        return "\n".join(x + ("/" if os.path.isdir(os.path.join(p, x)) else "") for x in items) or "(пусто)"

    def read_file(self, path, start=1, lines=200):
        p = self.resolve(path)
        if os.path.getsize(p) > 5_000_000:
            return "файл больше 5 МБ — не читаю"
        start, lines = max(1, int(start or 1)), min(200, max(1, int(lines or 200)))
        with open(p, encoding="utf-8", errors="replace") as f:
            all_ = f.readlines()
        chunk = all_[start - 1:start - 1 + lines]
        return "".join(f"{start + i}: {l}" for i, l in enumerate(chunk)) + (f"\n… всего строк {len(all_)}" if len(all_) > start - 1 + lines else "")

    def grep(self, pattern, path="."):
        rx = re.compile(pattern)
        base, out = self.resolve(path), []
        walk = [(base, [], [os.path.basename(base)])] if os.path.isfile(base) else os.walk(base)
        for d, dirs, files in walk:
            dirs[:] = [x for x in dirs if not x.startswith((".git", "node_modules", ".venv", "__pycache__"))]
            for fn in files:
                fp = base if os.path.isfile(base) else os.path.join(d, fn)
                try:
                    self.resolve(os.path.relpath(fp, self.root))
                    if os.path.getsize(fp) > 2_000_000:
                        continue
                    for i, line in enumerate(open(fp, encoding="utf-8", errors="replace"), 1):
                        if rx.search(line):
                            out.append(f"{os.path.relpath(fp, self.root)}:{i}: {line.rstrip()[:200]}")
                            if len(out) >= 100:
                                return "\n".join(out) + "\n… больше 100 совпадений"
                except (PermissionError, OSError):
                    continue
        return "\n".join(out) or "нет совпадений"

    def call(self, name, args):
        try:
            a = json.loads(args or "{}") if isinstance(args, str) else (args or {})
            fn = {"list_dir": self.list_dir, "read_file": self.read_file, "grep": self.grep}.get(name)
            if not fn:
                return f"нет инструмента {name}: доступны list_dir, read_file, grep"
            return str(fn(**a))[:OUT_CAP]
        except Exception as e:
            return f"ошибка: {e}"


class Consults:
    def __init__(self, db_path, cfg):
        self.cfg = cfg or {}
        self.lock = threading.Lock()
        self.db = sqlite3.connect(db_path, check_same_thread=False)
        self.db.execute(f"CREATE TABLE IF NOT EXISTS consults ({COLS[0]} INTEGER PRIMARY KEY, {', '.join(COLS[1:])})")
        self.db.commit()
        self.dir = self.cfg.get("dir") or os.path.join(os.path.dirname(db_path) or ".", "consults")
        os.makedirs(self.dir, exist_ok=True)
        self.running = None

    def add(self, session, project, question):
        with self.lock:
            cur = self.db.execute("INSERT INTO consults (ts, session, project, question, status, steps, attempts) VALUES (?,?,?,?,?,0,0)",
                                  (time.time(), session, project, question, "queued"))
            self.db.commit()
            return cur.lastrowid

    def list(self, n=50):
        with self.lock:
            cur = self.db.execute(f"SELECT {', '.join(COLS)} FROM consults ORDER BY id DESC LIMIT ?", (n,))
            return [dict(zip(COLS, r)) for r in cur.fetchall()]

    def get(self, cid):
        with self.lock:
            r = self.db.execute(f"SELECT {', '.join(COLS)} FROM consults WHERE id=?", (cid,)).fetchone()
            return dict(zip(COLS, r)) if r else None

    def set(self, cid, **kw):
        with self.lock:
            self.db.execute(f"UPDATE consults SET {', '.join(k + '=?' for k in kw)} WHERE id=?", (*kw.values(), cid))
            self.db.commit()

    def next_queued(self):
        with self.lock:
            r = self.db.execute("SELECT id FROM consults WHERE status='queued' ORDER BY id LIMIT 1").fetchone()
            return r[0] if r else None

    def in_night(self, now=None):
        a, b = (self.cfg.get("night") or "01:00-08:00").split("-")
        t = (now or dt.datetime.now()).strftime("%H:%M")
        return (a <= t < b) if a < b else (t >= a or t < b)

    async def run_one(self, client, up, acquire, release, publish=lambda *a, **k: None, cid=None):
        """один вопрос из очереди: монстр + инструменты только на чтение. -> id или None"""
        cid = cid or self.next_queued()
        if not cid or self.running:
            return None
        c = self.get(cid)
        model = self.cfg.get("model", "monster")
        self.running = cid
        self.set(cid, status="running", started=time.time(), attempts=(c["attempts"] or 0) + 1)
        publish("consult", {"id": cid, "status": "running"})
        jail = Jail(c["project"])
        msgs = [{"role": "system", "content": SYSTEM},
                {"role": "user", "content": f"Папка проекта: {c['project']} (пути в инструментах — относительно неё).\n\n{c['question']}"}]
        steps, report, status, note = 0, None, "failed", None
        try:
            await acquire(model, self.cfg.get("queue_timeout_s", 3600))
            try:
                while True:
                    last = steps >= self.cfg.get("max_steps", 8)
                    body = {"model": model, "messages": msgs, "max_tokens": self.cfg.get("max_tokens", 2048), "temperature": 0.3, "stream": False}
                    if not last:
                        body["tools"] = TOOLS
                    r = await client.post(up + "/v1/chat/completions", json=body, timeout=None)
                    if r.status_code >= 400:
                        raise RuntimeError(f"upstream {r.status_code}: {r.text[:200]}")
                    m = (r.json().get("choices") or [{}])[0].get("message") or {}
                    calls = m.get("tool_calls") or []
                    if calls and not last:
                        msgs.append({"role": "assistant", "content": m.get("content") or "", "tool_calls": calls})
                        for tc in calls:
                            f = tc.get("function") or {}
                            msgs.append({"role": "tool", "tool_call_id": tc.get("id"), "content": jail.call(f.get("name"), f.get("arguments"))})
                        steps += 1
                        self.set(cid, steps=steps)
                        continue
                    report = (m.get("content") or "").strip() or "(пустой ответ)"
                    status = "done"
                    break
            finally:
                await release(model)
        except asyncio.CancelledError:
            status, note = "queued", "прервано (уступка Windows / остановка) — вернётся в очередь"
        except Exception as e:
            status, note = "failed", str(e)[:300]
        path = None
        if report:
            path = os.path.join(self.dir, f"{cid}.md")
            open(path, "w", encoding="utf-8").write(f"# Консультация {cid}\n\nПроект: `{c['project']}`\n\n## Вопрос\n\n{c['question']}\n\n## Ответ ({steps} просмотров)\n\n{report}\n")
        self.set(cid, status=status, finished=time.time(), steps=steps, report=path, note=note)
        self.running = None
        publish("consult", {"id": cid, "status": status})
        return cid
