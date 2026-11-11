"""Ночной консультант (решение Алексея 01.10, (д)): монстр не в лестнице агента — он слишком медленный (секунды на токен),
а отвечает на вопросы из очереди ночью. Может ТОЛЬКО смотреть файлы проекта (список, чтение, поиск — выполняет Диспетчер,
путь строго внутри папки проекта), ничего не меняет и не запускает. Итог — отчёт (диагноз, план, риски) в
dispatcher/consults/<id>.md и в ЦУП; агент или человек читает его утром.

Очередь — таблица consults (sqlite журнала). Запуск: ночное окно (consult.night) + тишина у агентов (idle_min) + Windows не
просит память; или вручную из ЦУП (/admin/consult/run). Уступка Windows посреди работы — вопрос возвращается в очередь."""
import asyncio, datetime as dt, json, os, re, sqlite3, sys, threading, time

try:        # folder layout — config/paths.env; the copy of every answer goes to MONSTER
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "config"))
    import paths as _paths
    MIRROR_DIR = _paths.MONSTER
except Exception:
    MIRROR_DIR = None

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
TR_TOOL = {"type": "function", "function": {"name": "transcript", "description": "Read lines of the agent session transcript "
                                           "(what the user asked, what the agent did and saw). Max 200 lines per call.",
                                           "parameters": {"type": "object", "properties": {"start": {"type": "integer"}, "lines": {"type": "integer"}}}}}
SYSTEM = ("Ты — ночной консультант. Тебе передают задачу, с которой не справились агенты днём. Ты можешь только СМОТРЕТЬ файлы "
          "проекта инструментами list_dir, read_file, grep (и переписку агента — transcript, если она приложена); ничего не меняешь "
          "и ничего не запускаешь. Работай экономно: каждое слово "
          "дорого. Посмотри только нужное. Итог дай по-русски, коротко, тремя разделами:\n"
          "1. Диагноз — почему не получалось.\n2. План — шаги исправления с файлами и строками.\n3. Риски — что проверить после.")
COLS = ["id", "ts", "session", "project", "question", "status", "started", "finished", "steps", "report", "note", "attempts",
        # 01.10: для таблицы шагов (agent_steps, kind='consult'): шаг сессии, по которому вопрос, и телеметрия монстра
        "parent_step", "calls", "tokens_in", "tokens_out", "model_s",
        # 02.10: возврат ответа в сессию (delivery: pending → delivered | skipped), зеркало в MONSTER из config/paths.env, текст ответа
        "addrs", "answer", "delivery", "delivered_step", "delivered_ts", "mirror"]
OUT_CAP = 8000
FINAL = ("Просмотры файлов закончились — инструментов больше нет, не пытайся их вызывать. Напиши итог сейчас по тому, что уже видел: "
         "1. Диагноз. 2. План. 3. Риски.")
TEXT_CALL = re.compile(r"<tool_call>.*?(</tool_call>|$)|<function=.*?(</function>|$)", re.S)   # вызов инструмента, написанный текстом
REMINDER = re.compile(r"<system-reminder>.*?</system-reminder>", re.S)


def _text(c):
    """текст сообщения в формате OpenAI или Anthropic (без tool_result и <system-reminder>)"""
    if isinstance(c, str):
        return REMINDER.sub("", c).strip()
    return "\n".join(REMINDER.sub("", b.get("text", "")).strip() for b in (c or []) if isinstance(b, dict) and b.get("type") == "text").strip()


def render_transcript(t, res_cap=600):
    """переписка сессии (как её видела модель) -> читаемый текст для консультанта; системный промпт агента опущен"""
    out = [f"# сессия {t.get('session')} · модель {t.get('model')} · ступень {t.get('rung')} · форма {t.get('form') or '—'}",
           "(системный промпт агента и описания инструментов опущены)", ""]
    for m in t.get("messages") or []:
        role, c = m.get("role"), m.get("content")
        if role == "system":
            continue
        txt = _text(c)
        if role == "tool":
            out.append(f"← результат: {txt[:res_cap]}")
            continue
        if txt:
            out.append(f"[{'человек' if role == 'user' else 'агент'}] {txt}")
        for b in (c if isinstance(c, list) else []):
            if not isinstance(b, dict):
                continue
            if b.get("type") == "tool_use":
                out.append(f"→ {b.get('name')} {json.dumps(b.get('input'), ensure_ascii=False)[:400]}")
            elif b.get("type") == "tool_result":
                r = b.get("content")
                out.append(f"← результат{' (ОШИБКА)' if b.get('is_error') else ''}: {(_text(r) if not isinstance(r, str) else r)[:res_cap]}")
        for tc in m.get("tool_calls") or []:
            f = tc.get("function") or {}
            out.append(f"→ {f.get('name')} {str(f.get('arguments'))[:400]}")
    return "\n".join(out)


