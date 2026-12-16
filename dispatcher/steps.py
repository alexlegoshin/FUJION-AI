"""Шаги агентов (01.10, идея Алексея): таблица agent_steps — один шаг = один ход человека в сессии агента (новое сообщение).
Только агенты (не чат ЦУП). Перед шагом текущая модель вслепую оценивает задачу: типы (несколько), общая сложность 1–10 и
8 осей 1–10 с якорями. Диспетчер дописывает свою оценку контекста, выбор модели и почему, ступень, фиксацию, форму агента,
режимы (авто/вручную, разрешения); по ходу шага копится телеметрия (запросы, токены, скорость, инструменты, эскалации);
в конце — время шага и оценка человека 1–7 (+ его оценка сложности). Ночной консультант — строки kind='consult'
со ссылкой на шаг сессии (parent_step). Нет данных — NULL (= NaN в pandas / в CSV-выгрузке).

Кэш промпта агента оценка не ломает: llama-server держит вытесненный слот в RAM (--cache-ram, по умолчанию 8 ГБ) и
возвращает его следующим запросом агента — замер 01.10 на omni-q6: 13 320 токенов из кэша, 1.3 с вместо 127 с."""
import json, math, sqlite3, threading, time

# ---------------------------------------------------------------- типы задач (несколько сразу)
TYPES = {
    "bugfix": "исправить ошибку или падение в существующем коде",
    "feature": "добавить возможность в существующий проект",
    "script": "написать новый скрипт или небольшую программу с нуля",
    "refactor": "переделать или почистить код без изменения поведения",
    "tests": "написать, запустить или починить тесты",
    "code_read": "разобраться в коде, объяснить его, сделать ревью",
    "repo_study": "изучить чужой репозиторий (GitHub): устройство, историю, issues",
    "build_env": "сборка, установка, зависимости, окружение, CI",
    "sysadmin": "файлы и папки, процессы, сеть, настройки Windows или Linux",
    "hardware": "железо, драйверы, датчики, устройства",
    "data": "данные: таблицы, CSV/Excel, базы, анализ, графики",
    "web_search": "найти информацию в интернете",
    "papers": "найти и разобрать научные работы",
    "docs_lookup": "найти ответ в документации или справке",
    "latex": "оформить документ в LaTeX (записка, статья, отчёт)",
    "slides": "подготовить презентацию",
    "writing": "написать или отредактировать текст: отчёт, письмо, README",
    "translation": "перевод",
    "media": "картинки, видео, звук: создать или обработать",
    "planning": "план, архитектура, сравнение вариантов — решение без исполнения",
    "question": "короткий вопрос, ответ без работы с файлами",
    "other": "ничего из перечисленного",
}

# ---------------------------------------------------------------- шкалы 1–10 с якорями 1 / 4 / 7 / 10
COMPLEXITY = "общая сложность: 1 тривиально (минута) · 4 обычная задача (до получаса) · 7 сложная (часы, несколько подходов) · 10 на пределе возможного"
AXES = {
    "context": "объём материала, который надо держать в голове: 1 одно сообщение · 4 несколько файлов или страниц · 7 модуль, десятки файлов · 10 весь большой проект или много документов",
    "reasoning": "глубина рассуждения: 1 механическое действие · 4 простая логика · 7 нетривиальный алгоритм, поиск причины · 10 математика, тонкая архитектура",
    "steps": "длина работы (действий агента): 1 одно · 4 около пяти · 7 около двадцати · 10 больше пятидесяти",
    "knowledge": "специальные знания: 1 общеизвестное · 4 обычная библиотека или инструмент · 7 узкая область · 10 редкая экспертиза",
    "ambiguity": "неясность постановки: 1 точное задание · 4 понятно, мелкие пробелы · 7 надо додумывать или уточнять · 10 цель размыта",
    "risk": "цена ошибки: 1 ничего не сломать · 4 легко откатить · 7 можно испортить данные или проект · 10 необратимо (удаление, система, деньги)",
    "external": "зависимость от внешнего мира (интернет, Windows, железо, сервисы): 1 нет · 4 немного · 7 существенно · 10 почти вся задача снаружи",
    "verify": "трудность проверки результата: 1 очевидно или есть тесты · 4 легко проверить вручную · 7 нужна внимательная проверка · 10 проверит только эксперт",
}
SCORES = {7: "Блестяще", 6: "Отлично", 5: "Хорошо", 4: "Нормально", 3: "Плохо", 2: "Очень плохо", 1: "Провал"}

