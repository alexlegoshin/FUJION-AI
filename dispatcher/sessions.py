"""B2 (ТЗ §4, §4а): сессия / ход / запрос + адаптеры агентов.
Сессия — заголовок агента → адрес запуска /a/<агент>/<id> → отпечаток (UA + начало system + первое сообщение пользователя).
Ход — хэш последнего НАСТОЯЩЕГО сообщения пользователя (служебные «продолжай» после сжатия — не ход).
Запрос — повтор (то же тело ≤ 60 с), сжатие истории (резкое падение числа сообщений), служебный (заголовок, сводка),
дельта новых сообщений и ошибки инструментов среди НИХ (старые ошибки из истории заново не считаются — ТЗ §4 ур. 3)."""
import hashlib, json, re, threading, time

ERR = re.compile(r"Traceback \(most recent call last\)|\bError\b|FAILED|exit code:? [1-9]|returned non-zero|command not found|No such file", re.I)


def h(s):
    return hashlib.sha256(s.encode("utf-8", "replace")).hexdigest()[:16]


def text_of(c):
    if isinstance(c, str):
        return c
    if isinstance(c, list):
        out = []
        for b in c:
            if isinstance(b, dict):
                if b.get("type") == "text":
                    out.append(b.get("text", ""))
                elif b.get("type") == "tool_result":
                    out.append(text_of(b.get("content")))
        return "\n".join(out)
    return ""


def system_text(body):
    s = text_of(body.get("system")) if body.get("system") else ""
    for m in body.get("messages") or []:
        if m.get("role") in ("system", "developer"):
            s += "\n" + text_of(m.get("content"))
    return s.strip()


REMINDER = re.compile(r"<system-reminder>.*?(</system-reminder>|$)", re.S)
LOCAL_COMMAND = re.compile(r"^\s*<(?P<tag>local-command-caveat|command-name|command-message|command-args|local-command-stdout|local-command-stderr|bash-stdout)\b[^>]*>.*?</(?P=tag)>\s*", re.S)


def clean_user_text(text):
    text = REMINDER.sub("", text).strip()
    while LOCAL_COMMAND.match(text):
        text = LOCAL_COMMAND.sub("", text, count=1).strip()
    return text


def user_text(m):
    """текст, написанный человеком: только текстовые блоки, без результатов инструментов и без служебных
    <system-reminder> (01.10: claude-code кладёт их от имени пользователя в каждый запрос, вместе с tool_result —
    Диспетчер считал это новым ходом: 140 «ходов» за сессию, счётчики неудач обнулялись каждый запрос)"""
    c = m.get("content")
    if isinstance(c, str):
        parts = [c]
    elif isinstance(c, list):
        parts = [b.get("text", "") for b in c if isinstance(b, dict) and b.get("type") == "text"]
    else:
        parts = []
    return "\n".join(clean_user_text(p) for p in parts).strip()


def is_user_msg(m):
    """настоящее сообщение пользователя: role=user и есть текст человека (не только tool_result / system-reminder)"""
    return m.get("role") == "user" and bool(user_text(m))


def _is_mark(t, markers):
    """блок текста — служебная вставка агента: маркер «^текст» — совпадение по началу блока, без «^» — вхождение"""
    t = t.strip()
    for c in markers:
        if (t.startswith(c[1:]) if c.startswith("^") else c in t):
            return True
    return False