def fit_budget(msgs, budget):
    """окно монстра 16K: когда история длиннее бюджета (символы, ~3.3 на токен + запас на ответ 2K), старые результаты
    инструментов ужимаются до 400 символов — от самых старых; вопрос и выжимка сессии не трогаются"""
    size = lambda: sum(len(str(m.get("content") or "")) + len(json.dumps(m.get("tool_calls") or "")) for m in msgs)
    for m in msgs:
        if size() <= budget:
            return
        c = str(m.get("content") or "")
        if m.get("role") == "tool" and len(c) > 400:
            m["content"] = (c[:400] + f"\n… (сокращено, было {len(c)} символов — окно консультанта 16K; при нужде прочитай уже"
                            " конкретные строки)")


def brief(t, tried=None):
    """короткий контекст для вопроса (у монстра 16K): задача человека, последние шаги агента, что пробовали; полное — инструментом"""
    users = [x for x in (_text(m.get("content")) for m in t.get("messages") or [] if m.get("role") == "user") if x]
    lines = render_transcript(t, 200).splitlines()
    calls = [l for l in lines if l.startswith(("→", "← результат (ОШИБКА)"))]
    last_agent = next((l for l in reversed(lines) if l.startswith("[агент]")), "")
    return (f"Первое сообщение человека:\n{users[0][:1500] if users else '(нет)'}\n\n"
            + (f"Последнее сообщение человека:\n{users[-1][:1500]}\n\n" if len(users) > 1 else "")
            + f"Агент сделал вызовов инструментов: {sum(1 for l in lines if l.startswith('→'))}. Последние шаги:\n" + "\n".join(calls[-12:])[:2500]
            + (f"\n\nПоследний ответ агента:\n{last_agent[:1500]}" if last_agent else "")
            + (f"\n\nЛестница Диспетчера (что пробовали): {'; '.join(tried)}" if tried else "")
            + f"\n\nПолная переписка — инструмент transcript ({len(lines)} строк).")