SCHEMA = {"type": "object", "properties": dict(
    {"types": {"type": "array", "items": {"type": "string", "enum": list(TYPES)}, "minItems": 1, "maxItems": 4},
     "complexity": {"type": "integer", "minimum": 1, "maximum": 10}},
    **{a: {"type": "integer", "minimum": 1, "maximum": 10} for a in AXES},
    note={"type": "string", "maxLength": 160}),
    "required": ["types", "complexity", *AXES, "note"]}

PROMPT = ("Оцени задачу, которую человек дал ИИ-агенту (агент работает в папке проекта: читает и пишет файлы, запускает команды, "
          "ходит в интернет). Ничего не решай — только оцени. Ответ — строго JSON.\n\n"
          "types — от 1 до 4 типов задачи (задача может быть сразу нескольких типов):\n"
          + "".join(f"  {k}: {v}\n" for k, v in TYPES.items())
          + f"\ncomplexity — {COMPLEXITY}\n\nОси, каждая 1–10:\n" + "".join(f"  {k}: {v}\n" for k, v in AXES.items())
          + "\nnote — одна короткая фраза: что главное в задаче.\n\n")


def ctx_score(tokens):
    """оценка контекста Диспетчером на той же шкале 1–10: логарифм — 2K→1, 8K→3, 32K→5, 128K→7, 512K→9, ≥1M→10"""
    if not tokens:
        return None
    return max(1, min(10, round(math.log2(max(tokens, 1000) / 1000))))


def triage_text(user, prev_user=None, project=None):
    t = PROMPT + f"Задача (сообщение человека):\n{user[:6000]}\n"
    if prev_user:
        t += f"\nПредыдущее сообщение человека в этой сессии (для контекста):\n{prev_user[:1000]}\n"
    if project:
        t += (f"\nПапка проекта: {project.get('files', 0)} текстовых файлов, ~{project.get('tokens', 0) // 1000}K токенов"
              + (f"; крупные: {', '.join(x['path'] for x in project.get('largest', [])[:5])}" if project.get("largest") else "") + "\n")
    return t


async def triage(client, up, model, user, prev_user=None, project=None, timeout=120):
    """-> (dict | None, мс, ошибка). Вслепую: без слова о маршруте и моделях; temp 0, без рассуждения, строгий JSON."""
    body = {"model": model, "messages": [{"role": "user", "content": triage_text(user, prev_user, project)}], "max_tokens": 260,
            "temperature": 0, "cache_prompt": True, "chat_template_kwargs": {"enable_thinking": False},
            "response_format": {"type": "json_schema", "json_schema": {"name": "step_triage", "schema": SCHEMA}}}
    t0 = time.monotonic()
    try:
        r = await client.post(up + "/v1/chat/completions", json=body, timeout=timeout)
        r.raise_for_status()
        j = json.loads(r.json()["choices"][0]["message"]["content"])
        types = j.get("types") if isinstance(j, dict) else None
        types = [x for x in types if isinstance(x, str) and x in TYPES] if isinstance(types, list) else []
        if not types or type(j.get("complexity")) is not int or not 1 <= j["complexity"] <= 10:
            return None, round((time.monotonic() - t0) * 1000), "некорректные поля оценки"
        j["types"] = list(dict.fromkeys(types))
        if not isinstance(j.get("note"), str):
            j["note"] = ""
        for a in AXES:
            if not (type(j.get(a)) is int and 1 <= j[a] <= 10):
                j[a] = None
        return j, round((time.monotonic() - t0) * 1000), None
    except json.JSONDecodeError:
        return None, round((time.monotonic() - t0) * 1000), "некорректный JSON оценки"
    except Exception as e:
        # 07.10: у таймаута httpx str(e) пустой — в шаг писалось triage_err="", и ЦУП вечно показывал «оценивает…»
        msg = f"таймаут {timeout} с" if "Timeout" in type(e).__name__ else (str(e) or type(e).__name__)
        return None, round((time.monotonic() - t0) * 1000), msg[:200]