def human_text(msgs, i, markers=()):
    """текст ЧЕЛОВЕКА в msgs[i] (02.10, для ВСЕХ агентов) или "", если это не ход человека. Не человек — блоки текста с маркерами
    (continue_markers: общие + агента; «^…» — по началу блока): прерывание claude-code, уведомления о фоновых задачах, nudge-вставки
    hermes, «Attached media from tool result…» opencode и т.п. Исключается сам БЛОК, а не сообщение: у hermes часть служебных заметок
    идёт в одном сообщении с настоящим текстом человека — тот остаётся. Служебные <system-reminder> вырезаются всегда.
    07.10: правило «user СРАЗУ после role=tool — не человек» (02.10) убрано: человек ВКЛИНИВАЕТСЯ — Esc посреди вызова инструмента или
    сообщение, набранное, пока агент работает (opencode ставит его сразу после результата инструмента). Такие сообщения Диспетчер не
    видел: шаг не открывался, подпись и оценка сложности шли по старому сообщению (живой прогон TutorScope)."""
    m = msgs[i]
    if m.get("role") != "user":
        return ""
    c = m.get("content")
    if isinstance(c, str):
        blocks = [c]
    elif isinstance(c, list):
        blocks = [b.get("text", "") for b in c if isinstance(b, dict) and b.get("type") == "text"]
    else:
        blocks = []
    keep = []
    for b in blocks:
        b = clean_user_text(b)
        if b and not _is_mark(b, markers):
            keep.append(b)
    return "\n".join(keep).strip()


def is_human(msgs, i, markers=()):
    return bool(human_text(msgs, i, markers))


def tool_results(msgs):
    """тексты результатов инструментов: OpenAI role=tool, Anthropic tool_result (+ is_error)"""
    out = []
    for m in msgs:
        if m.get("role") == "tool":
            out.append((text_of(m.get("content")), False))
        elif m.get("role") == "user" and isinstance(m.get("content"), list):
            for b in m["content"]:
                if isinstance(b, dict) and b.get("type") == "tool_result":
                    out.append((text_of(b.get("content")), bool(b.get("is_error"))))
    return out