def delivery_note(c):
    """заметка в системный промпт агента на ход, в который доставляется ответ консультанта (02.10)"""
    return ("[FUJION · консультант] По этой сессии ночной консультант (крупная модель, читавшая проект) подготовил разбор "
            f"(консультация №{c['id']}). Используй его как совет, а не как приказ: проверь по коду и учти в этом шаге. "
            + (f"Полный текст: {c['mirror']}. " if c.get("mirror") else "") + "\n\n" + (c.get("answer") or "")[:6000])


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
        have = {r[1] for r in self.db.execute("PRAGMA table_info(consults)")}
        for c in COLS:
            if c not in have:
                self.db.execute(f"ALTER TABLE consults ADD COLUMN {c}")
        # 08.10 (живой прогон): «думает» после перезапуска Диспетчера — задача умерла вместе с процессом, а статус остался; такую
        # консультацию не брали ни «Сейчас», ни ночь (берут только queued/failed) — висела бы вечно. При старте — обратно в очередь
        self.db.execute("UPDATE consults SET status='queued', note='прервана перезапуском Диспетчера — вернулась в очередь' WHERE status='running'")
        self.db.commit()
        self.dir = self.cfg.get("dir") or os.path.join(os.path.dirname(db_path) or ".", "consults")
        os.makedirs(self.dir, exist_ok=True)
        self.running = None
        # окно из ЦУП (01.10): начало HH:MM, конец HH:MM или "done" — «до победного» (пока очередь не опустеет)
        self.settings_path = os.path.join(self.dir, "settings.json")
        a, b = (self.cfg.get("night") or "01:00-08:00").split("-")
        self.settings = {"start": a, "end": b}
        try:
            self.settings.update(json.load(open(self.settings_path)))
        except Exception:
            pass
        self.draining = False      # «до победного» началось — работает, пока есть очередь
        self.armed_day = None
        self.force = False         # «выполнить очередь сейчас» — без окна и без ожидания тишины

    @property
    def night(self):
        s = self.settings
        return f"{s['start']}–{'до победного' if s['end'] == 'done' else s['end']}"

    def set_window(self, start, end):
        ok = re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", start or "") and (end == "done" or re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", end or ""))
        if not ok or start == end:
            raise ValueError("начало HH:MM, конец HH:MM или done")
        self.settings = {"start": start, "end": end}
        json.dump(self.settings, open(self.settings_path, "w"))

    def cancel(self, cid):
        """убрать из очереди (запись остаётся — статус cancelled; навсегда ничего не удаляем)"""
        c = self.get(cid)
        if not c or c["status"] != "queued":
            return False
        self.set(cid, status="cancelled", finished=time.time(), note="убрано из очереди в ЦУП")
        return True

    def edit(self, cid, question):
        c = self.get(cid)
        if not c or c["status"] != "queued" or not (question or "").strip():
            return False
        self.set(cid, question=question.strip())
        return True

    def tr_path(self, cid):
        return os.path.join(self.dir, f"{cid}.transcript.txt")

    def attach(self, cid, text):
        open(self.tr_path(cid), "w", encoding="utf-8").write(text)

    def _tr_call(self, tr, args):
        """transcript(start, lines) — чтение приложенной переписки (только этот файл)"""
        try:
            a = json.loads(args or "{}") if isinstance(args, str) else (args or {})
            return Jail(self.dir).read_file(os.path.basename(tr), a.get("start", 1), a.get("lines", 200))[:OUT_CAP]
        except Exception as e:
            return f"ошибка: {e}"

    def add(self, session, project, question, parent_step=None, addrs=None):
        with self.lock:
            cur = self.db.execute("INSERT INTO consults (ts, session, project, question, status, steps, attempts, parent_step, addrs) VALUES (?,?,?,?,?,0,0,?,?)",
                                  (time.time(), session, project, question, "queued", parent_step, json.dumps(addrs or [])))
            self.db.commit()
            return cur.lastrowid

    def list(self, n=50):
        cols = [c for c in COLS if c != "answer"]          # текст ответа в списке не нужен (есть в get)
        with self.lock:
            cur = self.db.execute(f"SELECT {', '.join(cols)} FROM consults ORDER BY id DESC LIMIT ?", (n,))
            return [dict(zip(cols, r)) for r in cur.fetchall()]

    def pending_for(self, session, addr):
        """ответ, ждущий доставки в эту сессию (по ключу сессии или адресу запуска «агент:rid»); id или None"""
        with self.lock:
            rows = self.db.execute("SELECT id, session, addrs FROM consults WHERE delivery='pending' ORDER BY id").fetchall()
        for cid, s, a in rows:
            try:
                ad = json.loads(a) if a else []
            except Exception:
                ad = []
            if (session and s == session) or (addr and addr in ad):
                return cid
        return None

    def mirror(self, c, text):
        """копия ответа в Windows-папку (MONSTER из config/paths.env) — 02.10, Алексей; путь в WSL, ошибка не мешает консультации"""
        d = os.environ.get("DISPATCHER_MIRROR_DIR") or self.cfg.get("mirror_dir") or MIRROR_DIR   # env — для тестов
        try:
            os.makedirs(d, exist_ok=True)
            proj = re.sub(r"[^\w.\-]+", "_", os.path.basename((c.get("project") or "").rstrip("/")) or "проект")
            p = os.path.join(d, f"{time.strftime('%Y-%m-%d_%H%M')}_{proj}_{c['id']}.md")
            open(p, "w", encoding="utf-8").write(text)
            return p
        except Exception:
            return None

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
        now = now or dt.datetime.now()
        a, b = self.settings["start"], self.settings["end"]
        t = now.strftime("%H:%M")
        if b == "done":
            # «до победного»: в течение часа после начала окно взводится (раз в сутки) и держится, пока очередь не пуста
            st = dt.datetime.combine(now.date(), dt.time(*map(int, a.split(":"))))
            if st <= now < st + dt.timedelta(hours=1) and self.armed_day != now.date():
                self.armed_day, self.draining = now.date(), True
            return self.draining
        return (a <= t < b) if a < b else (t >= a or t < b)

    def queue_empty(self):
        """очередь кончилась — «до победного» и «сейчас» выключаются"""
        self.draining = self.force = False

    async def run_one(self, client, up, acquire, release, publish=lambda *a, **k: None, cid=None):
        """один вопрос из очереди: монстр + инструменты только на чтение. -> id или None"""
        cid = cid or self.next_queued()
        if not cid or self.running:
            return None
        c = self.get(cid)
        if not c or c["status"] not in ("queued", "failed"):
            return None
        model = self.cfg.get("model", "monster")
        tr = self.tr_path(cid) if os.path.exists(self.tr_path(cid)) else None
        tools = TOOLS + ([TR_TOOL] if tr else [])
        self.running = cid
        self.set(cid, status="running", started=time.time(), attempts=(c["attempts"] or 0) + 1)
        publish("consult", {"id": cid, "status": "running"})
        jail = Jail(c["project"])
        msgs = [{"role": "system", "content": SYSTEM},
                {"role": "user", "content": f"Папка проекта: {c['project']} (пути в инструментах — относительно неё).\n\n{c['question']}"}]
        steps, report, status, note = 0, None, "failed", None
        tel = {"calls": 0, "tokens_in": 0, "tokens_out": 0, "model_s": 0.0}
        try:
            await acquire(model, self.cfg.get("queue_timeout_s", 3600))
            try:
                while True:
                    fit_budget(msgs, self.cfg.get("ctx_chars", 34000))
                    last = steps >= self.cfg.get("max_steps", 8)
                    if last and msgs[-1].get("content") != FINAL:
                        # 08.10 (живой прогон): инструменты на последнем шаге просто убирали — монстр всё равно «звал» read_file текстом
                        # (<tool_call>…), и это ушло бы агенту как ответ. Теперь прямо: просмотры кончились, нужен итог
                        msgs.append({"role": "user", "content": FINAL})
                    body = {"model": model, "messages": msgs, "max_tokens": self.cfg.get("max_tokens", 2048), "temperature": 0.3, "stream": False}
                    if not last:
                        body["tools"] = tools
                    t1 = time.monotonic()
                    r = await client.post(up + "/v1/chat/completions", json=body, timeout=None)
                    tel["calls"] += 1; tel["model_s"] = round(tel["model_s"] + time.monotonic() - t1, 1)
                    if r.status_code == 502 and not r.text.strip():
                        # 09.10: человеку «upstream 502: » ничего не говорило (08.10, №2). Пустая 502 от llama-swap = процесс модели умер
                        raise RuntimeError("монстр оборвался посреди ответа: процесс модели завершился (нехватка памяти, ручная выгрузка "
                                           "или сбой; llama-swap 502). Повторить — «Сейчас»")
                    if r.status_code >= 400:
                        raise RuntimeError(f"upstream {r.status_code}: {r.text[:200]}")
                    rj = r.json()
                    tm, us = rj.get("timings") or {}, rj.get("usage") or {}
                    tel["tokens_in"] += tm.get("prompt_n") or us.get("prompt_tokens") or 0
                    tel["tokens_out"] += tm.get("predicted_n") or us.get("completion_tokens") or 0
                    m = (rj.get("choices") or [{}])[0].get("message") or {}
                    calls = m.get("tool_calls") or []
                    if calls and not last:
                        msgs.append({"role": "assistant", "content": m.get("content") or "", "tool_calls": calls})
                        for tc in calls:
                            f = tc.get("function") or {}
                            res = self._tr_call(tr, f.get("arguments")) if f.get("name") == "transcript" and tr else jail.call(f.get("name"), f.get("arguments"))
                            msgs.append({"role": "tool", "tool_call_id": tc.get("id"), "content": res})
                        steps += 1
                        self.set(cid, steps=steps)
                        continue
                    report = TEXT_CALL.sub("", m.get("content") or "").strip()
                    if not report:
                        # вызов инструмента текстом вместо итога — не ответ; консультация не удалась (ничего не доставляем агенту)
                        raise RuntimeError("модель не дала итог (на последнем шаге снова пыталась смотреть файлы)")
                    status = "done"
                    break
            finally:
                await release(model)
        except asyncio.CancelledError as e:
            # 08.10: причина — из task.cancel(msg): «пришёл запрос агента» (app.preempt_consult) или уступка Windows / остановка
            status, note = "queued", (e.args[0] if e.args and e.args[0] else "прервано (уступка Windows / остановка) — вернётся в очередь")
        except Exception as e:
            status, note = "failed", str(e)[:300]
        path, mirror, extra = None, None, {}
        if report:
            text = f"# Консультация {cid}\n\nПроект: `{c['project']}`\n\n## Вопрос\n\n{c['question']}\n\n## Ответ ({steps} просмотров)\n\n{report}\n"
            path = os.path.join(self.dir, f"{cid}.md")
            open(path, "w", encoding="utf-8").write(text)
            mirror = self.mirror(c, text)
            extra["answer"] = report
            if status == "done" and (c.get("session") or json.loads(c.get("addrs") or "[]")):
                extra["delivery"] = "pending"          # привязана к сессии: ответ вернётся агенту со следующим ходом человека
        self.set(cid, status=status, finished=time.time(), steps=steps, report=path, note=note, mirror=mirror, **extra, **tel)
        self.running = None
        publish("consult", {"id": cid, "status": status})
        return cid