# ---------------------------------------------------------------- таблица
COLS = [
    # что и где
    "ts_start", "ts_end", "dur_s", "kind", "agent", "session", "addr", "project", "turn", "parent_step", "consult_id",
    "user_hash", "user_preview", "user_chars",
    # режимы
    "mode", "perms", "policy",
    # фиксация
    "pinned", "pin_scope", "pin_model", "pin_think", "pin_form",
    # оценка контекста Диспетчером
    "ctx_request", "project_files", "project_tokens", "ctx_score",
    # выбор в начале шага и итог в конце
    "model_start", "think_start", "form_start", "rung_start", "rung_label_start", "route_why",
    "model_end", "think_end", "form_end", "rung_end", "rung_label_end", "escalations", "esc_why",
    # оценка задачи моделью
    "triage_model", "triage_ms", "triage_err", "types", "complexity", *[f"ax_{a}" for a in AXES], "triage_note",
    # телеметрия
    "requests", "errors", "stops", "tokens_in", "tokens_cached", "tokens_out", "ctx_peak", "prompt_s", "gen_s", "model_s",
    "tps_in", "tps_out", "tool_calls", "tool_errors", "keepalives", "hops", "compactions", "think_requests",
    # человек
    "user_score", "user_label", "user_complexity", "user_note", "rated_ts",
]
SUMS = ("requests", "errors", "stops", "tokens_in", "tokens_cached", "tokens_out", "prompt_s", "gen_s", "model_s",
        "tool_calls", "tool_errors", "keepalives", "hops", "compactions", "think_requests", "escalations")