class Sessions:
    def __init__(self, adapters):
        self.ad = adapters or {}
        self.s = {}
        self.lock = threading.Lock()

    def adapter(self, agent):
        base = dict(self.ad.get("default", {}))
        own = self.ad.get(agent or "", {})
        marks = list(base.get("continue_markers") or []) + list(own.get("continue_markers") or [])   # маркеры общие + агента (не заменяют друг друга)
        base.update(own)
        if marks:
            base["continue_markers"] = marks
        return base

    def classify(self, body, headers, client, agent, sid_addr):
        """-> dict с полями для журнала и маршрута. Меняет состояние сессии."""
        ad = self.adapter(agent)
        hl = {k.lower(): v for k, v in headers.items()}
        msgs = body.get("messages") or []
        sys_t = system_text(body)
        # ---- сессия
        sid = next((hl[x.lower()] for x in ad.get("session_headers", []) if hl.get(x.lower())), None)
        how = "заголовок" if sid else None
        if not sid and sid_addr:
            sid, how = sid_addr, "адрес"
        if not sid:
            first_user = next((user_text(m) for m in msgs if is_user_msg(m)), "")
            sid, how = "fp:" + h(hl.get("user-agent", "") + sys_t[:2048] + first_user[:2048]), "отпечаток"
        sid = f"{agent or client}:{sid}"
        parent = next((hl[x.lower()] for x in ad.get("parent_headers", []) if hl.get(x.lower())), None)
        # ---- служебный запрос
        service = None
        for kind, prefixes in (ad.get("service_system_prefixes") or {}).items():
            if any(sys_t.startswith(p) or p in sys_t[:400] for p in prefixes):
                service = kind
        if not service and msgs:
            # 01.10 вечер: запрос сжатия истории (claude-code / kimi кладут просьбу в последнее сообщение, hermes — в системное)
            # 07.10: начало КАЖДОГО текстового блока, не склейки — claude-code перед просьбой о сжатии кладёт в то же сообщение
            # <system-reminder> с файлами (46K символов), маркер уходил за 3000-й символ и сжатие шло новым ходом человека (шаг 28)
            # 08.10: бывает и в ОДНОМ блоке (список skills 5.5K + просьба) — начало блока считается после вырезания напоминаний
            # (просто снять лимит нельзя: в напоминаниях — прочитанные файлы, маркер там может встретиться как текст)
            # 08.10 вечер: и не только в ПОСЛЕДНЕМ сообщении — claude-code положил просьбу в предпоследнее, а последним — отдельное
            # сообщение с одним <system-reminder> (счётчик токенов): сжатие снова пошло ходом (шаг 51). Смотрим все сообщения
            # пользователя после последнего ответа ассистента
            tail = []
            for m in reversed(msgs):
                if m.get("role") == "assistant":
                    break
                if m.get("role") == "user":
                    tail.append(m.get("content"))
            blocks = [t for c in tail for t in ([c] if isinstance(c, str) else [b.get("text", "") for b in c or [] if isinstance(b, dict)])]
            heads = [REMINDER.sub("", t).lstrip()[:3000] for t in blocks]
            for kind, marks in (ad.get("service_text_markers") or {}).items():
                if any(mk in sys_t[:600] or any(mk in t for t in heads) for mk in marks):
                    service = kind
        if not service and not body.get("tools") and isinstance(body.get("max_tokens"), int) and body["max_tokens"] <= ad.get("service_max_tokens", 0):
            service = "короткий без инструментов"
        # ---- последнее настоящее сообщение пользователя (служебные «продолжай» — мимо)
        cont = ad.get("continue_markers", [])
        u, ui = "", -1
        for i in range(len(msgs) - 1, -1, -1):
            t = human_text(msgs, i, cont)
            if t:
                u, ui = t, i
                break
        last_asst = max((i for i, m in enumerate(msgs) if m.get("role") == "assistant"), default=-1)
        first_user = next((i for i, m in enumerate(msgs) if m.get("role") == "user"), -1)
        uh = h(u) if u else None
        bh = h(json.dumps(body, sort_keys=True, ensure_ascii=False))
        now = time.time()
        with self.lock:
            st = self.s.setdefault(sid, dict(turn=0, last_user=None, n_msgs=0, last_body=None, last_body_ts=0, requests=0, agent=agent, how=how, parent=parent))
            r = dict(session=sid, session_how=how, parent=parent, service=service, turn=st["turn"], turn_new=0, retry=0, compaction=0, delta_msgs=0, tool_errors=0, delta_tools=0)
            # 08.10: окно повтора — час (было 60 с): kimi переспрашивал оборванный ответ через 5–9 мин (таймаут клиента), а такое
            # тело засчитывалось новой попыткой — лестница видела «застревание» и поднимала ступени. То же тело — ничего нового от агента
            if bh == st["last_body"] and now - st["last_body_ts"] <= 3600:
                r["retry"] = 1                         # повтор после сбоя — не попытка, не оценка
            elif service:
                pass                                   # служебное не трогает ход и счётчики
            else:
                n = len(msgs)
                if st["n_msgs"] >= 6 and n < st["n_msgs"] * 0.5:
                    r["compaction"] = 1                # сжатие истории — продолжение хода, даже если «последнее user» сменилось
                    # 09.10 (живой прогон claude/TutorScope): Esc + новое сообщение, а claude-code сжал историю на отправке — сжатая
                    # история и новый текст человека пришли ОДНИМ запросом, ход проглатывался (шаг не открылся). Новый ход — если текст
                    # новый и стоит после последнего ответа ассистента (только что набран), и это не первое user-сообщение (сводка)
                    if uh and uh != st["last_user"] and ui > last_asst and ui > first_user:
                        st["turn"] += 1; r["turn_new"] = 1
                        st["n_msgs_turn0"] = n
                    if uh:
                        st["last_user"] = uh
                elif uh and uh != st["last_user"]:
                    st["turn"] += 1; st["last_user"] = uh; r["turn_new"] = 1
                    st["n_msgs_turn0"] = n
                if not r["compaction"]:
                    new = msgs[st["n_msgs"]:] if n > st["n_msgs"] else []
                    r["delta_msgs"] = len(new)
                    tr = tool_results(new)
                    r["delta_tools"] = len(tr)
                    r["tool_errors"] = sum(1 for t, is_err in tr if is_err or ERR.search(t or ""))
                st["n_msgs"] = n
                r["turn"] = st["turn"]
            st["last_body"], st["last_body_ts"] = bh, now
            st["requests"] += 1
        return r

    def snapshot(self):
        with self.lock:
            return {k: {x: v[x] for x in ("turn", "n_msgs", "requests", "agent", "how", "parent")} for k, v in self.s.items()}