class Steps:
    def __init__(self, db_path, label_fn=None):
        self.lock = threading.Lock()
        self.db = sqlite3.connect(db_path, check_same_thread=False)
        self.db.execute("CREATE TABLE IF NOT EXISTS agent_steps (id INTEGER PRIMARY KEY)")
        have = {r[1] for r in self.db.execute("PRAGMA table_info(agent_steps)")}
        for c in COLS:
            if c not in have:
                self.db.execute(f"ALTER TABLE agent_steps ADD COLUMN {c}")
        self.db.execute("CREATE TABLE IF NOT EXISTS agent_step_types (step_id INTEGER, type TEXT)")   # многотиповость: строка на тип
        self.db.execute("CREATE INDEX IF NOT EXISTS agent_steps_session ON agent_steps(session)")
        self.db.commit()
        self.label = label_fn or (lambda session, rung: None)

    def _insert(self, row):
        keys = [k for k in COLS if row.get(k) is not None]
        with self.lock:
            # 07.10: номер — больше всех, что были (и в корзине): SQLite без AUTOINCREMENT отдаёт удалённый последний id заново —
            # слитый в корзину шаг 28 «воскрес» новым шагом 28, и номер шага в журнале запросов стал двусмысленным
            self.db.execute("CREATE TABLE IF NOT EXISTS agent_steps_trash (step_id INTEGER, ts REAL, why TEXT, row TEXT)")
            nid = 1 + max(self.db.execute("SELECT COALESCE(MAX(id), 0) FROM agent_steps").fetchone()[0],
                          self.db.execute("SELECT COALESCE(MAX(step_id), 0) FROM agent_steps_trash").fetchone()[0])
            cur = self.db.execute(f"INSERT INTO agent_steps (id, {', '.join(keys)}) VALUES (?, {', '.join('?' * len(keys))})", [nid] + [row[k] for k in keys])
            sid = cur.lastrowid
            for t in row.get("_types") or []:
                self.db.execute("INSERT INTO agent_step_types VALUES (?, ?)", (sid, t))
            self.db.commit()
        return sid

    def get(self, sid):
        with self.lock:
            r = self.db.execute(f"SELECT id, {', '.join(COLS)} FROM agent_steps WHERE id=?", (sid,)).fetchone()
        return dict(zip(["id"] + COLS, r)) if r else None

    def update(self, sid, **kw):
        if not kw:
            return
        with self.lock:
            self.db.execute(f"UPDATE agent_steps SET {', '.join(k + '=?' for k in kw)} WHERE id=?", (*kw.values(), sid))
            self.db.commit()

    def open(self, rec, info):
        """начало шага: rec — запись журнала первого запроса, info — выбор Диспетчера (модель, ступень, фиксация, режимы, проект)"""
        row = dict(info, ts_start=rec["ts"], kind="agent", agent=rec.get("agent"), session=rec.get("session"), turn=rec.get("turn"),
                   user_hash=rec.get("user_hash"), user_preview=(rec.get("user_preview") or "")[:500], user_chars=info.get("user_chars"),
                   ctx_request=rec.get("est_tokens"))
        row["ctx_score"] = ctx_score((row.get("ctx_request") or 0) + (row.get("project_tokens") or 0))
        return self._insert(row)

    def set_triage(self, sid, j, model, ms, err):
        kw = dict(triage_model=model, triage_ms=ms, triage_err=err)
        if j:
            kw.update(types=",".join(j["types"]), complexity=j["complexity"], triage_note=(j.get("note") or "")[:300],
                      **{f"ax_{a}": j.get(a) for a in AXES})
        self.update(sid, **kw)
        if j:
            with self.lock:
                self.db.executemany("INSERT INTO agent_step_types VALUES (?, ?)", [(sid, t) for t in j["types"]])
                self.db.commit()

    def absorb(self, sid, rec):
        """запрос шага закончился — копим телеметрию; конец шага = конец последнего запроса"""
        s = self.get(sid)
        if not s:
            return
        num = lambda v: v or 0
        prev_rung = s["rung_end"] if s["rung_end"] is not None else s["rung_start"]
        kw = {k: num(s[k]) for k in SUMS}
        kw["requests"] += 1
        kw["errors"] += int((rec.get("status") or 0) >= 400 or rec.get("status") == 499)
        kw["stops"] += int(bool(rec.get("note")) and str(rec.get("note")).startswith(("вершина", "relief", "уступил", "не влезает", "таймаут")))
        kw["tokens_in"] += num(rec.get("prompt_n")); kw["tokens_cached"] += num(rec.get("cache_n")); kw["tokens_out"] += num(rec.get("gen_n"))
        kw["prompt_s"] = round(kw["prompt_s"] + num(rec.get("prompt_ms")) / 1000, 2); kw["gen_s"] = round(kw["gen_s"] + num(rec.get("gen_ms")) / 1000, 2)
        kw["model_s"] = round(kw["model_s"] + num(rec.get("sec")), 2)
        kw["tool_calls"] += num(rec.get("delta_tools")); kw["tool_errors"] += num(rec.get("tool_errors"))
        kw["keepalives"] += num(rec.get("keepalives")); kw["hops"] += num(rec.get("hops"))
        kw["compactions"] += int(bool(rec.get("compaction"))); kw["think_requests"] += int(bool(rec.get("think")))
        if rec.get("rung") is not None and prev_rung is not None and rec["rung"] > prev_rung:
            kw["escalations"] += rec["rung"] - prev_rung
            if rec.get("esc_why"):
                kw["esc_why"] = "; ".join(x for x in [s["esc_why"], rec["esc_why"]] if x)[:1000]
        peak = num(rec.get("prompt_n")) + num(rec.get("cache_n"))
        now = time.time()
        kw.update(ts_end=now, dur_s=round(now - s["ts_start"], 1), ctx_peak=max(num(s["ctx_peak"]), peak) or None,
                  tps_in=round(kw["tokens_in"] / kw["prompt_s"], 1) if kw["prompt_s"] else None,
                  tps_out=round(kw["tokens_out"] / kw["gen_s"], 1) if kw["gen_s"] else None,
                  model_end=rec.get("model") or s["model_end"], think_end=rec.get("think"), form_end=rec.get("form"))
        if rec.get("rung") is not None:
            kw.update(rung_end=rec["rung"], rung_label_end=self.label(rec.get("session"), rec["rung"]))
        self.update(sid, **{k: v for k, v in kw.items() if v is not None or k in ("tps_in", "tps_out")})

    def rate(self, sid, score=None, complexity=None, note=None):
        kw = {"rated_ts": time.time()}
        if score is not None:
            kw.update(user_score=score, user_label=SCORES[score])
        if complexity is not None:
            kw["user_complexity"] = complexity
        if note:
            kw["user_note"] = note[:500]
        self.update(sid, **kw)

    def from_consult(self, c, parent=None):
        """строка ночного консультанта: вопрос, монстр, время, вызовы и токены; оценка задачи — из шага сессии (parent)"""
        p = self.get(parent) if parent else None
        row = dict(kind="consult", agent="consultant", session=c.get("session"), project=c.get("project"), parent_step=parent,
                   consult_id=c["id"], user_preview=(c.get("question") or "")[:500], user_chars=len(c.get("question") or ""),
                   ts_start=c.get("started"), ts_end=c.get("finished"),
                   dur_s=round(c["finished"] - c["started"], 1) if c.get("finished") and c.get("started") else None,
                   model_start="monster", model_end="monster", think_start=0, requests=c.get("calls"), tool_calls=c.get("steps"),
                   tokens_in=c.get("tokens_in"), tokens_out=c.get("tokens_out"), model_s=c.get("model_s"),
                   errors=int(c.get("status") == "failed"), route_why="ночной консультант (только чтение)")
        if p:
            row.update({k: p[k] for k in ("types", "complexity", *[f"ax_{a}" for a in AXES], "triage_note", "addr", "agent")} | {"agent": "consultant"},
                       triage_model=f"шаг {parent}", _types=(p["types"] or "").split(",") if p["types"] else [])
        return self._insert(row)

    def ordinal(self, session, sid):
        """номер шага внутри сессии (1, 2, 3…) — а не id строки общей таблицы"""
        with self.lock:
            return self.db.execute("SELECT COUNT(*) FROM agent_steps WHERE session=? AND kind='agent' AND id<=?", (session, sid)).fetchone()[0]

    def by_consult(self, cid):
        with self.lock:
            r = self.db.execute("SELECT id FROM agent_steps WHERE consult_id=? ORDER BY id DESC LIMIT 1", (cid,)).fetchone()
        return r[0] if r else None

    def list(self, sessions=(), addrs=(), n=200):
        sessions, addrs = [x for x in sessions if x], [x for x in addrs if x]
        if not sessions and not addrs:
            q, args = "", []
        else:
            q = " WHERE " + " OR ".join(([f"session IN ({','.join('?' * len(sessions))})"] if sessions else []) +
                                        ([f"addr IN ({','.join('?' * len(addrs))})"] if addrs else []))
            args = sessions + addrs
        with self.lock:
            cur = self.db.execute(f"SELECT id, {', '.join(COLS)} FROM agent_steps{q} ORDER BY id DESC LIMIT ?", (*args, n))
            return [dict(zip(["id"] + COLS, r)) for r in cur.fetchall()]

    # ---------------- ручная правка (07.10, ЦУП → Управление → «Шаги»): при багах учёта — поправить руками, а не скриптом по базе
    # user_preview (07.10): текст задачи шага — бывает служебной строкой агента, если Диспетчер ошибся с ходом (opencode «!команда»)
    EDITABLE = ("user_score", "user_complexity", "user_note", "types", "complexity", "triage_note", "user_preview")

    def _trash(self, row, why):
        """удалённые/слитые строки не пропадают: таблица agent_steps_trash (id, когда, почему, строка JSON) — «навсегда ничего не удалять»"""
        self.db.execute("CREATE TABLE IF NOT EXISTS agent_steps_trash (step_id INTEGER, ts REAL, why TEXT, row TEXT)")
        self.db.execute("INSERT INTO agent_steps_trash VALUES (?,?,?,?)", (row["id"], time.time(), why, json.dumps(row, ensure_ascii=False)))

    def edit(self, sid, fields):
        """правка полей человека/оценки: user_score (1–7, NULL — снять), user_complexity (0–10), user_note, types (через запятую), complexity, triage_note"""
        kw = {k: v for k, v in fields.items() if k in self.EDITABLE}
        if "user_score" in kw:
            s = kw["user_score"]
            kw["user_label"] = SCORES.get(s) if s is not None else None
            kw["rated_ts"] = time.time()
        if "types" in kw:
            kw["types"] = ",".join(t.strip() for t in str(kw["types"] or "").split(",") if t.strip() in TYPES) or None
        self.update(sid, **kw)
        if "types" in kw:
            with self.lock:
                self.db.execute("DELETE FROM agent_step_types WHERE step_id=?", (sid,))
                self.db.executemany("INSERT INTO agent_step_types VALUES (?, ?)", [(sid, t) for t in (kw["types"] or "").split(",") if t])
                self.db.commit()
        return self.get(sid)

    def remove(self, sid, why="удалён вручную"):
        row = self.get(sid)
        if not row:
            return False
        with self.lock:
            self._trash(row, why)
            self.db.execute("DELETE FROM agent_steps WHERE id=?", (sid,))
            self.db.execute("DELETE FROM agent_step_types WHERE step_id=?", (sid,))
            self.db.commit()
        return True

    def merge(self, into, others):
        """слить шаги others в into: телеметрия суммируется, конец — самый поздний, пик контекста — максимум; оценки человека —
        с into (если там пусто — первая найденная из others); строки others — в корзину"""
        a = self.get(into)
        rows = [r for r in (self.get(o) for o in others if o != into) if r]
        if not a or not rows:
            return None
        kw = {k: sum((r.get(k) or 0) for r in [a] + rows) for k in SUMS}
        kw["ts_end"] = max(r.get("ts_end") or 0 for r in [a] + rows) or None
        kw["ts_start"] = min(r.get("ts_start") or 9e18 for r in [a] + rows)
        kw["dur_s"] = round(kw["ts_end"] - kw["ts_start"], 1) if kw["ts_end"] else a.get("dur_s")
        kw["ctx_peak"] = max((r.get("ctx_peak") or 0) for r in [a] + rows) or None
        # 07.10: ход — последний из слитых той же сессии: иначе Диспетчер видит «ход сессии ≠ ход шага» и открывает новый пустой шаг
        same = [r.get("turn") for r in [a] + rows if r.get("session") == a.get("session") and r.get("turn") is not None]
        if same:
            kw["turn"] = max(same)
        kw["tps_in"] = round(kw["tokens_in"] / kw["prompt_s"], 1) if kw["prompt_s"] else None
        kw["tps_out"] = round(kw["tokens_out"] / kw["gen_s"], 1) if kw["gen_s"] else None
        for k in ("user_score", "user_label", "user_complexity", "user_note", "rated_ts"):
            if a.get(k) is None:
                v = next((r.get(k) for r in rows if r.get(k) is not None), None)
                if v is not None:
                    kw[k] = v
        self.update(into, **kw)
        for r in rows:
            self.remove(r["id"], f"слит в шаг {into}")
        return self.get(into)

    def trash(self, n=50):
        with self.lock:
            self.db.execute("CREATE TABLE IF NOT EXISTS agent_steps_trash (step_id INTEGER, ts REAL, why TEXT, row TEXT)")
            return [{"step_id": r[0], "ts": r[1], "why": r[2], "row": json.loads(r[3])}
                    for r in self.db.execute("SELECT step_id, ts, why, row FROM agent_steps_trash ORDER BY ts DESC LIMIT ?", (n,))]

    def restore(self, sid):
        """вернуть шаг из корзины (последнюю запись с этим id)"""
        with self.lock:
            self.db.execute("CREATE TABLE IF NOT EXISTS agent_steps_trash (step_id INTEGER, ts REAL, why TEXT, row TEXT)")
            r = self.db.execute("SELECT row, rowid FROM agent_steps_trash WHERE step_id=? ORDER BY ts DESC LIMIT 1", (sid,)).fetchone()
            if not r or self.db.execute("SELECT 1 FROM agent_steps WHERE id=?", (sid,)).fetchone():
                return False
            row = json.loads(r[0])
            keys = ["id"] + [k for k in COLS if row.get(k) is not None]
            self.db.execute(f"INSERT INTO agent_steps ({', '.join(keys)}) VALUES ({', '.join('?' * len(keys))})", [row[k] for k in keys])
            self.db.executemany("INSERT INTO agent_step_types VALUES (?, ?)", [(sid, t) for t in (row.get("types") or "").split(",") if t])
            self.db.execute("DELETE FROM agent_steps_trash WHERE rowid=?", (r[1],))
            self.db.commit()
        return True

    def csv(self):
        """вся таблица: пусто -> NaN (как в pandas)"""
        import csv, io
        with self.lock:
            rows = self.db.execute(f"SELECT id, {', '.join(COLS)} FROM agent_steps ORDER BY id").fetchall()
        f = io.StringIO()
        w = csv.writer(f)
        w.writerow(["id"] + COLS)
        for r in rows:
            w.writerow(["NaN" if v is None else v for v in r])
        return f.getvalue()
