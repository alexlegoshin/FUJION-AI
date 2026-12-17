"""Диспетчер ЦУП FUJION — этап B1 (ТЗ_Диспетчер.md §18): прокси агенты → llama-swap.
B1: пропуск обычных и потоковых запросов (OpenAI и Anthropic), keep-alive SSE пока модель грузится/читает промпт (§11),
маршрут `auto` по правилам (§5–6), журнал sqlite (§13), адреса агентов /a/<агент>/<id>/v1 (§4), изоляция free-* (§12).
Не делает пока: сессии/ходы (B2), память и аварии (B4), эскалацию (B5), оценку (B3).

Адреса:  /a/<агент>/<id>/v1/…  — агенты (free-* запрещены)      /offline/v1/…  — только free-* (чат без сети)
         /v1/…                 — вручную (free-* запрещены)      /admin/state, /admin/log — для ЦУП
Запуск:  .venv/bin/python app.py  (порт из dispatcher.yaml или DISPATCHER_PORT)"""
import asyncio, hashlib, json, os, re, sqlite3, threading, time
from contextlib import asynccontextmanager

import anyio, httpx, yaml
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, Response, StreamingResponse

CFG = yaml.safe_load(open(os.environ.get("DISPATCHER_CONFIG", os.path.join(os.path.dirname(os.path.abspath(__file__)), "dispatcher.yaml"))))
UP = os.environ.get("DISPATCHER_UPSTREAM", CFG["upstream"]).rstrip("/")
KA = float(os.environ.get("DISPATCHER_KEEPALIVE", CFG.get("keepalive_s", 10)))
PROFILES = CFG["profiles"]


def current_model(model):
    replacements = {"omni-q6": "omni-q4", "omni-q6x2": "omni-q4x2"}
    return model if model in PROFILES else replacements.get(model, model)


def migrate_pin(pin):
    while isinstance(pin, dict):
        if pin.get("model"):
            pin["model"] = current_model(pin["model"])
        pin = pin.get("prev")

LLM_PATHS = ("/chat/completions", "/messages", "/completions")


# ---------------------------------------------------------------- журнал (§13)
class Journal:
    COLS = ["ts", "client", "agent", "sid", "path", "model_req", "model", "rule", "stream", "n_msgs", "n_tools", "est_tokens",
            "prompt_n", "cache_n", "gen_n", "prompt_ms", "gen_ms", "sec", "status", "keepalives", "note", "user_hash", "user_preview",
            # B2: сессия / ход / запрос
            "session", "session_how", "parent", "service", "turn", "turn_new", "retry", "compaction", "delta_msgs", "tool_errors",
            # B5: эскалация
            "delta_tools", "rung", "esc_why", "esc_early", "hops",
            # 01.10: политика и проверка «готово»
            "policy", "done_state", "done_rejects",
            # 01.10: рассуждение и форма агента запроса (для агрегации оценок)
            "think", "form",
            # 01.10: шаг агента (таблица agent_steps) и режим эскалации
            "step_id", "mode"]

    def __init__(self, path):
        self.lock = threading.Lock()
        self.db = sqlite3.connect(path, check_same_thread=False)
        self.db.execute(f"CREATE TABLE IF NOT EXISTS requests (id INTEGER PRIMARY KEY, {', '.join(self.COLS)})")
        have = {r[1] for r in self.db.execute("PRAGMA table_info(requests)")}
        for c in self.COLS:                      # журнал старой схемы (B1) — дописать колонки
            if c not in have:
                self.db.execute(f"ALTER TABLE requests ADD COLUMN {c}")
        self.db.commit()

    def write(self, rec):
        if rec.get("client") == "agent" and rec.get("status") == 200 and rec.get("_reply_complete"):
            try:
                if rec.get("service") == "compaction" and (rec.get("_reply") or {}).get("text"):
                    HISTORY.handoff(rec["session"], rec["_reply"]["text"], rec.get("_handoff_previous"), SESS.adapter(rec.get("agent")).get("continue_markers", []))
                elif not rec.get("service") and rec.get("_handoff_generation"):
                    HISTORY.acknowledge(rec["session"], rec["_handoff_generation"])
            except Exception:
                pass
        with self.lock:
            self.db.execute(f"INSERT INTO requests ({', '.join(self.COLS)}) VALUES ({', '.join('?' * len(self.COLS))})",
                            [rec.get(c) for c in self.COLS])
            self.db.commit()
        if rec.get("_live") and LIVE.get(rec.get("session"), {}).get("rq") == rec["_live"]:
            LIVE.pop(rec["session"], None)                 # запрос закончен — «сейчас: …» в ЦУП гаснет
        if rec.get("_tr"):
            save_reply(rec)
        try:
            if rec.get("step_id"):
                STEPS.absorb(rec["step_id"], rec)          # телеметрия шага агента
        except Exception:
            pass
        try:
            publish("request", {c: rec.get(c) for c in ("session", "turn", "agent", "model", "rule", "rung", "esc_why", "status", "sec", "note", "user_preview", "done_state", "step_id")})
        except NameError:
            pass

    def write_advice(self, row):
        """B3: оценка-совет отдельной таблицей (ts, сессия, ход, модель, JSON-оценка, мс, ошибка, хэш сообщения)"""
        with self.lock:
            self.db.execute("CREATE TABLE IF NOT EXISTS advice (id INTEGER PRIMARY KEY, ts, session, turn, model, difficulty, context, reasoning, type, ms, error, user_hash)")
            self.db.execute("INSERT INTO advice (ts, session, turn, model, difficulty, context, reasoning, type, ms, error, user_hash) VALUES (?,?,?,?,?,?,?,?,?,?,?)", row)
            self.db.commit()

    # оценки ходов человеком (кнопки ЦУП) — НИКОГДА не удаляются (данные для статистики: что на какой связке справляется)
    RCOLS = ["ts", "session", "turn", "verdict", "note", "rung_before", "effect", "policy",
             # 01.10: на чём был оценённый ответ — для агрегации
             "agent", "model", "think", "form", "base", "rung_label", "turn_requests", "turn_sec", "turn_tokens_in", "turn_tokens_out",
             "user_hash", "user_preview", "pinned"]

    def _ratings_table(self):
        self.db.execute("CREATE TABLE IF NOT EXISTS ratings (id INTEGER PRIMARY KEY, ts, session, turn, verdict, note, rung_before, effect, policy)")
        have = {r[1] for r in self.db.execute("PRAGMA table_info(ratings)")}
        for c in self.RCOLS:
            if c not in have:
                self.db.execute(f"ALTER TABLE ratings ADD COLUMN {c}")

    def write_rating(self, rec):
        with self.lock:
            self._ratings_table()
            self.db.execute(f"INSERT INTO ratings ({', '.join(self.RCOLS)}) VALUES ({', '.join('?' * len(self.RCOLS))})", [rec.get(c) for c in self.RCOLS])
            self.db.commit()

    def ratings(self, n=100):
        with self.lock:
            self._ratings_table()
            cur = self.db.execute(f"SELECT {', '.join(self.RCOLS)} FROM ratings ORDER BY id DESC LIMIT ?", (n,))
            return [dict(zip(self.RCOLS, r)) for r in cur.fetchall()]

    def turn_rows(self, session, turn):
        """запросы одного хода сессии (для оценки: сколько запросов, времени, токенов, на чём шёл)"""
        with self.lock:
            cur = self.db.execute(f"SELECT {', '.join(self.COLS)} FROM requests WHERE session=? AND turn=? ORDER BY id", (session, turn))
            return [dict(zip(self.COLS, row)) for row in cur.fetchall()]

    def tail(self, n=50):
        with self.lock:
            cur = self.db.execute(f"SELECT {', '.join(self.COLS)} FROM requests ORDER BY id DESC LIMIT ?", (n,))
            return [dict(zip(self.COLS, row)) for row in cur.fetchall()]


JOURNAL = Journal(os.environ.get("DISPATCHER_JOURNAL", CFG["journal"]))
from sessions import Sessions   # noqa: E402  (B2)
SESS = Sessions(CFG.get("adapters"))
import compaction as CP  # noqa: E402
HISTORY = CP.History(os.environ.get("DISPATCHER_HISTORY", os.environ.get("DISPATCHER_JOURNAL", CFG["journal"]) + ".history.db"))
COMPACTION_BUDGETS = {}          # bounded cache: a native retry must not resend the rejected input size
from guard import Guard         # noqa: E402  (B4)
_gcfg = dict(CFG.get("guard") or {})
if os.environ.get("DISPATCHER_RELIEF_FLAG"):
    _gcfg["relief_flag"] = os.environ["DISPATCHER_RELIEF_FLAG"]
GUARD = Guard(_gcfg, CFG["profiles"])
TEST = os.environ.get("DISPATCHER_TEST") == "1"
import escalation as E          # noqa: E402  (B5)
import done_check as DC         # noqa: E402  (H4, 01.10)
import shape as SH              # noqa: E402  (форма агента core ↔ полный, 01.10)
import loops as LP              # noqa: E402  (повторы вызовов: сворачивание и «петля», 12.11)
import skills as SK             # noqa: E402  (skills по выбору человека, 12.11)
from warmup import Leases, family  # noqa: E402
from assessment import assess  # noqa: E402

ACTIVITY = Leases(ttl=(CFG.get("preload") or {}).get("lease_s", 75))
PRELOAD_TASKS = {}
PRELOAD_STATE = {}


def load_policy(cfg):
    """политика (01.10): все сравниваемые варианты — флагами в ОДНОМ коде. Имя: env DISPATCHER_POLICY > policy.name > legacy.
    legacy = поведение до 01.10 (эскалация как в escalation:, проверки «готово» нет) — на нём старые тесты."""
    pc = cfg.get("policy") or {}
    name = os.environ.get("DISPATCHER_POLICY") or pc.get("name") or "legacy"
    base = dict(passive=False, escalation=True, ladder="full", scope="turn", give_up=(cfg.get("escalation") or {}).get("mode", "earned"),
                done_check="off", done_max_rejects=2, guard=True, route_scope="request", manual=False)
    if name != "legacy":
        if name not in (pc.get("presets") or {}):
            raise SystemExit(f"политика «{name}» не описана в policy.presets")
        base.update(pc["presets"][name])
    base["name"] = name
    return base


POL = load_policy(CFG)
ECFG = dict(CFG.get("escalation") or {}, mode=POL["give_up"], ladder_kind=POL["ladder"], scope=POL["scope"],
            ctx={p: v["ctx"] for p, v in CFG["profiles"].items()}, reserve=CFG.get("max_tokens_cap", 8192),
            wider=CFG["route"].get("wider") or {})
ESC = E.Escalation(ECFG)
DONE = {}          # (сессия, ход) -> {"rejects": n, "reviewed": bool}
PIN = {}           # (сессия, ход) -> модель (route_scope: turn — модель закреплена за ходом-задачей)
# ---------------------------------------------------------------- ручная фиксация (§14): ЦУП → /admin/pin
PINS_PATH = os.path.join(os.path.dirname(os.environ.get("DISPATCHER_JOURNAL", CFG["journal"])) or ".", "pins.json")
try:
    PINS = json.load(open(PINS_PATH))
    for saved_pin in PINS.values():
        migrate_pin(saved_pin)
except Exception:
    PINS = {}          # "global" | <сессия> -> {model, think, agent, until, scope}


DELIVER = {}                     # сессия -> {cid, turn}: ход, в который доставляется ответ консультанта (в памяти)
TURN_CHOICES = {}                # manual choices stay fixed for a human turn, including tool continuations


def session_turn(key):
    """номер хода сессии (ключ — сессия или адрес запуска «агент:rid»); None — сессии ещё нет"""
    s = key if key in SESS.s else next((x for x, a in ADDR.items() if a == key), None)
    return (SESS.s.get(s) or {}).get("turn") if s else None


def end_once(key, pin):
    """конец разовой фиксации («только один шаг», 02.10): вернуть прежнюю постоянную фиксацию и состояние лестницы на момент
    начала шага (ступень, что пробовали, база, форма агента). Память провала обновляется — иначе за долгий шаг генералиста
    её 30 минут истекли бы, и лестница вернулась бы к базе"""
    prev = pin.get("prev")
    if prev:
        PINS[key] = prev
    else:
        PINS.pop(key, None)
    snap, sess = pin.get("esc"), pin.get("sess")
    # 07.10: та же разовая фиксация могла стоять ещё под другим ключом той же сессии (ЦУП ставил на адрес запуска И на сессию) —
    # снимаем и её, иначе она срабатывала на ещё один шаг
    related = {sess, ADDR.get(sess)} | {s for s, a in ADDR.items() if a == key} | ({ADDR.get(key)} if key in ADDR else set())
    for k in related - {key, None}:
        o = PINS.get(k)
        if o and o.get("once"):
            if o.get("prev"):
                PINS[k] = o["prev"]
            else:
                PINS.pop(k, None)
    if snap and sess:
        snap = dict(snap)
        # 07.10: память провала, СБРОШЕННУЮ оценкой «Нормально» и выше на этом шаге (floor = (0, 0)), не возвращаем
        if (snap.get("floor") or (0, 0))[1]:
            snap["floor"] = (snap.get("rung", 0), time.time())
        else:
            snap["floor"] = (0, 0)
        ESC.st[sess] = snap
    save_pins(); publish("pin", {"session": key, "pin": PINS.get(key)})


def active_pin(session, addr=None, parent=None):
    """фиксация для сессии (своя важнее глобальной); addr — «агент:id адреса запуска» (ЦУП ставит фиксацию до первого
    запроса, когда ключ сессии агента ещё неизвестен — например, при «Продолжить»); parent — сессия родителя у подагента
    (07.10: подагент не видел фиксацию, поставленную на сессию родителя, и уходил на лестницу — модели менялись посреди шага);
    просроченные снимаются"""
    now = time.time()
    for k in [k for k, v in PINS.items() if v.get("until") and v["until"] < now]:
        PINS.pop(k, None)
    return (PINS.get(session) or (PINS.get(parent) if parent else None) or (PINS.get(addr) if addr else None) or PINS.get("global")
            or default_pin())


def default_pin():
    """12.11 (ручной режим, правки 05.11, п. 5): лестницы нет — у каждой сессии агента модель / «думает» / форма агента / skills те, что выбрал
    человек (запуск, карточка), а где не выбрано — «по умолчанию» из настроек (ЦУП → Управление). scope "default" — не явная фиксация:
    картинки по-прежнему уходят на модель с зрением, пара ×2 остаётся автоматической"""
    d = SETTINGS.get("defaults") or {}
    if not POL.get("manual") or not d.get("model"):
        return None
    return {"model": d["model"], "think": bool(d.get("think")), "agent": d.get("agent") or None, "skills": list(d.get("skills") or []),
            "scope": "default", "once": False, "until": None}


# ---------------------------------------------------------------- режимы (01.10, ЦУП → Управление): общий файл с мостом к Windows
#   mode:  auto — лестницу двигает Диспетчер (застревание, escalate, оценка «плохо»); manual — только человек (ступень, фиксация)
#   perms: normal — каждая команда Windows ждёт «Разрешить»; light (лайт-контроль; до 07.10 назывался bypass) — мост решает сам
#          по правилам (bridge/policy.py), агенты без своих вопросов, удаление в песочнице — в корзину проекта;
#          bypass (07.10, решение Алексея, под его ответственность) — полный доступ: мост выполняет всё без проверок, агенты без вопросов
SETTINGS_PATH = os.path.join(os.path.dirname(os.environ.get("DISPATCHER_JOURNAL", CFG["journal"])) or ".", "settings.json")
SETTINGS = {"mode": "auto", "perms": "normal",
            "defaults": {"model": "omni-q4", "think": False, "agent": "core", "skills": []},      # ручной режим: чем идёт сессия без своего выбора
            "pair_x2": True}                                                                      # одинарный ↔ двойной профиль автоматически (те же веса)
PERMS = ("normal", "light", "bypass")
try:
    _s = json.load(open(SETTINGS_PATH))
    SETTINGS.update({k: v for k, v in _s.items() if k in SETTINGS})
    migrate_pin(SETTINGS["defaults"])
    if SETTINGS["perms"] == "bypass" and _s.get("v", 1) < 2:
        SETTINGS["perms"] = "light"               # старый «bypass» — это нынешний лайт-контроль, полный доступ сам не включаем
except Exception:
    pass

if POL.get("manual"):
    SETTINGS["mode"] = "manual"


def save_settings():
    try:
        json.dump(dict(SETTINGS, v=2), open(SETTINGS_PATH, "w"))
    except Exception:
        pass


def rung_label(session, rung):
    st = ESC.st.get(session)
    if not st or not st.get("base") or rung is None:
        return None
    lad = ESC.ladder(st["base"], st.get("aware", False))
    if rung >= len(lad):
        return "вершина"
    s = lad[rung]
    return f"{s['model']} · {'думает' if s.get('think') else 'быстро'}" + (f" · {s['agent']}" if s.get("agent") and st.get("aware") else "")


import steps as ST              # noqa: E402  (шаги агентов: оценка задачи, телеметрия, оценка человека — 01.10)
STEPS = ST.Steps(os.environ.get("DISPATCHER_JOURNAL", CFG["journal"]), rung_label)
STEP_OF = {}                     # сессия -> id текущего шага
RATE_FX = {}                     # id шага -> {snap, after, turn, score}: что сделала с лестницей оценка человека (чтобы смена оценки откатывала её)
SCANS = {}                       # папка проекта -> (время, скан) — не сканировать на каждом шаге


# ---------------------------------------------------------------- транскрипты сессий (01.10): переписка, какой её видела модель
TRANS_DIR = os.path.join(os.path.dirname(os.environ.get("DISPATCHER_JOURNAL", CFG["journal"])) or ".", "transcripts")


def save_transcript(session, body, meta):
    """последнее тело запроса сессии = вся переписка до него (без описаний инструментов) — для просмотра и «Продолжить»"""
    try:
        os.makedirs(TRANS_DIR, exist_ok=True)
        safe = re.sub(r"[^\w.\-]", "_", session or "unknown")[:120]
        json.dump({"session": session, "ts": time.time(), **meta, "system": body.get("system"), "messages": body.get("messages")},
                  open(os.path.join(TRANS_DIR, safe + ".json"), "w"), ensure_ascii=False)
    except Exception:
        pass


def save_pins():
    try:
        json.dump(PINS, open(PINS_PATH, "w"), ensure_ascii=False)
    except Exception:
        pass


# ---------------------------------------------------------------- события для ЦУП (/admin/events, SSE)
LISTENERS = set()


def publish(kind, data):
    ev = {"kind": kind, "ts": time.time(), **data}
    for q in list(LISTENERS):
        try:
            q.put_nowait(ev)
        except Exception:
            pass


from consult import Consults    # noqa: E402  (ночной консультант, 01.10)
import consult as C             # noqa: E402  (переписка сессии для консультанта)
CONS = Consults(os.environ.get("DISPATCHER_JOURNAL", CFG["journal"]), CFG.get("consult"))
GUARD.exempt = lambda: CONS.running is not None   # 08.10: пока идёт консультация, сторож памяти монстра не выгружает


async def _cons_extreme(why):
    """08.10: Windows задыхается окончательно — консультацию (и запущенную кнопкой) обратно в очередь, потом сторож выгрузит монстра"""
    t = CONS_TASK.get("task")
    if t and not t.done():
        t.cancel(why)
        await asyncio.wait({t}, timeout=10)
GUARD.on_extreme = _cons_extreme
LAST_AGENT = [0.0]                # время последнего запроса агента — консультант ночью ждёт тишины
from triage import Triage       # noqa: E402  (B3)
TRI = Triage(CFG.get("triage"), CFG["profiles"], os.path.dirname(os.path.abspath(__file__)))


app = FastAPI(title="FUJION dispatcher", docs_url=None, redoc_url=None)
CLIENT = httpx.AsyncClient(timeout=httpx.Timeout(CFG.get("upstream_timeout_s", 3600), connect=10))


async def consult_swap(state):
    """08.10 (решение Алексея): подкачка WSL на время консультации — выключена (монстр выталкивал всё остальное в swap на G:,
    0 токенов за 38 мин). swap_off_cmd / swap_on_cmd — узкий sudo-помощник wsl/system/fujion-swap"""
    cmd = (CFG.get("consult") or {}).get(f"swap_{state}_cmd")
    if cmd and not TEST:
        import subprocess
        try:
            await asyncio.to_thread(subprocess.run, cmd, shell=True, capture_output=True, timeout=1800)
        except Exception:
            pass


async def run_consult(cid=None):
    """консультация + строка в таблице шагов (kind='consult', ссылка на шаг сессии) — и ночью, и по кнопке"""
    if not (cid or CONS.next_queued()) or CONS.running:
        return None
    await consult_swap("off")
    try:
        cid = await CONS.run_one(CLIENT, UP, GUARD.acquire, GUARD.release, publish, cid=cid)
    finally:
        await consult_swap("on")
    if cid:
        c = CONS.get(cid)
        if c and c["status"] in ("done", "failed"):
            try:
                STEPS.from_consult(c, c.get("parent_step"))
            except Exception:
                pass
    return cid


# 08.10: идущая консультация — задача, которую можно прервать запросом человека (ночная); manual — запущена кнопкой «Сейчас»
CONS_TASK = {"task": None, "manual": False}


def start_consult(cid=None, manual=False):
    t = asyncio.create_task(run_consult(cid))
    CONS_TASK.update(task=t, manual=manual)
    return t


def preempt_consult(why):
    """прервать ночную консультацию (run_one вернёт её в очередь с этой пометкой). -> True, если прервана"""
    t = CONS_TASK.get("task")
    if not CONS.running or not t or t.done() or CONS_TASK.get("manual") or CONS.force:
        return False
    t.cancel(why)
    return True


async def unload_all():
    tasks = list(PRELOAD_TASKS.values())
    for task in tasks:
        task.cancel()
    if tasks:
        await asyncio.gather(*tasks, return_exceptions=True)
    try:
        await CLIENT.get(UP + "/unload", timeout=30)
    except Exception:
        pass


def consultant_requested(idle):
    return CONS.force or (not POL.get("manual") and CONS.in_night() and idle)


async def night_loop():
    """ночной консультант: окно consult.night, тишина у агентов, Windows не просит память — по одному вопросу"""
    cc = CFG.get("consult") or {}
    while True:
        try:   # «выполнить сейчас» будит цикл сразу (CONS_WAKE), иначе — опрос раз в poll_s
            await asyncio.wait_for(CONS_WAKE.wait(), cc.get("poll_s", 300) if not (CONS.force or CONS.draining) else 15)
        except asyncio.TimeoutError:
            pass
        CONS_WAKE.clear()
        try:
            if not CONS.next_queued():
                CONS.queue_empty(); continue
            idle = time.time() - LAST_AGENT[0] >= cc.get("idle_min", 20) * 60
            go = consultant_requested(idle)
            if go and not CONS.running and not GUARD.yielding and GUARD.relief() is None:
                await asyncio.wait({start_consult(manual=CONS.force)})    # wait: прерывание консультации не роняет сам цикл
                CONS_WAKE.set()          # следующий вопрос — без паузы
        except Exception:
            pass


CONS_WAKE = asyncio.Event()


# ---------------------------------------------------------------- состояние сессий на диске (01.10): ступени, адреса запусков
STATE_PATH = os.path.join(os.path.dirname(os.environ.get("DISPATCHER_JOURNAL", CFG["journal"])) or ".", "state.json")
_STATE_LAST = [None]


def load_state():
    """после перезапуска Диспетчера сессии остаются на своих ступенях, ЦУП видит шаги и адреса запусков"""
    try:
        d = json.load(open(STATE_PATH))
    except Exception:
        return
    old = time.time() - 7 * 86400
    for s, st in (d.get("esc") or {}).items():
        if (d.get("seen") or {}).get(s, time.time()) >= old:
            st["floor"] = tuple(st.get("floor") or (0, 0))
            ESC.st[s] = st
    # 03.10: раньше адреса/шаги брались только для сессий с лестницей (ESC.st) — а сессии с ФИКСАЦИЕЙ модели лестницы не имеют, и после
    # перезапуска Диспетчера терялись: карточка запуска пустая, шаг «закрыт» (не оценить). Теперь — по свежести (seen), независимо от лестницы.
    seen = d.get("seen") or {}
    fresh = lambda s: seen.get(s, time.time()) >= old
    ADDR.update({s: a for s, a in (d.get("addr") or {}).items() if fresh(s)})
    SEEN.update({s: t for s, t in seen.items() if t >= old})
    STEP_OF.update({s: i for s, i in (d.get("step_of") or {}).items() if fresh(s)})
    # 07.10 (живой прогон TutorScope): номер хода и отпечаток последнего сообщения человека тоже переживают перезапуск. Без них первый
    # запрос после перезапуска всегда был «ход 1»: новое сообщение человека не открывало шаг (у старого шага тоже ход 1) — работа
    # по новой задаче копилась в старом, уже оценённом шаге; а запрос без нового сообщения мог открыть лишний шаг
    for s, st in (d.get("sess") or {}).items():
        if fresh(s):
            SESS.s[s] = dict(dict(turn=0, last_user=None, n_msgs=0, last_body=None, last_body_ts=0, requests=0), **st)
    ALIAS.update({a: s for a, s in (d.get("alias") or {}).items() if fresh(s)})
    # 07.10: размер контекста и модель последнего запроса сессий — для решений x2/«не выгонять» сразу после перезапуска
    LAST_EST.update({s: v for s, v in (d.get("last_est") or {}).items() if fresh(s)})
    LAST_MODEL.update({s: current_model(v) for s, v in (d.get("last_model") or {}).items() if fresh(s)})
    TURN_CHOICES.update({s: v for s, v in (d.get("turn_choices") or {}).items() if fresh(s)})
    for choice in TURN_CHOICES.values():
        migrate_pin(choice.get("pin"))


SESS_KEEP = ("turn", "last_user", "n_msgs", "n_msgs_turn0", "requests", "agent", "how", "parent")


def save_state():
    try:
        with SESS.lock:
            sess = {s: {k: v[k] for k in SESS_KEEP if k in v} for s, v in SESS.s.items() if s in SEEN}
        txt = json.dumps({"esc": ESC.st, "addr": ADDR, "seen": SEEN, "step_of": STEP_OF, "sess": sess, "alias": ALIAS,
                          "last_est": LAST_EST, "last_model": LAST_MODEL, "turn_choices": TURN_CHOICES}, ensure_ascii=False, default=str)
        if txt != _STATE_LAST[0]:
            open(STATE_PATH + ".tmp", "w").write(txt); os.replace(STATE_PATH + ".tmp", STATE_PATH)
            _STATE_LAST[0] = txt
    except Exception:
        pass


async def state_loop():
    while True:
        await asyncio.sleep(5)
        save_state()


@asynccontextmanager
async def lifespan(_app):
    if not TEST:
        load_state()
        GUARD.current = await running_model() or await running_model("starting")   # 07.10: очередь знает загруженную модель сразу
        # 09.10 (заглушка монстра): Диспетчер перезапустили/убили посреди консультации — подкачку WSL включить было некому (finally
        # не успел), и она оставалась выключенной навсегда. При старте консультация не идёт — подкачка должна быть включена
        await consult_swap("on")
    tasks = [] if TEST else [asyncio.create_task(GUARD.poll_forever(unload_all)), asyncio.create_task(night_loop()),
                             asyncio.create_task(state_loop()), asyncio.create_task(warmup_loop())]   # в тестах память — /admin/_fake_mem
    yield
    for t in tasks:
        t.cancel()
    preload_tasks = list(PRELOAD_TASKS.values())
    for t in preload_tasks:
        t.cancel()
    await asyncio.gather(*tasks, *preload_tasks, return_exceptions=True)
    if not TEST:
        save_state()


app.router.lifespan_context = lifespan


# ---------------------------------------------------------------- разбор адреса (§4 ур. 1: адрес запуска)
def parse_path(path):
    """-> (вид клиента, агент, id сессии, путь к upstream)"""
    parts = path.strip("/").split("/")
    if len(parts) >= 4 and parts[0] == "a" and parts[3] == "v1":
        return "agent", parts[1], parts[2], "/" + "/".join(parts[3:])
    if parts and parts[0] == "offline":
        return "offline", "offline", None, "/" + "/".join(parts[1:])
    return "manual", None, None, path


# ---------------------------------------------------------------- совместимость форматов (найдено на стенде 30.09)
def compat(body, up_path):
    """claude-code: system блоками и role=system внутри messages -> один system (шаблон Qwen: один system в начале)."""
    if not up_path.split("?")[0].endswith("/messages"):
        return body
    if isinstance(body.get("system"), list):
        body["system"] = "\n\n".join(b.get("text", "") for b in body["system"] if isinstance(b, dict))
    msgs = body.get("messages") or []
    if any(m.get("role") == "system" for m in msgs):
        # 30.09: переносить ВСЕ system наверх нельзя — claude-code вставляет напоминания посреди переписки, начало промпта
        # меняется и кэш всей переписки пропадает (на стенде: кэш застыл на 15K, переписка пересчитывалась каждый раз).
        # Ведущие system (до первого не-system) — в общий system; остальные — на месте, как текст пользователя <system-reminder>.
        txt = lambda m: m["content"] if isinstance(m.get("content"), str) else "\n".join(b.get("text", "") for b in m.get("content") or [] if isinstance(b, dict))
        lead = 0
        while lead < len(msgs) and msgs[lead].get("role") == "system":
            lead += 1
        head = [txt(m) for m in msgs[:lead]]
        rest = [({"role": "user", "content": [{"type": "text", "text": f"<system-reminder>\n{txt(m)}\n</system-reminder>"}]} if m.get("role") == "system" else m)
                for m in msgs[lead:]]
        body["messages"] = rest
        if head:
            body["system"] = "\n\n".join([body.get("system") or ""] + head).strip()
    return body


IMG_TYPES = ("image_url", "image", "input_image")


def needs_vision(body):
    """в сообщениях есть картинки (OpenAI image_url / Anthropic image) — такой запрос может обработать только модель с зрением"""
    def walk(o):
        if isinstance(o, dict):
            if o.get("type") in IMG_TYPES:
                return True
            return any(walk(v) for v in o.values() if isinstance(v, (dict, list)))
        if isinstance(o, list):
            return any(walk(v) for v in o if isinstance(v, (dict, list)))
        return False
    return walk(body.get("messages") or [])


def _strip_images(o):
    """картинка в оценке — ~1200 токенов (4000 символов), а не её base64 (3 МБ скриншот давал бы «переполнение» на ровном месте)"""
    if isinstance(o, dict):
        if o.get("type") in IMG_TYPES:
            return {"type": "image", "n": "x" * 4000}
        return {k: _strip_images(v) for k, v in o.items()}
    if isinstance(o, list):
        return [_strip_images(v) for v in o]
    return o


IMG_OLD = "[картинка из прошлого шага убрана Диспетчером — что на ней, описано выше в переписке]"
IMG_MANY = "[картинка убрана Диспетчером: в одном запросе не больше {n} картинок — смотри их меньшими порциями]"


def trim_images(body, markers=(), keep=6):
    """07.10 (зависание 03.10 12:03): картинки прошлых шагов ехали в КАЖДОМ запросе сессии (13 скриншотов, ~7.5 МБ base64). Пока шаг шёл
    на gen с фиксацией, они лежали в кэше; после снятия фиксации сменилась форма агента (системный промпт) → кэш сброшен → gen заново
    кодировал все картинки на CPU (mmproj на CPU, ~минута на штуку), машина ушла в подкачку и зависла; а из-за «картинки в запросе → gen»
    возврат на OmniCoder вообще не происходил. Теперь: картинки ДО последнего сообщения человека заменяются текстом (модель их уже видела
    и описала), в текущем шаге — не больше keep последних. -> (body, заметка | None)"""
    import sessions as _S
    msgs = body.get("messages") or []
    if not needs_vision(body):
        return body, None
    h = next((i for i in range(len(msgs) - 1, -1, -1) if _S.human_text(msgs, i, markers)), 0)
    refs = []                                   # (индекс сообщения, контейнер, ключ) — по порядку

    def walk(o, mi):
        if isinstance(o, list):
            for k, v in enumerate(o):
                if isinstance(v, dict) and v.get("type") in IMG_TYPES:
                    refs.append((mi, o, k))
                else:
                    walk(v, mi)
        elif isinstance(o, dict):
            for k, v in o.items():
                if isinstance(v, (list, dict)):
                    walk(v, mi)
    body = json.loads(json.dumps(body))          # не портим исходное тело (оно ещё нужно журналу/транскрипту как есть — копия дешевле бага)
    msgs = body.get("messages") or []
    for i, m in enumerate(msgs):
        walk(m, i)
    old = [r for r in refs if r[0] < h]
    cur = [r for r in refs if r[0] >= h]
    many = cur[:-keep] if keep and len(cur) > keep else []
    for _, cont, k in old:
        cont[k] = {"type": "text", "text": IMG_OLD}
    for _, cont, k in many:
        cont[k] = {"type": "text", "text": IMG_MANY.format(n=keep)}
    if not old and not many:
        return body, None
    return body, f"картинок убрано: прошлых шагов {len(old)}, сверх {keep} в шаге {len(many)}"


def _msg_text_len(msgs):
    """длина ТЕКСТА сообщений (без JSON-экранирования: в коде каждый \\n и \\" в json.dumps — 2 символа, в аргументах вызовов — ещё раз)"""
    n = 0
    for m in msgs:
        c = m.get("content")
        if isinstance(c, str):
            n += len(c)
        elif isinstance(c, list):
            for b in c:
                if isinstance(b, dict):
                    t = b.get("text")
                    if t is None:
                        t = b.get("input") if b.get("input") is not None else b.get("content")
                        t = t if isinstance(t, str) else json.dumps(t, ensure_ascii=False) if t is not None else ""
                    n += len(t)
        for tc in m.get("tool_calls") or []:
            f = tc.get("function") or {}
            n += len(f.get("name") or "") + len(str(f.get("arguments") or ""))
        n += 18                                           # разметка сообщения в шаблоне (~6 токенов)
    return n


def shaped_est(body, agent, session, est):
    """07.10: оценка с учётом формы агента на текущей ступени сессии: в core/slim модель видит только базовые инструменты + мост,
    а оценивалось тело ДО урезания (kimi: 30 инструментов → ~20K лишних — «не влезал» в слот omni-q4x2). Формы ещё нет — как было"""
    st = ESC.st.get(session) if session else None
    if not st or not st.get("aware") or not st.get("base") or not SH.supported(agent) or not body.get("tools"):
        return est
    lad = ESC.ladder(st["base"], True)
    form = lad[min(st.get("rung", 0), len(lad) - 1)].get("agent") if lad else None
    if form not in ("core", "slim"):
        return est
    keep = set(SH.slim.BASE_TOOLS[agent]) | {E.ESC_NAME}
    tools = [t for t in body["tools"] if SH._tool_name(t) in keep or SH.BRIDGE_TOOL.search(SH._tool_name(t) or "")]
    return est_tokens(dict(body, tools=tools))


def est_tokens(body):
    """07.10: оценка по ТЕКСТУ сообщений / 3.0 (+ описания инструментов JSON / 3.3). Было: длина JSON всего тела / 3.3 — для кода
    завышало на 18–24 % (экранирование): kimi с реальными ~57K «не влезал» в слот omni-q4x2 (74K) — лишняя перезагрузка на одинарную.
    Калибровка по токенизатору OmniCoder на транскриптах claude/kimi/opencode: код — 1.00, русский текст — ~1.17 (запас)"""
    msgs = body.get("messages", [])
    if needs_vision(body):
        msgs = _strip_images(msgs)
    text = _msg_text_len(msgs) + len(sys_text(body) if body.get("system") else "")
    tools = len(json.dumps(body.get("tools", []), ensure_ascii=False))
    return int(text / CFG["route"].get("chars_per_token_text", 3.0) + tools / CFG["route"].get("chars_per_token", 3.3))


def last_user(body, markers=()):
    """последнее сообщение человека (без tool_result, <system-reminder> и служебных сообщений агента — sessions.is_human) —
    для журнала, шагов и оценок"""
    import sessions as _S
    msgs = body.get("messages") or []
    for i in range(len(msgs) - 1, -1, -1):
        t = _S.human_text(msgs, i, markers)
        if t:
            return t
    return ""


def prev_user(body, markers=()):
    """предыдущее сообщение человека (контекст для оценки шага: «ещё раз», «не то» без него непонятны)"""
    import sessions as _S
    msgs = body.get("messages") or []
    us = [t for t in (_S.human_text(msgs, i, markers) for i in range(len(msgs))) if t]
    return us[-2] if len(us) > 1 else None


def sys_text(body):
    s = body.get("system")
    if isinstance(s, list):
        s = "\n".join(b.get("text", "") for b in s if isinstance(b, dict))
    if not s:
        s = next((m.get("content") for m in body.get("messages") or [] if m.get("role") == "system"), "")
        if isinstance(s, list):
            s = "\n".join(b.get("text", "") for b in s if isinstance(b, dict))
    return s or ""


async def step_prelude(step_id, model, user, prev, project, background=False, allow_self=True):
    """перед шагом: скан папки проекта (оценка контекста Диспетчером) + оценка задачи текущей моделью -> agent_steps.
    background (07.10): модель занята чужим запросом — оценка идёт в фоне, запрос агента её не ждёт (и время шага не сдвигаем)"""
    scan = None
    if project:
        c = SCANS.get(project)
        if c and time.time() - c[0] < 600:
            scan = c[1]
        else:
            try:
                scan = await asyncio.wait_for(asyncio.to_thread(scan_project, project), 20)
                SCANS[project] = (time.time(), scan)
            except Exception:
                scan = None
    if scan:
        s = STEPS.get(step_id) or {}
        STEPS.update(step_id, project_files=scan["files"], project_tokens=scan["tokens"],
                     ctx_score=ST.ctx_score((s.get("ctx_request") or 0) + scan["tokens"]))
    if not (CFG.get("steps") or {}).get("triage", True):
        STEPS.set_triage(step_id, None, None, 0, "пропущена: оценка задачи выключена")
        return
    if GUARD.yielding and POL["guard"]:
        # 08.10: оценка ходит в llama-swap напрямую — во время уступки Windows она снова грузила бы выгруженную модель
        STEPS.set_triage(step_id, None, model, 0, "пропущена: уступил Windows")
        return
    # 09.10 (тест на заглушке монстра): оценка ходила в llama-swap МИМО очереди — новый ход агента во время консультации «Сейчас»
    # (или чата с моделью без цензуры) запрашивал omni-q4, и llama-swap выгонял монстра посреди ответа. В очередь оценку не ставим
    # (запрос агента, уже взявший свою модель, ждёт оценку — взаимная блокировка): видеокарта занята ДРУГОЙ моделью с идущими
    # запросами — оценка пропускается
    to = (CFG.get("steps") or {}).get("triage_timeout_s", 120)
    run = await running_model() if allow_self else None
    if allow_self and model != run:
        to += (CFG.get("steps") or {}).get("triage_load_s", 300)
        run = run or await running_model("starting")
    if allow_self and background:
        to += 600
    busy_other = run and run != model and GUARD.active.get(run, 0) > 0
    assessment = (CFG.get("steps") or {}).get("assessment") or {}
    skip_reason = None
    if not allow_self:
        skip_reason = "пропущена: слот нужен для ответа агента с обязательным рассуждением"
    elif busy_other:
        skip_reason = f"пропущена: в {run} идут запросы"
    j, assessor, ms, err = await assess(CLIENT, UP, model, user, prev, scan, to,
                                      preferred=assessment.get("preferred"), fallback_self=assessment.get("fallback_self", True),
                                      allow_self=allow_self and not busy_other and model in PROFILES,
                                      skip_reason=skip_reason)
    STEPS.set_triage(step_id, j, assessor, ms, err)
    if not background:
        STEPS.update(step_id, ts_start=time.time())   # время шага — без оценки (она отдельно: triage_ms)
    publish("step", {"id": step_id, "types": (j or {}).get("types"), "complexity": (j or {}).get("complexity"), "err": err})


async def upstream_ready(wait_s=60):
    """07.10: llama-swap отвечает? Нет — ждём до wait_s (старт ЦУП: Диспетчер уже принимает запросы, а llama-swap ещё поднимается —
    первое сообщение в чат получало «модели недоступны (All connection attempts failed)»)"""
    t_end = time.time() + wait_s
    while True:
        try:
            r = await CLIENT.get(UP + "/health", timeout=3)
            if r.status_code < 500:
                return True
        except Exception:
            pass
        if time.time() >= t_end:
            return False
        await asyncio.sleep(2)


async def swap_settled(timeout=30):
    """09.10: llama-swap не меняет модели (нет starting/stopping) — ждём до timeout с. -> True, если устоялось"""
    t_end = time.time() + timeout
    while True:
        try:
            r = await CLIENT.get(UP + "/running", timeout=3)
            if all(m.get("state", "ready") == "ready" for m in r.json().get("running", [])):
                return True
        except Exception:
            pass
        if time.time() >= t_end:
            return False
        await asyncio.sleep(1)


async def running_model(state="ready"):
    try:
        r = await CLIENT.get(UP + "/running", timeout=3)
        for m in r.json().get("running", []):
            if m.get("state", "ready") == state:
                return m.get("model")
    except Exception:
        pass
    return None


# ---------------------------------------------------------------- маршрут (§5–6, B1: только правила)
class Blocked(Exception):
    """403 — нарушение правил доступа"""


class Refuse(Exception):
    """понятный ответ ассистента вместо ошибки (§10)"""


class Overflow(Exception):
    """контекст не влезает — СТАНДАРТНАЯ ошибка переполнения (01.10 вечер): агенты на неё сами сжимают историю
    (opencode — code context_length_exceeded, claude-code — «prompt is too long», hermes/kimi — «maximum context length»).
    Сжимать за агента Диспетчер не берётся: все пятеро умеют сами, ему — только не мешать и вовремя сказать."""
    def __init__(self, need, limit):
        super().__init__(f"~{need // 1000}K > {limit // 1000}K")
        self.need, self.limit = need, limit


def overflow_reply(anthropic, need, limit):
    if anthropic:
        return JSONResponse({"type": "error", "error": {"type": "invalid_request_error",
                                                        "message": f"prompt is too long: {need} tokens > {limit} maximum"}}, status_code=400)
    return JSONResponse({"error": {"message": f"This model's maximum context length is {limit} tokens. However, your messages resulted in "
                                              f"{need} tokens (prompt is too long). Please reduce the length of the messages.",
                                   "type": "invalid_request_error", "code": "context_length_exceeded"}}, status_code=400)


async def route(model_req, est, client, service=None, session=None):
    R = CFG["route"]
    if service == "compaction" and client == "agent":
        return "omni-q4", "сжатие истории: максимальное окно Q4"
    if service and (not model_req or model_req == "auto"):     # служебное (заголовок, сводка) — в то, что уже загружено (ТЗ §4 ур. 3)
        # 07.10 (живой прогон, «gen на первый шаг»): заголовок opencode пришёл, пока gen ГРУЗИЛСЯ, — «загруженной» не нашлось, он ушёл
        # в omni-q4, и llama-swap оборвал загрузку gen (основной запрос — 502 через 3 мин, потом gen грузился заново).
        # Грузящаяся модель — тоже «уже загружена»; если Диспетчер сам знает, что грузит/держит, — она
        cur = await running_model() or await running_model("starting") or GUARD.current
        fits = cur and PROFILES.get(cur, {}).get("ctx", 0) - CFG["max_tokens_cap"] >= est
        if cur and PROFILES.get(cur, {}).get("agents", True) and (fits or service != "compaction"):
            return cur, f"служебный ({service}): уже загружена {cur}"
        if service == "compaction":
            m, why = choose_base(est, False)
            return m, f"сжатие истории: {why}"
    if model_req and model_req != "auto":
        name = current_model(model_req)
        prof = PROFILES.get(name)
        if client == "offline" and not (prof and prof.get("uncensored")):
            raise Blocked(f"адрес /offline — только модели без цензуры, а не «{model_req}»")
        if client != "offline" and prof and not prof.get("agents", True):
            raise Blocked(f"модель «{model_req}» доступна только чату без сети (/offline); агентам — нельзя (правило 27.09)")
        return name, f"прежняя модель {model_req} → {name}" if name != model_req else "задано клиентом"
    if client == "offline":
        return "free-qwen", "offline: по умолчанию"
    limit = R.get("refuse_tokens", PROFILES[R["default"]]["ctx"] - CFG["max_tokens_cap_think"])
    if est > limit:
        if client == "agent":            # агент сожмёт историю сам по стандартной ошибке
            raise Overflow(est, limit)
        raise Refuse(f"СТОП: запрос ~{est // 1000}K токенов — больше доступного окна ({limit // 1000}K). Разбей задачу на части.")
    cur = await running_model()
    if cur in R.get("keep_loaded", []) and PROFILES[cur]["ctx"] - CFG["max_tokens_cap"] >= est:
        return cur, f"инерция: {cur} уже загружена"
    return choose_base(est, parallel_now(session))


# ---------------------------------------------------------------- начальный выбор модели до загрузки (01.10, идея Алексея)
HINTS = {}                       # "агент:id адреса" -> {"model", "ts", "need"} — выбор estimate для сессии, маршрут auto берёт его
ADDR = {}                        # сессия -> "агент:id адреса запуска" (ЦУП связывает свой запуск с сессией агента)
SEEN = {}                        # сессия -> время последнего запроса агента (для «работают параллельно»)
ALIAS = {}                       # 07.10: адрес «агент:новый rid» -> сессия, которую он продолжает (ЦУП «Продолжить»; state.json)
import collections  # noqa: E402
RECENT = collections.deque(maxlen=40)   # 07.10: сводки последних запросов (/admin/recent)
# 07.10: сессия -> идущий СЕЙЧАС запрос агента {rq, since, model, phase: очередь | оценка задачи | запрос, est}. ЦУП показывал
# «активен 5 мин назад», пока gen читал 30K контекста; теперь — «сейчас: gen читает контекст 27.7K из 29.8K · 2:40»
LIVE = {}
OVERHEAD = {"opencode": 4500, "hermes": 4900, "kimi": 7500, "prime": 1900, "claude": 3200, "cup": 600}   # промпт агента в core, замер 01.10
SKIP_DIRS = {".git", "node_modules", ".venv", "venv", "__pycache__", "dist", "build", "target", ".next", ".cache", ".idea", ".mypy_cache"}
MEDIA = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".bmp", ".tif", ".tiff", ".heic", ".raw", ".cr2", ".nef", ".psd", ".ai", ".mp4", ".mov",
         ".mkv", ".avi", ".webm", ".mp3", ".wav", ".flac", ".ogg", ".m4a", ".aac", ".zip", ".7z", ".rar", ".tar", ".gz", ".xz", ".bz2", ".iso",
         ".exe", ".dll", ".so", ".bin", ".gguf", ".safetensors", ".pt", ".pth", ".onnx", ".pdf", ".docx", ".xlsx", ".pptx", ".ttf", ".otf",
         ".woff", ".woff2", ".ico", ".db", ".sqlite", ".pyc", ".o", ".a", ".class", ".jar", ".vhdx"}


def scan_project(root, limit_files=20000):
    """текстовые файлы проекта (без медиа и служебных папок): число, байты, оценка токенов, самые большие"""
    n, size, big = 0, 0, []
    for d, dirs, files in os.walk(root):
        dirs[:] = [x for x in dirs if x not in SKIP_DIRS and not x.startswith(".")]
        for fn in files:
            if os.path.splitext(fn)[1].lower() in MEDIA:
                continue
            try:
                s = os.path.getsize(os.path.join(d, fn))
            except OSError:
                continue
            n += 1; size += s; big.append((s, os.path.relpath(os.path.join(d, fn), root)))
            if n >= limit_files:
                break
    big.sort(reverse=True)
    return {"files": n, "bytes": size, "tokens": int(size / CFG["route"].get("chars_per_token", 3.3)), "largest": [{"path": p, "kb": s // 1024} for s, p in big[:10]]}


def parallel_now(session=None):
    """другой ЗАПУСК агента слал запросы за последние N с. 07.10: подагенты того же запуска (тот же адрес /a/<агент>/<id>) —
    это не параллельная работа (они идут внутри шага родителя по очереди) — раньше из-за них выбирались двойные профили зря"""
    w = CFG["route"].get("parallel_window_s", 300)
    mine = ADDR.get(session) if session else None
    return any(s != session and (not mine or ADDR.get(s) != mine) and time.time() - t <= w for s, t in SEEN.items())


LAST_EST = {}                     # сессия -> оценка контекста последнего запроса (для решения «одинарная ↔ двойная»)
SIBLING = {}
for _model in PROFILES:
    if _model.startswith("omni-") and _model + "x2" in PROFILES:
        SIBLING.update({_model: _model + "x2", _model + "x2": _model})


def sibling_choice(model, running, est, session):
    """07.10: одинарный и двойной профиль одной модели — те же веса, но РАЗНЫЕ процессы llama-server: переход между ними = перезагрузка
    (~20 с, кэш промпта теряется). Раньше сессия с оценкой omni-q4 и сессия с omni-q4x2 гоняли модель туда-обратно на каждом запросе.
    Теперь: загружен «брат» и он вмещает контекст — работаем на нём. Одинарная → двойная — только если реально параллельно работают
    другие запуски и все они (и этот запрос) влезают в слот двойной. -> (модель, пояснение | None)"""
    cap = CFG.get("max_tokens_cap", 8192)
    fits = lambda m, n: PROFILES.get(m, {}).get("ctx", 0) - cap >= n
    sib = SIBLING.get(model)
    if running and model == running and sib and PROFILES.get(running, {}).get("slots", 1) == 1:
        # 07.10 (живой прогон): два агента на ОДНОСЛОТОВОЙ модели чередуются в одном слоте — каждый запрос стирает кэш промпта другого,
        # и opencode перечитывал по 30–60K (1–3 мин) на каждом запросе. Если параллельно работает другой запуск и всем хватает слота
        # двойной — переходим на двойную (одна перезагрузка, дальше у каждого свой слот и кэш)
        w = CFG["route"].get("parallel_window_s", 300)
        mine = ADDR.get(session)
        others = [LAST_EST.get(s, 10**9) for s, t in SEEN.items() if s != session and (not mine or ADDR.get(s) != mine)
                  and (s in LIVE or time.time() - t <= min(w, 120))]
        if others and fits(sib, est) and all(fits(sib, n) for n in others):
            return sib, f"параллельно ещё {len(others)}: двойной {sib} — у каждого свой слот и кэш (перезагрузка один раз)"
        return model, None
    if not running or sib != running:
        return model, None
    if PROFILES.get(running, {}).get("slots", 1) > 1:              # загружена двойная, просили одинарную
        return (running, f"брат {running} уже загружен и вмещает ~{est // 1000}K — без перезагрузки") if fits(running, est) else (model, None)
    # загружена одинарная, просили двойную: переходим, только если параллельная работа и всем хватает слота двойной
    w = CFG["route"].get("parallel_window_s", 300)
    mine = ADDR.get(session)
    others = [LAST_EST.get(s, 10**9) for s, t in SEEN.items() if s != session and (not mine or ADDR.get(s) != mine) and time.time() - t <= w]
    if others and fits(model, est) and all(fits(model, n) for n in others):
        return model, None
    return (running, f"брат {running} уже загружен — без перезагрузки" + ("" if others else " (параллельной работы нет)")) if fits(running, est) else (model, None)


OMNI = tuple(SIBLING)
LAST_MODEL = {}                   # сессия -> модель её последнего запроса


def no_evict_choice(model, running, est, session):
    """07.10 (живой прогон opencode + hermes): два агента на РАЗНЫХ моделях OmniCoder работают по очереди, и каждое чередование —
    перезагрузка (~20 с) и перечитывание всего контекста другого агента (56K ≈ 3 мин): hermes поднялся по лестнице на omni-q6x2,
    opencode остался на omni-q4. Теперь: если на загруженной модели прямо сейчас (≤ 120 с) работает ДРУГОЙ запуск, а этому сессии
    по лестнице нужна другая модель того же семейства — остаёмся на загруженной, вместо «модели сильнее» — рассуждение.
    gen/монстр/фиксации не трогаем. -> (модель, пояснение | None)"""
    if not running or model == running or model not in OMNI or running not in OMNI:
        return model, None
    if SIBLING.get(model) == running:
        return model, None            # брат (q4 ↔ q4x2): та же модель — одна перезагрузка ради параллельной работы решает sibling_choice
    if PROFILES.get(running, {}).get("ctx", 0) - CFG.get("max_tokens_cap_think", 12288) < est:
        return model, None                                   # контекст не влезает в загруженную — без вариантов
    mine = ADDR.get(session)
    # работает на загруженной: запрос идёт прямо сейчас (LIVE — даже если начался давно: длинный запрос > 120 с раньше не считался,
    # и hermes выгнал omni-q4 из-под opencode) или последний запрос был на ней ≤ 120 с назад
    other = [s for s, t in SEEN.items() if s != session and (not mine or ADDR.get(s) != mine)
             and (LIVE.get(s, {}).get("model") == running or (time.time() - t <= 120 and LAST_MODEL.get(s, running) == running))]
    # (LAST_MODEL только в памяти: после перезапуска Диспетчера неизвестная модель недавней сессии = загруженная — осторожный вариант)
    if not other:
        return model, None
    return running, f"параллельно с {other[0].split(':')[0]}: без перезагрузки — {running} с рассуждением вместо {model}"


def chat_keep_choice(model, running, est, session):
    """07.10 (живой прогон): чат ЦУП на «авто», пока агент работает на gen, выбирал omni-q4 — выгонял gen из-под агента (агенту потом
    ~2.5 мин загрузки + перечитывание контекста на каждое твоё сообщение в чат). Теперь: чат без ручной эскалации (ступень 0) и на
    загруженной модели прямо сейчас работает АГЕНТ — чат отвечает ею, без перезагрузки. -> (модель, пояснение | None)"""
    if not running or model == running or not PROFILES.get(running, {}).get("agents", True) or PROFILES.get(running, {}).get("night"):
        return model, None
    if ESC.st.get(session, {}).get("rung", 0) > 0:
        return model, None                                    # человек поднял ступень кнопкой — как просил
    if PROFILES.get(running, {}).get("ctx", 0) - CFG.get("max_tokens_cap", 8192) < est:
        return model, None
    busy = [s for s, v in LIVE.items() if s != session and v.get("model") == running and not s.startswith("cup:")]
    if not busy:
        return model, None
    return running, f"чат: агент работает на {running} — отвечает она, без перезагрузки"


def choose_base(need, parallel):
    """база по контексту: двойные профили — если работают параллельно и слот вмещает; порядок — route.start_order
    (01.10 вечер: старт с Q4, Q6 — ступень эскалации; было Q6 → Q4)"""
    reserve = CFG.get("max_tokens_cap", 8192)
    R = CFG["route"]
    order = (R.get("start_order_parallel") or ["omni-q4x2", "omni-q4"]) if parallel else (R.get("start_order") or ["omni-q4"])
    for m in order:
        if PROFILES[m]["ctx"] - reserve >= need:
            return m, f"~{need // 1000}K → {m}" + (" (параллельно с другим агентом)" if m.endswith("x2") else "")
    return "omni-q4", f"~{need // 1000}K больше окна любой модели → omni-q4, агент будет читать частями"


def clamp_tokens(body):
    think = (body.get("chat_template_kwargs") or {}).get("enable_thinking") is True
    cap = CFG["max_tokens_cap_think"] if think else CFG["max_tokens_cap"]
    for k in ("max_tokens", "max_completion_tokens"):
        if isinstance(body.get(k), int) and body[k] > cap:
            body[k] = cap


def set_profile_reasoning(body, model):
    effort = PROFILES.get(model, {}).get("thinking_effort")
    if effort:
        options = body.get("chat_template_kwargs") or {}
        body["chat_template_kwargs"] = dict(options, enable_thinking=True, reasoning_effort=effort)
    return bool(effort)


Y_TXT = "СТОП: уступил Windows — ей нужна память. Продолжим, когда освободится."


def queue_busy_by():
    """09.10: кем занята очередь — для карточки ЦУП и текста СТОП агенту (раньше просто «занята monster» / «другая модель»)"""
    if CONS.running:
        return f"консультация монстра №{CONS.running}" + (" (запущена вручную)" if CONS_TASK.get("manual") or CONS.force else "")
    return f"занята {GUARD.current}" if GUARD.current else "занята"


def queue_stop_text():
    if CONS.running:
        return (f"СТОП: видеокарту держит {queue_busy_by()} — она идёт часами. Ждать или остановить её: "
                "ЦУП → Консультант → «Остановить» (вопрос вернётся в очередь). Потом повтори.")
    return "СТОП: очередь — другая модель занята дольше 10 минут. Попробуй позже."


def stop_reply(text, anthropic, model):
    """§10: не 503 (агенты повторяют в цикле), а обычный ответ ассистента."""
    if anthropic:
        return {"id": "fujion-stop", "type": "message", "role": "assistant", "model": model or "dispatcher",
                "content": [{"type": "text", "text": text}], "stop_reason": "end_turn", "usage": {"input_tokens": 0, "output_tokens": 0}}
    return {"id": "fujion-stop", "object": "chat.completion", "model": model or "dispatcher",
            "choices": [{"index": 0, "message": {"role": "assistant", "content": text}, "finish_reason": "stop"}]}


def reply_absorb(obj, rec):
    """07.10: текст ответа модели и вызванные инструменты (поток OpenAI/Anthropic или целый ответ) -> rec["_reply"] — в транскрипт.
    Транскрипт = тело ЗАПРОСА, и итогового ответа шага в нём не было: «Транскрипт» в ЦУП обрывался на последнем результате инструмента"""
    rp = rec.setdefault("_reply", {"text": "", "tools": []})
    CP.track_completion(obj, rec)
    if len(rp["text"]) > 200_000:
        return
    for ch in obj.get("choices") or []:
        d = ch.get("delta") or ch.get("message") or {}
        if isinstance(d.get("content"), str):
            rp["text"] += d["content"]
        for tc in d.get("tool_calls") or []:
            f = tc.get("function") or {}
            if f.get("name"):
                rp["tools"].append({"name": f["name"], "arguments": f.get("arguments") or ""})
            elif rp["tools"] and f.get("arguments"):
                rp["tools"][-1]["arguments"] += f["arguments"]
    t = obj.get("type")
    if t == "content_block_start" and (obj.get("content_block") or {}).get("type") == "tool_use":
        rp["tools"].append({"name": obj["content_block"].get("name"), "arguments": ""})
    elif t == "content_block_delta":
        d = obj.get("delta") or {}
        if d.get("type") == "text_delta":
            rp["text"] += d.get("text", "")
        elif d.get("type") == "input_json_delta" and rp["tools"]:
            rp["tools"][-1]["arguments"] += d.get("partial_json", "")
    elif obj.get("type") == "message" and isinstance(obj.get("content"), list):
        for b in obj["content"]:
            if b.get("type") == "text":
                rp["text"] += b.get("text", "")
            elif b.get("type") == "tool_use":
                rp["tools"].append({"name": b.get("name"), "arguments": json.dumps(b.get("input"), ensure_ascii=False)})


def save_reply(rec):
    """дописать ответ модели в транскрипт сессии (поле reply), если этот запрос транскрипт и записал"""
    rp = rec.get("_reply")
    if not rec.get("_tr") or not rp or not (rp["text"].strip() or rp["tools"]):
        return
    try:
        HISTORY.capture(rec.get("session"), {"request_snapshot": rec.get("_history_id"),
                        "messages": [{"role": "assistant", "content": rp["text"], "tool_calls": rp["tools"]}]}, "reply")
        p = os.path.join(TRANS_DIR, re.sub(r"[^\w.\-]", "_", rec.get("session") or "unknown")[:120] + ".json")
        d = json.load(open(p))
        if d.get("ts", 0) > rec["_tr"] + 0.5:
            return                                        # транскрипт уже переписан более новым запросом
        d["reply"] = {"role": "assistant", "content": rp["text"], "tool_calls": [{"type": "function", "function": t} for t in rp["tools"]],
                      "ts": time.time(), "model": rec.get("model")}
        with open(p + ".tmp", "w") as fh:
            json.dump(d, fh, ensure_ascii=False)
        os.replace(p + ".tmp", p)
    except Exception:
        pass


def gen_phase_kind(obj):
    """что модель делает по куску потока: "думает" (рассуждение) | "пишет ответ" (текст, вызов инструмента) | None. OpenAI — delta.reasoning_content /
    content / tool_calls; Anthropic — content_block_start/delta: thinking | text | tool_use"""
    ch = (obj.get("choices") or [None])[0]
    if ch:
        d = ch.get("delta") or {}
        if d.get("content") or d.get("tool_calls"):
            return "пишет ответ"
        if d.get("reasoning_content") or d.get("reasoning"):
            return "думает"
        return None
    t = obj.get("type")
    if t in ("content_block_start", "content_block_delta"):
        b = obj.get("content_block") or obj.get("delta") or {}
        k = b.get("type") or ""
        if k.startswith("thinking"):
            return "думает"
        if k in ("text", "text_delta", "tool_use", "input_json_delta"):
            return "пишет ответ"
    return None


def gen_phase_absorb(obj, rec):
    live = LIVE.get(rec.get("session"))
    if not rec.get("_live") or not live or live.get("rq") != rec["_live"]:
        return
    progress = obj.get("prompt_progress")
    if isinstance(progress, dict):
        total, cache, processed = (progress.get(k) for k in ("total", "cache", "processed"))
        if all(isinstance(n, int) for n in (total, cache, processed)) and total > 0:
            cache = max(0, min(cache, total))
            live["prompt_progress"] = (total, cache, max(0, min(processed, total) - cache))
    k = gen_phase_kind(obj)
    if k:
        live["gen_phase"] = k


def absorb(obj, rec):
    """цифры из ответа llama-server: timings (OpenAI) или usage (оба пути) + текст ответа для транскрипта"""
    try:
        reply_absorb(obj, rec)
    except Exception:
        pass
    try:
        gen_phase_absorb(obj, rec)
    except Exception:
        pass
    t = obj.get("timings") or {}
    if t:
        rec.update(prompt_n=t.get("prompt_n"), cache_n=t.get("cache_n"), gen_n=t.get("predicted_n"), prompt_ms=t.get("prompt_ms"), gen_ms=t.get("predicted_ms"))
    u = obj.get("usage") or (obj.get("message") or {}).get("usage") or {}
    if u and rec.get("prompt_n") is None:
        rec["prompt_n"] = u.get("input_tokens", u.get("prompt_tokens"))
        rec["cache_n"] = u.get("cache_read_input_tokens")
    if u.get("output_tokens") is not None or u.get("completion_tokens") is not None:
        rec["gen_n"] = rec.get("gen_n") or u.get("output_tokens", u.get("completion_tokens"))


# ---------------------------------------------------------------- служебное для ЦУП
@app.get("/admin/state")
async def admin_state():
    return {"running": await running_model(), "upstream": UP, "profiles": PROFILES, "keepalive_s": KA, "sessions": SESS.snapshot(), "policy": POL["name"],
            "shapes_agents": bool(POL.get("manual") or (POL["ladder"] == "full+agent" and POL["escalation"] and not POL["passive"])), "pins": PINS,
            "consult_running": CONS.running,
            "memory": GUARD.mem, "yielding_to_windows": GUARD.yielding, "relief_age_s": GUARD.relief(), "active": GUARD.active,
            "current": GUARD.current, "last": JOURNAL.tail(5),
            "warmup": {"sessions": ACTIVITY.snapshot(), "models": dict(PRELOAD_STATE)}}


@app.get("/admin/loops")
async def admin_loops():
    """сессии, которые сейчас повторяют один и тот же вызов с тем же результатом (лампа «петля» в ЦУП)"""
    return {"loops": LP.active()}


@app.post("/admin/_forget_seen")
async def forget_seen():
    """только тесты: «никто сейчас не работал» (SEEN/LIVE) — изоляция проверок параллельной работы"""
    if not TEST:
        return JSONResponse({"error": "только в тестах"}, status_code=403)
    SEEN.clear(); LIVE.clear()
    return {"ok": True}


@app.post("/admin/_fake_mem")
async def fake_mem(request: Request):
    if not TEST:
        return JSONResponse({"error": "только в тестах"}, status_code=403)
    GUARD.fake = await request.json(); GUARD.mem = GUARD.read_mem()
    if "crit_s" in GUARD.fake:                        # тесты: порог «критично мало» без ожидания 45 с
        GUARD.cfg["win_free_crit_s"] = GUARD.fake["crit_s"]
    if "extreme_s" in GUARD.fake:                     # тесты: «задыхается окончательно» без ожидания 3 мин
        GUARD.cfg["win_free_extreme_s"] = GUARD.fake["extreme_s"]
    await GUARD.decide(unload_all)
    return {"yielding": GUARD.yielding, "mem": GUARD.mem}


@app.get("/admin/log")
async def admin_log(n: int = 50):
    return JOURNAL.tail(min(n, 1000))


RATINGS = ("good", "ok", "bad")


@app.post("/admin/rate")
async def admin_rate(request: Request):
    """Оценка хода человеком (идея Алексея 01.10: кнопки под ответом в консоли ЦУП): good — справилась, ok — нейтрально
    (считается успехом, пишется отдельно), bad — не справилась. bad = неудача хода: ступень вверх сразу (человек — судья
    надёжнее любых сигналов), память провала держит её на следующих ходах. good/ok — память провала сброшена.
    Каждая оценка — ещё и разметка: граница и исход хода (данные для H1/H4, калибровка N). В passive — только журнал."""
    j = await request.json()
    session, verdict = j.get("session"), j.get("verdict")
    if verdict not in RATINGS or not session:
        return JSONResponse({"error": f"нужны session и verdict из {RATINGS}"}, status_code=400)
    snap = SESS.snapshot().get(session)
    turn = j.get("turn", snap["turn"] if snap else None)
    st = ESC.st.get(session)
    rung_before = st["rung"] if st else None
    # на чём был оценённый ход: последний рабочий запрос хода + сумма по ходу (для агрегации)
    rows = [r for r in JOURNAL.turn_rows(session, turn) if not r.get("service")] if turn is not None else []
    last = rows[-1] if rows else {}
    lad = ESC.ladder(st["base"], st.get("aware", False)) if st and st.get("base") else []
    spec = lad[rung_before] if lad and rung_before is not None and rung_before < len(lad) else None
    pin = active_pin(session)
    info = dict(agent=last.get("agent") or session.split(":")[0], model=last.get("model"), think=last.get("think"), form=last.get("form"),
                base=st["base"] if st else None, pinned=int(bool(pin)),
                rung_label=(f"{spec['model']} · {'думает' if spec.get('think') else 'быстро'}" + (f" · {spec['agent']}" if spec.get("agent") else "")) if spec else None,
                turn_requests=len(rows), turn_sec=round(sum(r.get("sec") or 0 for r in rows), 1),
                turn_tokens_in=sum((r.get("prompt_n") or 0) for r in rows), turn_tokens_out=sum((r.get("gen_n") or 0) for r in rows),
                user_hash=last.get("user_hash"), user_preview=(last.get("user_preview") or "")[:300])
    effect = "журнал"
    if not POL["passive"] and POL["escalation"]:
        if verdict == "bad":   # следующий ход сессии начнётся с поднятой ступени (память провала, memory_s)
            ESC.up(session, "оценка человека: не справилась" + (f" ({j['note']})" if j.get("note") else ""))
            effect = f"ступень {ESC.state(session)['rung']}"
        else:
            ESC.state(session)["floor"] = (0, 0); effect = "память провала сброшена"
    JOURNAL.write_rating(dict(ts=time.time(), session=session, turn=turn, verdict=verdict, note=(j.get("note") or "")[:500],
                              rung_before=rung_before, effect=effect, policy=POL["name"], **info))
    publish("rating", {"session": session, "turn": turn, "verdict": verdict, "effect": effect})
    return {"ok": True, "session": session, "turn": turn, "verdict": verdict, "effect": effect, "model": info["model"], "rung": info["rung_label"]}


@app.get("/admin/ratings")
async def admin_ratings(n: int = 100):
    return JOURNAL.ratings(min(n, 1000))


def wilson(k, n, z=1.96):
    if not n:
        return None, None
    p = k / n; d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d; h = z * ((p * (1 - p) / n + z * z / (4 * n * n)) ** 0.5) / d
    return round(max(0.0, c - h), 3), round(min(1.0, c + h), 3)


@app.get("/admin/ratings/summary")
async def admin_ratings_summary(by: str = "agent,model,think,form", days: float = 0):
    """сводка оценок по группам (агент, модель, рассуждение, форма агента, ступень, политика…): справилась / нормально / не
    справилась, доля успеха (good+ok) с интервалом Уилсона, среднее время хода. days>0 — только за последние N дней."""
    keys = [k for k in by.split(",") if k in JOURNAL.RCOLS]
    rows = JOURNAL.ratings(10 ** 7)
    if days:
        rows = [r for r in rows if r["ts"] and r["ts"] >= time.time() - days * 86400]
    groups = {}
    for r in rows:
        g = groups.setdefault(tuple(r.get(k) for k in keys), {"good": 0, "ok": 0, "bad": 0, "sec": []})
        g[r["verdict"]] = g.get(r["verdict"], 0) + 1
        if r.get("turn_sec"):
            g["sec"].append(r["turn_sec"])
    out = []
    for key, g in groups.items():
        n = g["good"] + g["ok"] + g["bad"]
        lo, hi = wilson(g["good"] + g["ok"], n)
        out.append({**dict(zip(keys, key)), "n": n, "good": g["good"], "ok": g["ok"], "bad": g["bad"],
                    "success": round((g["good"] + g["ok"]) / n, 3) if n else None, "ci95": [lo, hi],
                    "mean_turn_sec": round(sum(g["sec"]) / len(g["sec"]), 1) if g["sec"] else None})
    out.sort(key=lambda x: -x["n"])
    return {"by": keys, "total": len(rows), "groups": out}


STEP_BRIEF = ("id", "turn", "types", "complexity", "user_preview", "user_score", "user_label", "user_complexity", "dur_s", "requests",
              "rung_label_start", "rung_label_end", "model_end", "triage_err", "ts_start")


@app.get("/admin/ladder")
async def admin_ladder():
    """ступени сессий для ЦУП: где каждая сессия на лестнице, что пробовали, какая следующая, текущий шаг"""
    out = {}
    snap = SESS.snapshot()
    for s, st in ESC.st.items():
        lad = ESC.ladder(st["base"], st.get("aware", False)) if st.get("base") else []
        step = STEPS.get(STEP_OF[s]) if s in STEP_OF else None
        out[s] = {"rung": st["rung"], "base": st["base"], "turn": st["turn"], "tried": st["tried"], "aware": st.get("aware", False),
                  "ladder": lad, "pin": active_pin(s, ADDR.get(s)), "addr": ADDR.get(s), "seen": SEEN.get(s),
                  "step": dict({k: step[k] for k in STEP_BRIEF}, n=STEPS.ordinal(s, step["id"])) if step else None,
                  "parent": snap.get(s, {}).get("parent")}
    # 03.10: сессии с ФИКСАЦИЕЙ модели лестницу не заводят (ESC.st их не знает) — карточка запуска в ЦУП не видела их шага вообще
    # (первый шаг не отображался). Добавляем такие сессии: шаг, фиксация, адрес; лестницы нет.
    for s in set(STEP_OF) | {k for k in ADDR if k in snap}:
        if s in out or not ADDR.get(s):
            continue
        step = STEPS.get(STEP_OF[s]) if s in STEP_OF else None
        if step and step.get("session") != s:        # сессия подагента: её шаг — шаг родителя, отдельной карточки/«живой» записи не нужно
            continue
        out[s] = {"rung": None, "base": None, "turn": snap.get(s, {}).get("turn"), "tried": [], "aware": False, "ladder": [],
                  "pin": active_pin(s, ADDR.get(s)), "addr": ADDR.get(s), "seen": SEEN.get(s),
                  "step": dict({k: step[k] for k in STEP_BRIEF}, n=STEPS.ordinal(s, step["id"])) if step else None,
                  "parent": snap.get(s, {}).get("parent")}
    await add_live(out, snap)
    return {"policy": POL["name"], "sessions": out, "global_pin": PINS.get("global"), "mode": SETTINGS["mode"], "perms": SETTINGS["perms"]}


async def add_live(out, snap):
    """07.10: «сейчас» для карточек ЦУП — идущий запрос сессии (или её подагента) + прогресс слота модели (llama-server /slots):
    сколько контекста прочитано, сколько написано. Слот к сессии привязывается, только если у модели один запрос в работе."""
    now = time.time()
    for s in [k for k, v in LIVE.items() if now - v["since"] > 3600]:
        LIVE.pop(s, None)                                  # запрос оборвался без записи в журнал — не держать вечно
    running = await running_model() if LIVE else None
    slots = []
    if running and any(v.get("model") == running for v in LIVE.values()):
        try:
            slots = [x for x in (await CLIENT.get(f"{UP}/upstream/{running}/slots", timeout=2)).json() if x.get("is_processing")]
        except Exception:
            slots = []
    by_model = {}
    for v in LIVE.values():
        by_model[v.get("model")] = by_model.get(v.get("model"), 0) + 1
    for s, x in out.items():
        cand = [(s, False)] + [(c, True) for c, st in snap.items() if st.get("parent") and f"{c.split(':')[0]}:{st['parent']}" == s]
        k, child = next(((c, ch) for c, ch in cand if c in LIVE), (None, False))
        if not k:
            continue
        v = dict(LIVE[k], sub=child, age_s=round(now - LIVE[k]["since"]))
        v.pop("rq", None)
        progress = v.pop("prompt_progress", None)
        generation = v.pop("gen_phase", None)
        if v.get("phase") == "запрос":
            # Данные слота пригодны только для одного запроса, включая служебные.
            if (v.get("model") == running and len(slots) == 1 and by_model.get(running) == 1
                    and GUARD.active.get(running, 0) <= 1):
                sl = slots[0]
                v["decoded"] = sum((t.get("n_decoded") or 0) for t in sl.get("next_token") or [])
                if progress is None:
                    total = sl.get("n_prompt_tokens") or 0
                    cache = min(sl.get("n_prompt_tokens_cache") or 0, total)
                    progress = (total, cache, sl.get("n_prompt_tokens_processed") or 0)
            if progress:
                total, cache, done = progress
                need = total - cache
                v.update(prompt_total=total, prompt_cached=cache, prompt_need=need, prompt_done=min(done, need), cached=cache)
            if generation:
                v["phase"] = generation
            elif v.get("decoded"):
                v["phase"] = "генерирует"
            elif progress and total:
                v["phase"] = "ждёт первый токен" if done >= need else "читает контекст"
            elif v.get("model") and v["model"] != running:
                v["phase"] = "загрузка модели"
        x["now"] = v


@app.post("/admin/forget")
async def admin_forget(request: Request):
    """удалить разговор чата ЦУП насовсем (решение Алексея 01.10): {chat: <id>} — сессии *cup:<id> (авто, явная модель,
    без цензуры): транскрипт, строки журнала, старые оценки-советы, состояние лестницы; в оценках человека стирается текст
    (сама оценка без текста остаётся для статистики). Только чат — сессии агентов так не удаляются."""
    cid = re.sub(r"[^\w\-]", "", str((await request.json()).get("chat") or ""))
    if not cid:
        return JSONResponse({"error": "нужен chat"}, status_code=400)
    pat = f"%cup:{cid}"
    sess = {s for s in list(ESC.st) + list(ADDR) + list(SESS.snapshot()) if s.endswith(f"cup:{cid}")}
    gone = {"transcripts": 0}
    if os.path.isdir(TRANS_DIR):
        for fn in os.listdir(TRANS_DIR):
            p = os.path.join(TRANS_DIR, fn)
            try:
                s = json.load(open(p)).get("session") or ""
            except Exception:
                continue
            if s.endswith(f"cup:{cid}"):
                os.remove(p); gone["transcripts"] += 1
    with JOURNAL.lock:
        db = JOURNAL.db
        gone["requests"] = db.execute("DELETE FROM requests WHERE session LIKE ?", (pat,)).rowcount
        try:
            gone["advice"] = db.execute("DELETE FROM advice WHERE session LIKE ?", (pat,)).rowcount
        except sqlite3.OperationalError:
            gone["advice"] = 0
        JOURNAL._ratings_table()
        gone["ratings_text"] = db.execute("UPDATE ratings SET user_preview=NULL, note=NULL, user_hash=NULL WHERE session LIKE ?", (pat,)).rowcount
        db.commit()
    for s in sess:
        for d in (ESC.st, ADDR, SEEN, STEP_OF):
            d.pop(s, None)
        with SESS.lock:
            SESS.s.pop(s, None)
    for k in [k for k in HINTS if k.endswith(f":{cid}")]:
        HINTS.pop(k, None)
    save_state()
    return {"ok": True, "chat": cid, **gone}


# ---------------------------------------------------------------- уборка (02.10, ЦУП → Управление → «Уборка»): таблицы и файлы Диспетчера
def _files(d, keep=()):
    n = b = 0
    if os.path.isdir(d):
        for fn in os.listdir(d):
            p = os.path.join(d, fn)
            if fn not in keep and os.path.isfile(p) and not os.path.islink(p):
                n += 1; b += os.path.getsize(p)
    return n, b


def _rows(db, lock, *tables):
    n = 0
    with lock:
        for t in tables:
            try:
                n += db.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]
            except sqlite3.OperationalError:
                pass
    return n


def _wipe_files(d, keep=()):
    """только обычные файлы папки (папки и ссылки не трогаем) -> (сколько, байт)"""
    n = b = 0
    if os.path.isdir(d):
        for fn in os.listdir(d):
            p = os.path.join(d, fn)
            if fn in keep or os.path.islink(p) or not os.path.isfile(p):
                continue
            try:
                b += os.path.getsize(p); os.remove(p); n += 1
            except OSError:
                pass
    return n, b


def _wipe_tables(db, lock, *tables):
    n = 0
    with lock:
        for t in tables:
            try:
                n += db.execute(f"DELETE FROM {t}").rowcount
            except sqlite3.OperationalError:
                pass
        db.commit()
    return n


CLEAN_IDS = ("transcripts", "journal", "consults", "state", "steps")


@app.get("/admin/cleanup")
async def admin_cleanup_scan():
    """сколько чего накопилось в Диспетчере: переписки (файлы), журнал запросов, консультации, ступени/адреса/фиксации, шаги и оценки"""
    JOURNAL._ratings_table()
    tn, tb = _files(TRANS_DIR)
    cn, cb = _files(CONS.dir, keep=("settings.json",))
    jp = os.environ.get("DISPATCHER_JOURNAL", CFG["journal"])
    return {"transcripts": {"count": tn, "bytes": tb},
            "journal": {"count": _rows(JOURNAL.db, JOURNAL.lock, "requests", "advice")},
            "consults": {"count": _rows(CONS.db, CONS.lock, "consults"), "bytes": cb},
            "state": {"count": len(ESC.st) + len(ADDR) + len(PINS) + len(HINTS)},
            "steps": {"count": _rows(STEPS.db, STEPS.lock, "agent_steps"), "ratings": _rows(JOURNAL.db, JOURNAL.lock, "ratings")},
            "db_bytes": os.path.getsize(jp) if os.path.exists(jp) else 0}


@app.post("/admin/cleanup")
async def admin_cleanup(request: Request):
    """{what: [transcripts|journal|consults|state|steps]} — стереть насовсем (решение Алексея 02.10: чистка WSL одной кнопкой; подтверждение — в ЦУП).
    Не трогает: настройки (settings.json, окно консультанта), код, модели. Идущую консультацию не прерывает — отказ."""
    j = await request.json()
    what = [w for w in (j.get("what") or []) if w in CLEAN_IDS]
    if not what:
        return JSONResponse({"error": "что чистить: " + " | ".join(CLEAN_IDS)}, status_code=400)
    if CONS.running:
        return JSONResponse({"error": f"сейчас идёт консультация {CONS.running} — дождись конца"}, status_code=409)
    JOURNAL._ratings_table()
    out = {}
    for w in what:
        if w == "transcripts":
            n, b = _wipe_files(TRANS_DIR); out[w] = {"count": n, "bytes": b}
        elif w == "journal":
            out[w] = {"count": _wipe_tables(JOURNAL.db, JOURNAL.lock, "requests", "advice")}
        elif w == "consults":
            n, b = _wipe_files(CONS.dir, keep=("settings.json",))
            out[w] = {"count": _wipe_tables(CONS.db, CONS.lock, "consults"), "bytes": b}
            DELIVER.clear()
        elif w == "state":
            k = len(ESC.st) + len(ADDR) + len(PINS) + len(HINTS)
            for d in (ESC.st, ADDR, SEEN, STEP_OF, HINTS, PIN, DELIVER, PINS, TURN_CHOICES):
                d.clear()
            with SESS.lock:
                SESS.s.clear()
            save_pins(); save_state(); out[w] = {"count": k}
        elif w == "steps":
            out[w] = {"count": _wipe_tables(STEPS.db, STEPS.lock, "agent_steps", "agent_step_types"),
                      "ratings": _wipe_tables(JOURNAL.db, JOURNAL.lock, "ratings")}
            STEP_OF.clear()
    try:
        with JOURNAL.lock:
            JOURNAL.db.execute("VACUUM")          # вернуть место файлу журнала
    except Exception:
        pass
    publish("cleanup", {"what": what})
    return {"ok": True, "done": out}


@app.get("/admin/settings")
async def admin_settings_get():
    chat_model = (active_pin(None) or {}).get("model") or SETTINGS["defaults"]["model"]
    return dict(SETTINGS, mode="manual" if POL.get("manual") else SETTINGS["mode"],
                manual_selection=bool(POL.get("manual")), chat_model=chat_model)


@app.post("/admin/settings")
async def admin_settings(request: Request):
    """{mode?: auto|manual, perms?: normal|light|bypass} — режимы для агентов (ЦУП → Управление); perms читает и мост к Windows"""
    j = await request.json()
    if POL.get("manual") and j.get("mode") == "auto":
        return JSONResponse({"error": "автоматическая эскалация снята; модель выбирает человек"}, status_code=400)
    if j.get("mode") not in (None, "auto", "manual") or j.get("perms") not in (None, *PERMS):
        return JSONResponse({"error": "mode: auto|manual, perms: normal|light|bypass"}, status_code=400)
    d = j.get("defaults")
    if d is not None:                      # ручной режим (12.11): чем идёт сессия, где человек ничего не выбрал
        migrate_pin(d)
        err = check_choice(d)
        if err:
            return JSONResponse({"error": err}, status_code=400)
        SETTINGS["defaults"] = {"model": d.get("model") or SETTINGS["defaults"]["model"], "think": bool(d.get("think")),
                                "agent": d.get("agent") or SETTINGS["defaults"].get("agent"), "skills": list(d.get("skills") or [])}
    if "pair_x2" in j:
        SETTINGS["pair_x2"] = bool(j["pair_x2"])
    SETTINGS.update({k: j[k] for k in ("mode", "perms") if j.get(k)})
    save_settings(); publish("settings", dict(SETTINGS))
    return {"ok": True, **SETTINGS}


def check_choice(j):
    """проверка выбора человека (модель / форма агента / skills) -> текст ошибки или None"""
    m = j.get("model")
    if m and m not in PROFILES:
        return f"нет профиля {m}"
    if m and not PROFILES[m].get("agents", True):
        return f"{m} — только для чата без сети"
    if j.get("agent") not in (None, "", "core", "slim", "full"):
        return "agent: core | slim | full"
    bad = [s for s in (j.get("skills") or []) if not SK.find(s)]
    if bad:
        return f"нет skill: {', '.join(bad)}"
    return None


@app.get("/admin/skills")
async def admin_skills():
    """каталог skills с ценой в токенах (ЦУП: выбор при запуске и в карточке); по умолчанию все выключены"""
    return {"skills": SK.catalog(refresh=True), "total_chars_max": SK.MAX_TOTAL_CHARS}


def session_of(session=None, addr=None):
    if session:
        return session
    return next((s for s, a in ADDR.items() if a == addr), None) if addr else None


@app.post("/admin/rung")
async def admin_rung(request: Request):
    """ступень вручную: {session | addr, rung} — в режиме «вручную» так и только так меняется ступень (в авто — тоже можно)"""
    if POL.get("manual"):
        return JSONResponse({"error": "лестница снята; выбери модель и форму агента"}, status_code=410)
    j = await request.json()
    s = session_of(j.get("session"), j.get("addr"))
    if not s or s not in ESC.st:
        return JSONResponse({"error": "сессия ещё не обращалась к моделям — ступень можно выбрать после первого запроса"}, status_code=404)
    r = ESC.set_rung(s, j.get("rung", 0))
    publish("rung", {"session": s, "rung": r})
    return {"ok": True, "session": s, "rung": r, "label": rung_label(s, r)}


@app.post("/admin/step/rate")
async def admin_step_rate(request: Request):
    """оценка шага человеком: {step_id | session | addr, score 1–7?, complexity 1–10?, note?}.
    score: 7 Блестяще · 6 Отлично · 5 Хорошо · 4 Нормально · 3 Плохо · 2 Очень плохо · 1 Провал.
    В авто ≤ 3 — неудача шага: ступень вверх (как «не справилась»); ≥ 4 — память провала сброшена. Вручную — только запись."""
    j = await request.json()
    s = session_of(j.get("session"), j.get("addr"))
    sid = j.get("step_id") or (STEP_OF.get(s) if s else None)
    step = STEPS.get(sid) if sid else None
    if not step:
        return JSONResponse({"error": "шага нет — агент ещё не обращался к моделям"}, status_code=404)
    score, cx = j.get("score"), j.get("complexity")
    # сложность человека — 0–10 (01.10 вечер: ползунок рождается ровно по центру, на 5)
    if score is not None and score not in ST.SCORES or cx is not None and not (isinstance(cx, int) and 0 <= cx <= 10):
        return JSONResponse({"error": "score 1–7, complexity 0–10"}, status_code=400)
    s = s or step.get("session")
    # 01.10 вечер (Алексей): оценка шага — только ДО следующего шага; написал агенту новое сообщение — шаг закрыт, пусто = NaN
    if not POL.get("manual") and step["kind"] == "agent" and STEP_OF.get(step.get("session")) != sid:
        return JSONResponse({"error": "шаг закрыт: оценивать можно до следующего сообщения агенту"}, status_code=409)
    STEPS.rate(sid, score, cx, j.get("note"))
    effect = "записано"
    live = step["kind"] == "agent" and s and STEP_OF.get(s) == sid      # эскалация — только по текущему шагу
    # 07.10 (живой прогон TutorScope): шаг шёл под РАЗОВОЙ фиксацией — после шага вернётся снимок лестницы (pin["esc"]), и эффект
    # оценки, применённый к живому состоянию, пропадал: «Хорошо» → «память провала сброшена», а следующий шаг начинался со ступени 6.
    # Теперь оценка применяется к снимку — к тому, что вернётся
    once = None if POL.get("manual") else next((p for p in PINS.values() if p.get("once") and p.get("sess") == s and p.get("turn") == step.get("turn") and p.get("esc")), None)
    if once and score is not None:
        live_st = ESC.st.get(s)
        ESC.st[s] = json.loads(json.dumps(once["esc"], default=list))
        ESC.st[s]["floor"] = tuple(ESC.st[s].get("floor") or (0, 0))
    if score is not None and live and SETTINGS["mode"] == "auto" and not POL["passive"] and POL["escalation"] and s in ESC.st:
        # 02.10 (Алексей): оценку шага можно менять — последняя и решает. Раньше эффект применялся поверх предыдущего (3 → 2 копило
        # подъёмы, 3 → 6 ступень не возвращало, повтор той же оценки поднимал снова): «первая оценка выбирала модель, дальше
        # смена оценки на модель не влияла». Теперь: прежний эффект ЭТОЙ оценки откатывается (если ступень с тех пор никто
        # другой — застревание, escalate — не двигал), потом применяется эффект новой оценки от того же исходного состояния.
        prev = RATE_FX.pop(sid, None)
        if prev and ESC.state(s)["rung"] == prev["after"] and ESC.state(s).get("turn") == prev["turn"]:
            ESC.restore(s, prev["snap"])
        snap0 = ESC.snapshot(s)
        if score <= 3:
            # без баллов в причине — модели они ни к чему. Плохо — ступень; Очень плохо — следующий пролёт; Провал — gen быстрый
            why = "человека не устроил результат"
            if score == 3:
                ESC.up(s, why)
            else:
                ESC.jump(s, "gen" if score == 1 else "span", why)
            effect = f"ступень {ESC.state(s)['rung']}: {rung_label(s, ESC.state(s)['rung'])}"
        else:
            ESC.state(s)["floor"] = (0, 0); effect = "записано, память провала сброшена"
        if prev:
            effect += " · эффект прежней оценки заменён"
        RATE_FX[sid] = {"snap": snap0, "after": ESC.state(s)["rung"], "turn": ESC.state(s).get("turn"), "score": score}
        while len(RATE_FX) > 200:
            RATE_FX.pop(next(iter(RATE_FX)))
    if once and score is not None:
        once["esc"] = json.loads(json.dumps(ESC.st[s], default=list))      # оценённый снимок вернётся после шага
        if live_st is not None:
            ESC.st[s] = live_st
        save_pins()
    if score is not None:      # и в общую таблицу оценок (совместимость: good/ok/bad)
        JOURNAL.write_rating(dict(ts=time.time(), session=s, turn=step.get("turn"), verdict="bad" if score <= 3 else "ok" if score == 4 else "good",
                                  note=f"{score} {ST.SCORES[score]}" + (f": {j['note']}" if j.get("note") else ""), effect=effect, policy=POL["name"],
                                  agent=step.get("agent"), model=step.get("model_end") or step.get("model_start"), think=step.get("think_end"),
                                  form=step.get("form_end"), rung_label=step.get("rung_label_end") or step.get("rung_label_start"),
                                  turn_requests=step.get("requests"), turn_sec=step.get("dur_s"), turn_tokens_in=step.get("tokens_in"),
                                  turn_tokens_out=step.get("tokens_out"), user_hash=step.get("user_hash"), user_preview=(step.get("user_preview") or "")[:300],
                                  pinned=step.get("pinned")))
    publish("step", {"id": sid, "score": score})
    return {"ok": True, "step_id": sid, "effect": effect, "label": ST.SCORES.get(score)}


@app.get("/admin/steps")
async def admin_steps(session: str = "", addr: str = "", n: int = 100):
    """шаги сессии (или цепочки адресов «Продолжить» через запятую) — новые сверху"""
    addrs = [a for a in addr.split(",") if a]
    sessions = {session} | {s for s, a in ADDR.items() if a in addrs}
    rows = STEPS.list(sessions, addrs, min(n, 1000))
    for r in rows:      # open — шаг ещё можно оценить (текущий шаг сессии; консультант — всегда); n — номер шага в сессии
        r["open"] = r["kind"] == "consult" or STEP_OF.get(r["session"]) == r["id"]
        r["n"] = STEPS.ordinal(r["session"], r["id"]) if r["kind"] == "agent" else None
    return rows


# ---- 07.10 (Алексей): ручная правка шагов — ЦУП → Управление → «Шаги». Оценки здесь — только запись (лестницу не двигают:
# это исправление учёта задним числом, а не оценка живого шага). Удалённое и слитое — в корзину agent_steps_trash, можно вернуть.
@app.post("/admin/steps/edit")
async def admin_steps_edit(request: Request):
    j = await request.json()
    sid, f = j.get("id"), dict(j.get("fields") or {})
    if not STEPS.get(sid):
        return JSONResponse({"error": "нет такого шага"}, status_code=404)
    if f.get("user_score") is not None and f["user_score"] not in ST.SCORES or \
       f.get("user_complexity") is not None and not (isinstance(f["user_complexity"], int) and 0 <= f["user_complexity"] <= 10) or \
       f.get("complexity") is not None and not (isinstance(f["complexity"], int) and 1 <= f["complexity"] <= 10):
        return JSONResponse({"error": "user_score 1–7 или null, user_complexity 0–10, complexity 1–10"}, status_code=400)
    row = STEPS.edit(sid, f)
    publish("step", {"id": sid, "edited": True})
    return {"ok": True, "step": row}


@app.post("/admin/steps/move_rating")
async def admin_steps_move_rating(request: Request):
    """перенести оценку человека (оценка, сложность, заметка) с одного шага на другой; на исходном — пусто"""
    j = await request.json()
    a, b = STEPS.get(j.get("from")), STEPS.get(j.get("to"))
    if not a or not b:
        return JSONResponse({"error": "нет такого шага"}, status_code=404)
    STEPS.update(b["id"], **{k: a[k] for k in ("user_score", "user_label", "user_complexity", "user_note", "rated_ts")})
    STEPS.update(a["id"], user_score=None, user_label=None, user_complexity=None, user_note=None, rated_ts=None)
    publish("step", {"id": b["id"], "edited": True})
    return {"ok": True, "from": a["id"], "to": b["id"]}


@app.post("/admin/steps/delete")
async def admin_steps_delete(request: Request):
    sid = (await request.json()).get("id")
    if not STEPS.remove(sid, "удалён вручную (ЦУП)"):
        return JSONResponse({"error": "нет такого шага"}, status_code=404)
    for s in [s for s, i in STEP_OF.items() if i == sid]:
        STEP_OF.pop(s, None)
    publish("step", {"id": sid, "deleted": True})
    return {"ok": True}


@app.post("/admin/steps/merge")
async def admin_steps_merge(request: Request):
    """{into, ids: [...]} — слить шаги ids в into (телеметрия суммируется, строки ids — в корзину)"""
    j = await request.json()
    into, ids = j.get("into"), [i for i in (j.get("ids") or []) if i != j.get("into")]
    row = STEPS.merge(into, ids)
    if not row:
        return JSONResponse({"error": "нечего сливать (нет шагов)"}, status_code=400)
    for s, i in list(STEP_OF.items()):
        if i in ids:
            STEP_OF[s] = into
    publish("step", {"id": into, "edited": True})
    return {"ok": True, "step": row}


@app.get("/admin/steps/trash")
async def admin_steps_trash(n: int = 50):
    return STEPS.trash(min(n, 500))


@app.post("/admin/steps/restore")
async def admin_steps_restore(request: Request):
    sid = (await request.json()).get("id")
    if not STEPS.restore(sid):
        return JSONResponse({"error": "в корзине нет такого шага (или он уже есть в таблице)"}, status_code=400)
    # 07.10: удаление отвязало сессию от шага — возврат привязывает обратно, если у сессии нет другого текущего шага
    # (иначе следующий запрос того же хода открывал новый шаг рядом с возвращённым)
    row = STEPS.get(sid) or {}
    if row.get("session") and row["session"] not in STEP_OF:
        STEP_OF[row["session"]] = sid
    publish("step", {"id": sid, "restored": True})
    return {"ok": True}


@app.get("/admin/steps.csv")
async def admin_steps_csv():
    return Response(STEPS.csv(), media_type="text/csv; charset=utf-8", headers={"Content-Disposition": "attachment; filename=agent_steps.csv"})


@app.get("/admin/steps/scales")
async def admin_steps_scales():
    """словарь шкал для ЦУП и анализа: типы, оси с якорями, оценки человека"""
    return {"types": ST.TYPES, "complexity": ST.COMPLEXITY, "axes": ST.AXES, "scores": ST.SCORES}


@app.post("/admin/pin")
async def admin_pin(request: Request):
    """§14: {session | "global", model?, think?, agent? (core|full), ttl_s?} — фиксация; {..., "clear": true} — снять"""
    j = await request.json()
    if "scope" in j and "session" not in j:
        return JSONResponse({"error": "Область фиксации задаётся полем session; scope — поле ответа. Общая фиксация не изменена."}, status_code=400)
    key = j.get("session") or "global"
    if j.get("clear"):
        old = PINS.get(key)
        if old and old.get("once"):
            end_once(key, old)       # снимаем разовую до конца шага: вернуть прежнюю фиксацию и ступень
        else:
            PINS.pop(key, None); save_pins(); publish("pin", {"session": key, "pin": None})
        return {"ok": True, "cleared": key}
    migrate_pin(j)
    m = j.get("model")
    err = check_choice(j)
    if err:
        return JSONResponse({"error": err}, status_code=400)
    p = {"model": m, "think": bool(j.get("think")), "agent": j.get("agent") or None, "skills": list(j.get("skills") or []), "scope": key,
         "once": bool(j.get("once")), "until": time.time() + float(j["ttl_s"]) if j.get("ttl_s") else None}
    if p["once"]:                  # разовая поверх постоянной: постоянную запомнить и вернуть после шага (разовую поверх разовой — прежняя остаётся)
        prev = PINS.get(key)
        p["prev"] = (prev.get("prev") if prev.get("once") else prev) if prev else None
        p["after_turn"] = session_turn(key)       # 02.10: поставили посреди хода — он доигрывается как был, разовая начнётся со следующего
    PINS[key] = p; save_pins(); publish("pin", {"session": key, "pin": p})
    # 02.10: модель фиксации — грузим сразу (остальные выгружает llama-swap), если агенты сейчас не работают: иначе
    # текущий ход потянул бы обратно свою модель, и они бы гоняли друг друга
    loading = False
    if m and (POL.get("manual") or (p["once"] and time.time() - LAST_AGENT[0] > 30)):
        loading = await start_preload(m, owner=ADDR.get(key, key) if key != "global" else None,
                                      exact=m in SIBLING and PROFILES[m].get("slots", 1) > 1)
    return {"ok": True, "pin": p, "preloading": loading}


async def start_preload(model, owner=None, *, exact=False):
    """Prepare a model without generating tokens or evicting another live agent's model."""
    if model not in PROFILES or not PROFILES[model].get("agents", True) or warmup_blocked():
        return False
    if model in PRELOAD_TASKS and not PRELOAD_TASKS[model].done():
        return True
    cur = await running_model()
    if cur == model or (not exact and family(model) == family(cur)) or await running_model("starting"):
        return False
    if cur and (LIVE or sum(GUARD.active.values()) or ACTIVITY.owns(cur, except_addr=owner)):
        return False
    if cur and (owner is None or not POL.get("manual")) and (cur in ("gen", "monster") or any(time.time() - t < 60 for t in SEEN.values())):
        return False
    ok, _ = GUARD.fits(model, cur)
    if not ok:
        return False

    async def _pre(m=model):
        acquired = False
        epoch = GUARD.unloads
        try:
            await GUARD.acquire(m, 1)
            acquired = True
            current = await running_model()
            fits, _ = GUARD.fits(m, current)
            replacing = current and current != m and (exact or family(current) != family(m))
            if warmup_blocked() or GUARD.unloads != epoch or not fits or (replacing and ACTIVITY.owns(current, except_addr=owner)):
                PRELOAD_STATE[m] = {"state": "deferred", "owner": owner}
                return
            PRELOAD_STATE[m] = {"state": "loading", "owner": owner}
            r = await CLIENT.get(f"{UP}/upstream/{m}/props", timeout=600)
            r.raise_for_status()
            PRELOAD_STATE[m] = {"state": "ready", "owner": owner}
        except asyncio.CancelledError:
            PRELOAD_STATE[m] = {"state": "cancelled", "owner": owner}
            raise
        except Exception as e:
            PRELOAD_STATE[m] = {"state": "failed", "owner": owner, "error": (str(e) or type(e).__name__)[:160]}
        finally:
            if acquired:
                await GUARD.release(m)
            PRELOAD_TASKS.pop(m, None)
    PRELOAD_STATE[model] = {"state": "queued", "owner": owner}
    PRELOAD_TASKS[model] = asyncio.create_task(_pre())
    return True


def warmup_blocked():
    return GUARD.yielding or GUARD.pending_unload or GUARD.relief() is not None or bool(CONS.running)


async def keep_model_alive():
    """A no-generation heartbeat. ignorePaths in llama-swap prevents this request from loading a stopped model."""
    if not ACTIVITY.active() or warmup_blocked():
        return False
    cur = await running_model()
    if not cur or not ACTIVITY.owns(cur) or sum(GUARD.active.values()):
        return False
    r = await CLIENT.get(f"{UP}/upstream/{cur}/health", timeout=3)
    return r.is_success


async def warmup_loop():
    while True:
        await asyncio.sleep((CFG.get("preload") or {}).get("heartbeat_s", 20))
        try:
            await keep_model_alive()
        except Exception:
            pass


@app.post("/admin/activity")
async def admin_activity(request: Request):
    j = await request.json()
    agent, rid, event = j.get("agent"), j.get("rid"), j.get("event")
    if agent not in ("opencode", "hermes", "kimi", "prime", "claude") or not isinstance(rid, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,80}", rid) or event not in ("alive", "typing", "closed"):
        return JSONResponse({"error": "agent, rid and event (alive/typing/closed) are required"}, status_code=400)
    addr = f"{agent}:{rid}"
    if event == "closed":
        ACTIVITY.close(addr)
        for model, task in list(PRELOAD_TASKS.items()):
            if PRELOAD_STATE.get(model, {}).get("owner") == addr and not ACTIVITY.owns(model):
                task.cancel()
        return {"ok": True}
    sess = session_of(addr=addr) or ALIAS.get(addr)
    pin = active_pin(sess, addr) or {}
    selected = pin.get("model") or LAST_MODEL.get(sess) or SETTINGS["defaults"]["model"]
    ACTIVITY.touch(addr, selected, LAST_MODEL.get(sess))
    loading = await start_preload(selected, owner=addr) if event == "typing" else False
    return {"ok": True, "model": selected, "preloading": loading}


@app.post("/admin/estimate")
async def admin_estimate(request: Request):
    """оценка ДО загрузки модели (ЦУП / cup agent): {message?, project?, agent?, rid?, parallel?, preload?}
    -> длина сообщения + текстовые файлы проекта + промпт агента = верхняя оценка контекста -> база (Q6 / Q4 / двойные).
    rid — id адреса /a/<агент>/<rid>/v1: выбор запоминается для сессии (маршрут auto). preload — сразу начать загрузку."""
    j = await request.json()
    agent, msg = j.get("agent") or "cup", j.get("message") or ""
    proj = j.get("project")
    scan = await asyncio.to_thread(scan_project, proj) if proj and os.path.isdir(proj) else None
    msg_t = int(len(msg) / CFG["route"].get("chars_per_token", 3.3))
    need = OVERHEAD.get(agent, 5000) + msg_t + (scan["tokens"] if scan else 0)
    parallel = bool(j.get("parallel")) or parallel_now()
    model, why = choose_base(need, parallel)
    normal = model                    # база по оценке — для hint (после разовой фиксации сессия идёт на ней)
    # 02.10 (Алексей): фиксация модели, поставленная на запуск (ЦУП, «только на первый шаг» или навсегда), — грузим её сразу, а не базу
    pin = active_pin(None, f"{agent}:{j['rid']}") if j.get("rid") else None
    pin_note = None
    if pin and pin.get("model") in PROFILES:
        if need <= PROFILES[pin["model"]]["ctx"] - CFG.get("max_tokens_cap", 8192):
            model, why = pin["model"], "фиксация в ЦУП" + (" — только на первый шаг, дальше лестница" if pin.get("once") else "")
        else:
            pin_note = f"контекст ~{need // 1000}K не влезает в {pin['model']} (окно {PROFILES[pin['model']]['ctx'] // 1000}K) — грузится база: {why}"
    # 09.10 (живой прогон claude/TutorScope): «Продолжить» после «Провал» — предзагрузка брала базу (omni-q4), а первый же ход шёл на gen
    # по лестнице: лишняя загрузка/выгрузка. Сессия, которую продолжает этот адрес (ALIAS), помнит поднятую ступень — как Escalation.step
    # на новом ходе: память провала (floor) в пределах memory_s
    sess = ALIAS.get(f"{agent}:{j['rid']}") if j.get("rid") else None
    st = ESC.st.get(sess) if sess else None
    if st and not (pin and pin.get("model")) and st.get("floor") and st.get("base"):
        fr, fts = st["floor"]
        if fr and (ECFG.get("scope") == "session" or time.time() - fts <= ECFG.get("memory_s", 1800)):
            lad = ESC.ladder(st["base"], st.get("aware", False))
            m = lad[min(fr, len(lad) - 1)]["model"]
            ctx_now = LAST_EST.get(sess) or need      # продолжение — реальный размер последнего запроса, а не вся папка проекта
            if m in PROFILES and ctx_now <= PROFILES[m]["ctx"] - CFG.get("max_tokens_cap", 8192):
                model, why = m, f"продолжение: память провала — ступень {fr} ({m})"
    if j.get("rid"):
        HINTS[f"{agent}:{j['rid']}"] = {"model": normal, "ts": time.time(), "need": need}
    loading = await start_preload(model, owner=f"{agent}:{j['rid']}" if j.get("rid") else None) if j.get("preload") else False
    res = {"need_tokens": need, "message_tokens": msg_t, "agent_prompt_tokens": OVERHEAD.get(agent, 5000), "project": scan,
           "parallel": parallel, "model": model, "why": why, "preloading": loading, "pin_note": pin_note,
           "gen_reachable": need <= PROFILES["gen"]["ctx"] - CFG.get("max_tokens_cap", 8192)}
    publish("estimate", {k: res[k] for k in ("need_tokens", "model", "why")})
    return res


DOSSIER_SYSTEM = ("Ты готовишь ДОСЬЕ для старшего консультанта. Тебе дана переписка человека с агентом-программистом (локальные модели). "
                  "Консультант не видел сессию — ему нужно за минуту понять, что происходит. Пиши по-русски, СЖАТО (до 350 слов), без воды; "
                  "ничего не выдумывай — только то, что есть в переписке; чего не видно — так и напиши. Структура:\n"
                  "1. Цель — что человек хочет получить (1–2 предложения).\n"
                  "2. Что уже работает / сделано.\n"
                  "3. Что не получается и как проявляется — дословные ошибки, команды, файлы.\n"
                  "4. Что пробовали (агент и Диспетчер) и что не помогло.\n"
                  "5. Подозрения о причине — гипотезы, насколько подтверждены.\n"
                  "6. Непонятное — вопросы, на которые нужен ответ консультанта.\n"
                  "Файлы называй путями.")


async def make_dossier(t, tried):
    """02.10 (Алексей): выжимка сессии ЗАГРУЖЕННОЙ моделью — что не получилось, почему, подозрения, что пробовали. Идёт на вход монстру
    вместо механической справки. Нет подходящей загруженной модели / ошибка / долго → None (ЦУП даст краткую справку)."""
    cur = await running_model()
    model = cur if cur and PROFILES.get(cur, {}).get("agents", True) and cur != "monster" else "omni-q4"
    lines = C.render_transcript(t, 300)
    if len(lines) > 60000:
        lines = lines[:6000] + "\n…(середина переписки пропущена)…\n" + lines[-54000:]
    user = (f"Что пробовала лестница Диспетчера (ступени, застревания): {'; '.join(tried) if tried else 'нет данных'}.\n\n"
            f"ПЕРЕПИСКА:\n{lines}")
    t0 = time.monotonic()
    try:
        await GUARD.acquire(model, 120)
        try:
            r = await CLIENT.post(UP + "/v1/chat/completions", timeout=240,
                                  json={"model": model, "messages": [{"role": "system", "content": DOSSIER_SYSTEM}, {"role": "user", "content": user}],
                                        "max_tokens": 900, "temperature": 0.3, "stream": False, "chat_template_kwargs": {"enable_thinking": False}})
        finally:
            await GUARD.release(model)
        txt = (((r.json().get("choices") or [{}])[0].get("message") or {}).get("content") or "").strip() if r.status_code < 400 else ""
    except Exception:
        return None
    return {"text": txt, "model": model, "sec": round(time.monotonic() - t0, 1)} if txt else None


@app.post("/admin/consult")
async def admin_consult(request: Request):
    """вопрос ночному консультанту: {project, question?, session?}. Без question — собирается из сессии: последнее сообщение
    пользователя + что пробовали (ступени лестницы)."""
    j = await request.json()
    project = j.get("project")
    if not project or not os.path.isdir(project):
        return JSONResponse({"error": "project — существующая папка проекта (путь в WSL)"}, status_code=400)
    q, s, addrs = (j.get("question") or "").strip(), j.get("session"), j.get("addrs") or []
    # 01.10: переписка сессии прикладывается — консультант видит задачу, шаги агента и ошибки (кратко в вопросе, целиком — инструментом)
    t = find_transcript(s, addrs) if (s or addrs) and j.get("transcript", True) else None
    s = s or (t or {}).get("session")
    tried = (ESC.st.get(s) or {}).get("tried") if s else None
    ctx = C.brief(t, tried) if t else None
    if not q and s:
        rows = [r for r in JOURNAL.tail(1000) if r["session"] == s and r.get("user_preview")]
        q = (f"Задача пользователя: {rows[0]['user_preview'] if rows else '(нет в журнале)'}\n"
             f"Что пробовали агенты: {'; '.join(tried or []) or 'нет данных'}.") if not ctx else "Что не получается у агента и как это исправить?"
    if not q:
        return JSONResponse({"error": "нужен question или session"}, status_code=400)
    # 02.10: с досье (выжимка загруженной моделью) механическая справка не добавляется — досье её заменяет
    cid = CONS.add(s, project, q + (f"\n\n--- Контекст сессии агента ---\n{ctx}" if ctx and not j.get("dossier") else ""),
                   parent_step=STEP_OF.get(s) if s else None, addrs=addrs)
    if t:
        CONS.attach(cid, C.render_transcript(t))
    publish("consult", {"id": cid, "status": "queued"})
    return {"ok": True, "id": cid, "night": CONS.night, "transcript": bool(t)}


@app.post("/admin/consult/brief")
async def admin_consult_brief(request: Request):
    """черновик вопроса для ЦУП (человек правит перед отправкой): {session?, addrs?} -> {question, has_transcript}"""
    j = await request.json()
    t = find_transcript(j.get("session"), j.get("addrs") or [])
    s = j.get("session") or (t or {}).get("session")
    tried = (ESC.st.get(s) or {}).get("tried") if s else None
    d = await make_dossier(t, tried) if t and j.get("dossier", True) else None       # досье — загруженной моделью, до минуты
    return {"question": d["text"] if d else "Что не получается у агента и как это исправить?", "context": C.brief(t, tried) if t else None,
            "has_transcript": bool(t), "session": s, "dossier": bool(d), "dossier_model": d and d["model"], "dossier_s": d and d["sec"]}


@app.post("/admin/consult/skip")
async def admin_consult_skip(request: Request):
    """не отправлять ответ консультанта агенту (он остаётся в ЦУП и в F:\\Documents\\Agents_Utilities\\Monster)"""
    cid = int((await request.json()).get("id") or 0)
    c = CONS.get(cid)
    if not c or c.get("delivery") != "pending":
        return JSONResponse({"error": "нечего отменять: ответ уже доставлен или не ждёт доставки"}, status_code=400)
    CONS.set(cid, delivery="skipped"); publish("consult", {"id": cid, "delivery": "skipped"})
    return {"ok": True}


@app.post("/admin/consult/settings")
async def admin_consult_settings(request: Request):
    """окно консультанта: {start: HH:MM, end: HH:MM | done} (done — «до победного»)"""
    j = await request.json()
    try:
        CONS.set_window(j.get("start"), j.get("end"))
    except ValueError as e:
        return JSONResponse({"error": str(e)}, status_code=400)
    CONS_WAKE.set()
    return {"ok": True, "night": CONS.night, "settings": CONS.settings}


@app.post("/admin/consult/drain")
async def admin_consult_drain(request: Request):
    """«выполнить очередь сейчас»: {on: true|false} — без окна и без ожидания тишины, пока очередь не опустеет"""
    j = await request.json() if (await request.body()) else {}
    on = j.get("on", True)
    if on and not CONS.next_queued():
        return JSONResponse({"error": "очередь пуста"}, status_code=400)
    CONS.force = bool(on)
    if not on:
        CONS.draining = False
    CONS_WAKE.set(); publish("consult", {"drain": CONS.force})
    return {"ok": True, "force": CONS.force}


@app.post("/admin/consult/cancel")
async def admin_consult_cancel(request: Request):
    """убрать вопрос из очереди (запись остаётся со статусом cancelled)"""
    cid = int((await request.json()).get("id") or 0)
    if not CONS.cancel(cid):
        return JSONResponse({"error": "убрать можно только вопрос в очереди"}, status_code=400)
    publish("consult", {"id": cid, "status": "cancelled"})
    return {"ok": True}


@app.post("/admin/consult/stop")
async def admin_consult_stop(request: Request):
    """09.10 (тест на заглушке): идущую консультацию нечем было остановить — «Сейчас» с настоящим монстром держит видеокарту ~4 ч,
    агенты стоят в очереди. Остановить -> обратно в очередь с пометкой (дальше можно «Убрать»); монстр выгрузится по ttl или
    первым же запросом к другой модели"""
    t = CONS_TASK.get("task")
    cid = CONS.running
    if not cid or not t or t.done():
        return JSONResponse({"error": "сейчас консультация не идёт"}, status_code=400)
    CONS.force = CONS.draining = False      # иначе «выполнить очередь сейчас» тут же взял бы её снова
    t.cancel("остановлено человеком в ЦУП — вернулась в очередь")
    await asyncio.wait({t}, timeout=15)
    publish("consult", {"id": cid, "status": "queued", "drain": False})
    return {"ok": True, "id": cid, "status": (CONS.get(cid) or {}).get("status")}


@app.post("/admin/consult/edit")
async def admin_consult_edit(request: Request):
    j = await request.json()
    if not CONS.edit(int(j.get("id") or 0), j.get("question")):
        return JSONResponse({"error": "править можно только вопрос в очереди"}, status_code=400)
    return {"ok": True}


@app.get("/admin/consults")
async def admin_consults(n: int = 50):
    return {"running": CONS.running, "items": CONS.list(n), "night": CONS.night, "settings": CONS.settings,
            "in_night": CONS.in_night(), "force": CONS.force, "draining": CONS.draining,
            "manual_invocation": bool(POL.get("manual"))}


@app.get("/admin/consult/{cid}")
async def admin_consult_get(cid: int):
    c = CONS.get(cid)
    if not c:
        return JSONResponse({"error": "нет такой"}, status_code=404)
    c["text"] = open(c["report"], encoding="utf-8").read() if c.get("report") and os.path.exists(c["report"]) else None
    sid = STEPS.by_consult(cid)                      # строка в таблице шагов — для оценки отчёта человеком
    c["step"] = STEPS.get(sid) if sid else None
    return c


@app.post("/admin/consult/run")
async def admin_consult_run(request: Request):
    """запустить сейчас, не дожидаясь ночи (по кнопке в ЦУП): {id?} — конкретный или первый в очереди"""
    j = await request.json() if (await request.body()) else {}
    if CONS.running:
        return JSONResponse({"error": f"уже идёт консультация {CONS.running}"}, status_code=409)
    cid = j.get("id") or CONS.next_queued()
    if not cid:
        return JSONResponse({"error": "очередь пуста"}, status_code=400)
    # кнопка «Сейчас» — человек так решил, запросы агентов её не прерывают; as_night — только для тестов (как ночной запуск)
    task = start_consult(cid, manual=not j.get("as_night"))
    if j.get("wait"):           # для тестов
        await asyncio.wait({task})
    return {"ok": True, "id": cid}


@app.get("/admin/recent")
async def admin_recent(session: str = "", n: int = 40):
    """сводки последних запросов (кольцо 40): сессия, ход, инструменты, max_tokens, начало system, последнее сообщение"""
    return [r for r in list(RECENT)[-n:] if not session or session in (r.get("session") or "")]


@app.post("/admin/alias")
async def admin_alias(request: Request):
    """{addr: "агент:новый rid", session: "агент:…"} — новый запуск («Продолжить») продолжает эту сессию Диспетчера"""
    j = await request.json()
    a, s = str(j.get("addr") or ""), str(j.get("session") or "")
    if not re.fullmatch(r"[\w\-]+:[\w\-]+", a) or ":" not in s:
        return JSONResponse({"error": "нужны addr и session"}, status_code=400)
    ALIAS[a] = s
    save_state()
    return {"ok": True, "addr": a, "session": s}


def history_session(agent, rid):
    if agent not in ("opencode", "hermes", "kimi", "prime", "claude") or not re.fullmatch(r"[A-Za-z0-9_-]{1,80}", rid):
        return None
    addr = f"{agent}:{rid}"
    return ALIAS.get(addr) or next((s for s, a in reversed(list(ADDR.items())) if a == addr), addr)


@app.get("/admin/history/search")
async def admin_history_search(agent: str, rid: str, query: str = "", limit: int = 8, before: int | None = None):
    session = history_session(agent, rid)
    if not session:
        return JSONResponse({"error": "invalid agent or launch id"}, status_code=400)
    return {"matches": await asyncio.to_thread(HISTORY.search, session, query[:500], limit, before)}


@app.get("/admin/history/read")
async def admin_history_read(agent: str, rid: str, message: str, offset: int = 0):
    session = history_session(agent, rid)
    data = await asyncio.to_thread(HISTORY.read, session, message, offset) if session else None
    return data or JSONResponse({"error": "archived message not found in this session"}, status_code=404)


@app.get("/admin/transcript")
async def admin_transcript(session: str = "", addr: str = ""):
    """переписка сессии, какой её видела модель (последний запрос): по ключу сессии или по адресу запуска «агент:id»
    (addr можно через запятую — цепочка «Продолжить»)"""
    t = find_transcript(session, [a for a in addr.split(",") if a])
    return t or JSONResponse({"error": "транскрипта нет"}, status_code=404)


def find_transcript(session=None, addrs=()):
    """самый свежий транскрипт: по сессии, по адресам запуска или по сессии, которой принадлежал адрес (ADDR)"""
    addrs = set(addrs or ())
    sessions = {session} | {s for s, a in ADDR.items() if a in addrs}
    files = []
    if os.path.isdir(TRANS_DIR):
        for fn in os.listdir(TRANS_DIR):
            try:
                t = json.load(open(os.path.join(TRANS_DIR, fn)))
            except Exception:
                continue
            if t.get("session") in sessions - {None, ""} or t.get("addr") in addrs:
                files.append(t)
    return max(files, key=lambda t: t.get("ts", 0)) if files else None


@app.post("/admin/unload")
async def admin_unload():
    await unload_all(); publish("unload", {})
    return {"ok": True}


@app.get("/admin/events")
async def admin_events():
    """поток событий для ЦУП (SSE): запросы, оценки, фиксации, консультации"""
    q: asyncio.Queue = asyncio.Queue(maxsize=500)
    LISTENERS.add(q)

    async def gen():
        try:
            yield b": FUJION events\n\n"
            while True:
                try:
                    ev = await asyncio.wait_for(q.get(), timeout=15)
                    yield ("data: " + json.dumps(ev, ensure_ascii=False) + "\n\n").encode()
                except asyncio.TimeoutError:
                    yield b": keep-alive\n\n"
        finally:
            LISTENERS.discard(q)
    return StreamingResponse(gen(), media_type="text/event-stream", headers={"Cache-Control": "no-cache"})


# ---------------------------------------------------------------- всё остальное
@app.api_route("/{full:path}", methods=["GET", "POST", "PUT", "DELETE"])
async def proxy(full: str, request: Request):
    client, agent, sid, up_path = parse_path("/" + full)
    q = ("?" + request.url.query) if request.url.query else ""
    raw = await request.body()
    hdrs = {k: v for k, v in request.headers.items() if k.lower() not in ("host", "content-length", "connection", "accept-encoding")}

    # список моделей: агентам и ручному — без free-*, offline — только free-*
    if request.method == "GET" and up_path.rstrip("/") == "/v1/models":
        r = await CLIENT.get(UP + "/v1/models", headers=hdrs)
        j = r.json()
        keep = (lambda m: PROFILES.get(m, {}).get("uncensored", False)) if client == "offline" else (lambda m: PROFILES.get(m, {}).get("agents", True))
        j["data"] = [m for m in j.get("data", []) if keep(m.get("id"))]
        return JSONResponse(j)

    if not (request.method == "POST" and up_path.split("?")[0].endswith(LLM_PATHS)):
        r = await CLIENT.request(request.method, UP + up_path + q, content=raw or None, headers=hdrs)   # прозрачно (/running, /health…)
        return Response(r.content, status_code=r.status_code, headers={k: v for k, v in r.headers.items() if k.lower() in ("content-type",)})

    try:
        body = json.loads(raw) if raw else {}
    except json.JSONDecodeError:
        return JSONResponse({"error": {"message": "тело запроса — не JSON"}}, status_code=400)
    anthropic = up_path.split("?")[0].endswith("/messages")
    original_body = json.loads(json.dumps(body))
    if client == 'offline':
        # The offline boundary is enforced even for callers bypassing CUP.
        allowed = {'list_dir', 'read_file', 'grep', 'search', 'search_history', 'read_history', 'history_search', 'history_read'}
        names = {t.get('name') or (t.get('function') or {}).get('name') for t in body.get('tools') or []}
        if names - allowed:
            return JSONResponse({'error': {'message': 'Offline models cannot receive network, shell or write tools', 'type': 'forbidden'}}, status_code=403)
    body = compat(body, up_path)
    img_note = None
    if client == "agent" and agent != "cup" and body.get("tools") and CFG["route"].get("trim_images", True):
        body, img_note = trim_images(body, SESS.adapter(agent).get("continue_markers", []), int(CFG["route"].get("max_images", 6)))
    rep_info = None
    if client == "agent" and agent != "cup" and body.get("tools") and CFG["route"].get("collapse_repeats", True):
        # 12.11 (правки 05.11, пп. 1.6–1.7): одинаковые подряд вызовы+результаты сворачиваются, длинная серия — подсказка агенту и лампа «петля»
        body, rep_info = LP.process(body, SESS.adapter(agent).get("continue_markers", []), int(CFG["route"].get("loop_n", LP.LOOP_N)))
        if rep_info["collapsed"] or rep_info["loop"]:
            img_note = "; ".join(x for x in (img_note, f"повторов свёрнуто: {rep_info['collapsed']}" if rep_info["collapsed"] else None,
                                             f"ПЕТЛЯ: {rep_info['loop']['tool']} ×{rep_info['loop']['n']}" if rep_info["loop"] else None) if x)
    est = est_tokens(body)
    u = last_user(body, SESS.adapter(agent).get("continue_markers", []))
    rec = dict(ts=time.time(), client=client, agent=agent, sid=sid, path=up_path, model_req=body.get("model"), stream=int(bool(body.get("stream"))),
               n_msgs=len(body.get("messages") or []), n_tools=len(body.get("tools") or []), est_tokens=est, keepalives=0,
               user_hash=hashlib.sha256(u.encode()).hexdigest()[:16], user_preview=u[:500], note=img_note)
    # 07.10: «Продолжить» у агента без своего заголовка сессии (hermes и др.) — новый адрес /a/<агент>/<новый id>; ЦУП сообщает
    # /admin/alias, что это та же сессия — иначе для Диспетчера новая: шаги снова с первого, лестница и память провала сброшены
    sid_key = ALIAS.get(f"{agent}:{sid}", "").split(":", 1)[-1] if sid and f"{agent}:{sid}" in ALIAS else sid
    rec.update(SESS.classify(body, dict(request.headers), client, agent, sid_key))
    if client == "agent" and agent != "cup":
        # Archive before shaping, loop collapse, overflow rejection or summary replacement.
        try:
            rec["_history_id"] = await asyncio.to_thread(HISTORY.capture, rec["session"], original_body, "compaction" if rec.get("service") == "compaction" else
                                                        ("service" if rec.get("service") else "request"))
        except Exception as exc:
            if rec.get("service") == "compaction":
                return JSONResponse({"error": {"message": f"History archive unavailable; compaction cancelled: {type(exc).__name__}", "type": "unavailable"}}, status_code=503)
            rec["note"] = "; ".join(x for x in (rec.get("note"), "history archive unavailable") if x)
    if client == "agent" and rec.get("service") == "compaction":
        try:
            previous = await asyncio.to_thread(HISTORY.latest, rec["session"])
            rec["_handoff_previous"] = previous
            compaction_source = json.loads(json.dumps(body))
            compaction_key = (rec["session"], hashlib.sha256(raw).hexdigest())
            compaction_budget = COMPACTION_BUDGETS.get(compaction_key, PROFILES["omni-q4"]["ctx"] - max(CFG["max_tokens_cap"], CFG["max_tokens_cap_think"]) - 2048)
            body, trimmed = CP.prepare(body, previous, SESS.adapter(agent).get("continue_markers", []),
                                       compaction_budget, est_tokens, anthropic)
        except ValueError as exc:
            return JSONResponse({"error": {"message": str(exc), "type": "invalid_request_error"}}, status_code=413)
        est = est_tokens(body)
        rec.update(est_tokens=est, note="; ".join(x for x in (rec.get("note"), "сжатие: исходная история сохранена" + (", старый вывод сокращён" if trimmed else "")) if x))
    if rep_info is not None and not rec.get("service"):
        LP.register(rec.get("session"), rep_info)
    if client == "agent" and agent != "cup" and not rec.get("service"):
        est = shaped_est(body, agent, rec.get("session"), est)      # 07.10: что модель реально увидит в форме этой ступени
        rec["est_tokens"] = est
    try:      # 07.10: сводка последних запросов для разборов (/admin/recent) — что за запросы шлёт агент, не только последний транскрипт
        lm = (body.get("messages") or [{}])[-1]
        RECENT.append({"ts": rec["ts"], "session": rec.get("session"), "turn": rec.get("turn"), "turn_new": rec.get("turn_new"), "service": rec.get("service"),
                       "n_tools": rec["n_tools"], "max_tokens": body.get("max_tokens"), "n_msgs": rec["n_msgs"], "stream": rec["stream"],
                       "system": sys_text(body)[:200], "last_role": lm.get("role"), "last": json.dumps(lm.get("content"), ensure_ascii=False)[:400],
                       "human": u[:200], "headers": {k: v for k, v in request.headers.items() if k.lower().startswith(("x-", "anthropic-"))}})
    except Exception:
        pass
    try:
        model, rule = await route(body.get("model"), est, client, rec.get("service"), rec.get("session"))
    except Blocked as e:
        rec.update(status=403, note=str(e), sec=0); JOURNAL.write(rec)
        return JSONResponse({"error": {"message": f"FUJION: {e}", "type": "forbidden"}}, status_code=403)
    except Refuse as e:
        rec.update(status=200, note=str(e), sec=0, rule="отказ"); JOURNAL.write(rec)
        return JSONResponse(stop_reply(str(e), anthropic, body.get("model")))
    except Overflow as e:
        rec.update(status=400, note=f"переполнение {e} — агенту стандартная ошибка, сжимает сам", sec=0, rule="переполнение"); JOURNAL.write(rec)
        return overflow_reply(anthropic, e.need, e.limit)
    # ---- ответ «СТОП» (не 503 — агенты повторяют в цикле; ТЗ §10)
    def stop(text, note):
        if rec.get("service"):
            # 08.10: служебному запросу агента СТОП — ошибкой, а не ответом модели: hermes сделал «СТОП: уступил Windows…» названием
            # сессии, а запрос СЖАТИЯ заменил бы этим текстом всю историю. Ошибка — агент оставит своё / повторит позже
            rec.update(status=503, note=note, sec=0, model=model, rule=rule); JOURNAL.write(rec)
            return JSONResponse({"error": {"message": text, "type": "unavailable"}}, status_code=503)
        rec.update(status=200, note=note, sec=0, model=model, rule=rule); JOURNAL.write(rec)
        if body.get("stream"):
            return StreamingResponse(iter([E.sse_stop(text, anthropic, model)]), media_type="text/event-stream")
        return JSONResponse(stop_reply(text, anthropic, model))

    rec["policy"] = POL["name"]
    if client == "agent" and agent != "cup" and not rec.get("service"):
        LAST_AGENT[0] = SEEN[rec["session"]] = time.time()
        LAST_EST[rec["session"]] = est
        rec["_live"] = id(rec)
        LIVE[rec["session"]] = {"rq": id(rec), "since": time.time(), "model": None, "phase": "очередь", "est": est}
    if client == "agent" and sid:
        ADDR[rec["session"]] = f"{agent}:{sid}"
    # ---- выбор estimate до загрузки (ЦУП / cup agent) — для auto, пока контекст сессии не перерос его
    hint = HINTS.get(f"{agent}:{sid}") if sid else None
    if hint and (not body.get("model") or body.get("model") == "auto") and not rec.get("service"):
        m = ESC.fit(hint["model"], est) or hint["model"]
        model, rule = m, f"оценка до загрузки: {hint['model']}" + (f" → вбок {m}" if m != hint["model"] else "")
    console = client == "agent" and agent == "cup"          # консоль ЦУП: /a/cup/<id>/v1 — без инструментов, эскалация по кнопкам
    agent_turn = client == "agent" and not rec.get("service") and (bool(body.get("tools")) or console)
    aware = SH.supported(agent) and bool(body.get("tools"))  # форму этого агента Диспетчер умеет менять (core ↔ полный)
    # ---- политика: модель закреплена за ходом-задачей (только для auto — заданную клиентом модель не трогаем)
    if POL["route_scope"] == "turn" and agent_turn and (not body.get("model") or body.get("model") == "auto"):
        key = (rec.get("session"), rec.get("turn"))
        if key in PIN and PIN[key] != model:
            model, rule = PIN[key], f"закреплена за ходом ({PIN[key]})"
        PIN.setdefault(key, model)
    # ---- B5: эскалация — escalate всегда в списке, сигналы застревания, лестница (passive — только журнал)
    # режим «вручную» (ЦУП → Управление, только агенты): лестница остаётся (ступень выбирает человек), автоподъёма и escalate нет
    manual = SETTINGS["mode"] == "manual" and agent_turn and not console
    rec["mode"] = SETTINGS["mode"] if agent_turn and not console else None
    ladder_on = agent_turn and POL["escalation"] and not POL["passive"]
    esc_on = ladder_on and not manual
    done_on = agent_turn and not console and POL["done_check"] != "off" and not POL["passive"]
    # 07.10: подагент (opencode task — отдельная сессия с parent) живёт в шаге родителя: фиксация родителя действует и на него,
    # а «тот же ли это шаг» считается по ходу РОДИТЕЛЯ (у подагента свой счёт ходов — разовая фиксация снималась/начиналась не вовремя)
    pkey = f"{agent}:{rec['parent']}" if rec.get("parent") else None
    p_sess = pkey if pkey and pkey != rec.get("session") and pkey in SESS.s else None
    eff_sess = p_sess or rec.get("session")
    eff_turn = SESS.s[p_sess]["turn"] if p_sess else rec.get("turn")
    pin = active_pin(rec.get("session"), f"{agent}:{sid}" if sid else None, p_sess) if agent_turn else None
    if pin and pin.get("once"):
        # 02.10: фиксация «на один шаг» — привязывается к ходу, чей запрос пришёл первым, и снимается, когда начался следующий ход
        if "turn" not in pin and pin.get("after_turn") is not None and eff_turn == pin["after_turn"]:
            # текущий ход доигрывается на прежней фиксации (под тем же ключом) или на той, что под ней (адрес, глобальная), или на лестнице
            below = [PINS.get(k) for k in (rec.get("session"), p_sess, f"{agent}:{sid}" if sid else None, "global") if k and k != pin.get("scope")]
            pin = pin.get("prev") or next((x for x in below if x and not x.get("once")), None)
        elif "turn" not in pin:
            pin["turn"], pin["sess"] = eff_turn, eff_sess
            st0 = ESC.st.get(eff_sess)                # снимок лестницы (ступень, что пробовали, база, форма) — вернём после шага
            pin["esc"] = json.loads(json.dumps(st0, default=list)) if st0 else None
            save_pins()
        elif pin["turn"] != eff_turn and (pin.get("sess") in (None, eff_sess)):
            end_once(pin.get("scope"), pin)
            pin = active_pin(rec.get("session"), f"{agent}:{sid}" if sid else None, p_sess)
    if POL.get("manual") and agent_turn and not console:
        choice = TURN_CHOICES.get(eff_sess)
        if choice and choice["turn"] == eff_turn:
            pin = choice["pin"]
        else:
            TURN_CHOICES[eff_sess] = {"turn": eff_turn, "pin": json.loads(json.dumps(pin))}
            save_state()
    if pin:
        esc_on = ladder_on = False                           # фиксация в ЦУП выключает лестницу этой сессии
    esc_tool = False
    if esc_on and ESC.tool_enabled() and body.get("tools") and not console:    # чату ЦУП escalate не нужен (эскалация — кнопками)
        E.inject_tool(body, anthropic); esc_tool = True
    # ---- 02.10: ответ консультанта возвращается агенту — со следующего хода человека, заметкой в системный промпт на весь ход
    # (в транскрипт сессии заметка попадает вместе с запросом; ЦУП показывает «доставлено в шаг N»)
    consult_note, note_done = None, [False]
    if agent_turn and not console and not rec.get("service") and rec.get("session"):
        dl = DELIVER.get(rec["session"])
        if dl and dl["turn"] != rec.get("turn"):
            DELIVER.pop(rec["session"], None); dl = None
        if not dl and rec.get("turn_new"):
            pend = CONS.pending_for(rec["session"], f"{agent}:{sid}" if sid else None)
            if pend:
                dl = DELIVER[rec["session"]] = {"cid": pend, "turn": rec.get("turn")}
                CONS.set(pend, delivery="delivered", delivered_ts=time.time())
                publish("consult", {"id": pend, "delivery": "delivered"})
        if dl:       # заметка добавляется в build() — ПОСЛЕ смены формы агента (она подменяет системный промпт)
            consult_note = C.delivery_note(CONS.get(dl["cid"]))
    raw_body = body                                          # после escalate, до ступени и формы агента

    def build(spec, rung, tried):
        """тело запроса для ступени: форма агента (core/полный) + модель/рассуждение + заметка «что пробовали»"""
        b = raw_body
        if spec.get("agent") and aware:
            b = SH.shape(b, agent, anthropic, spec["agent"], keep=(E.ESC_NAME,))
        if rung > 0:
            b = E.apply_spec(b, spec, ECFG.get("think_params"), tried)
            # заметка модели — только о настоящих неудачах (застревание, escalate, «плохо» человека); оценки шага, типы,
            # сложность и выбор ступени человеком модели не видит (01.10 вечер)
            if tried:
                b = E.add_note(b, anthropic, f"[FUJION] Предыдущая попытка не удалась ({'; '.join(tried)}). Подойди к задаче иначе.")
        elif spec.get("model") and spec["model"] != b.get("model"):    # ступень 0, переход вбок по контексту
            b = dict(b, model=spec["model"])
        if consult_note:
            b = E.add_note(b, anthropic, consult_note); note_done[0] = True
        return b

    # ---- ручная фиксация (ЦУП, §14): модель / рассуждение / форма агента — лестница для этой сессии выключена
    if pin:
        spec = {"model": pin.get("model") or ((SETTINGS.get("defaults") or {}).get("model") if POL.get("manual") else None) or model,
                "think": bool(pin.get("think")), "agent": pin.get("agent")}
        chat_think = (raw_body.get("chat_template_kwargs") or {}).get("enable_thinking") if console else None
        if isinstance(chat_think, bool):
            spec["think"] = chat_think
        # tried=[]: раньше сюда шло ["фиксация в ЦУП"], и модели в системный промпт попадала заметка «Предыдущая попытка не удалась
        # (фиксация в ЦУП). Подойди к задаче иначе» — выбор человека не неудача
        body = build(spec, 1 if (pin.get("model") or pin.get("think") or isinstance(chat_think, bool)) else 0, [])
        if pin.get("skills"):                       # skills, включённые человеком: текст — в системный промпт (dispatcher/skills.py)
            sk = SK.text(pin["skills"])
            if sk:
                body = E.add_note(body, anthropic, sk)
        model = spec["model"]
        rule = f"по умолчанию ({model})" if pin.get("scope") == "default" else f"фиксация в ЦУП ({pin['scope']})"
        rec["form"] = pin.get("agent") if aware else None
        rec.update(rung=None, esc_why="фиксация")
    if ladder_on:
        why = None
        ESC.state(rec["session"])["aware"] = aware
        if not rec.get("retry"):
            _, why = ESC.step(rec["session"], rec["turn"], rec["turn_new"], model, rec.get("tool_errors", 0), rec.get("delta_tools", 0),
                              E.last_call_hash(body), manual=manual)
        st = ESC.state(rec["session"])
        r0, nt0, fl0 = st["rung"], len(st["tried"]), st["floor"]
        spec, _n = ESC.rung_spec(rec["session"], est)
        rec.update(rung=st["rung"], esc_why=why)
        if spec and spec.get("lateral"):
            rule += f" · вбок {spec['lateral']}"
        if spec is None and any("не вмещает" in t for t in st["tried"][nt0:]) and not console:
            # все оставшиеся ступени не вмещают контекст — это не провал модели, а длинная история: ступень не трогаем,
            # агенту — стандартное переполнение, он сожмёт историю сам (01.10 вечер)
            st.update(rung=r0, floor=fl0); del st["tried"][nt0:]
            lad = ESC.ladder(st["base"], st.get("aware", False))
            lim = max((PROFILES.get(x["model"], {}).get("ctx", 0) for x in lad[r0:]), default=0) - CFG.get("max_tokens_cap", 8192)
            rec.update(status=400, note=f"переполнение ~{est // 1000}K > {lim // 1000}K — агент сжимает сам", sec=0, rung=r0, model=model, rule=rule)
            JOURNAL.write(rec)
            return overflow_reply(anthropic, est, max(lim, 1))
        if spec is None:
            return stop("СТОП: задача не поддаётся ни одной ступени (модели, рассуждение и полный агент перепробованы). Нужна помощь человека; "
                        f"можно отправить вопрос ночному консультанту в ЦУП. Что было: {'; '.join(st['tried'])}.", "вершина лестницы")
        body = build(spec, st["rung"], st["tried"])
        model = spec["model"]
        rec["form"] = spec.get("agent") if aware else None
        if st["rung"] > 0:
            rule += f" · эскалация: ступень {st['rung']}" + (f" ({spec['agent']})" if spec.get("agent") and aware else "")
    if consult_note and not note_done[0]:                    # путь без build() (нет лестницы и фиксации)
        body = E.add_note(body, anthropic, consult_note)
    if client == "agent" and agent != "cup" and not rec.get("service"):
        handoff = await asyncio.to_thread(HISTORY.handoff, rec["session"])
        if handoff:
            body = CP.continuation(body, u, handoff, anthropic)
            rec["_handoff_generation"] = handoff["generation"]
            est = est_tokens(body)
            rec["est_tokens"] = est
    orig = body
    # Use the default vision profile when the selected model cannot accept images.
    if agent_turn and not console and (not pin or pin.get("scope") == "default") and not PROFILES.get(model, {}).get("vision") and needs_vision(body):
        model, rule = "gen", rule + " · картинки в запросе → gen"
    set_profile_reasoning(body, model)
    # ---- переполнение: модель запроса не вмещает историю — агенту стандартная ошибка (сжимает сам), а не обрезка и не «СТОП»
    lim = PROFILES.get(model, {}).get("ctx", 0) - CFG.get("max_tokens_cap", 8192)
    if client == "agent" and not console and not rec.get("service") and lim > 0 and est > lim:
        rec.update(status=400, note=f"переполнение ~{est // 1000}K > {model} {lim // 1000}K — агент сжимает сам", sec=0, model=model, rule=rule)
        JOURNAL.write(rec)
        return overflow_reply(anthropic, est, lim)

    # ---- шаг агента (01.10): новый ход человека = новый шаг. 02.10: открывается ДО ожидания/загрузки модели (раньше строка шага
    # появлялась в ЦУП через 10–55 с — после загрузки gen/Q4 — и без события);  перед работой текущая модель оценивает задачу (типы, сложность, оси)
    pre = None
    if agent_turn and not console and not rec.get("service"):
        s_ = rec.get("session")
        running = await running_model()
        rec["think"] = int((body.get("chat_template_kwargs") or {}).get("enable_thinking") is True)
        # новый шаг = сменился ход сессии (а не флаг «первый запрос хода»): первый запрос хода мог уйти в «переполнение»,
        # агент сжал историю и повторил — это всё тот же новый шаг (01.10 вечер: шаг потерялся после сжатия opencode)
        # 03.10: подагент (opencode task) — отдельная сессия с x-parent-session-id. Её первый «ход» — это задание от модели, а не человека:
        # свой шаг не открывается (раньше появлялся «шаг 2» с чужим промптом и лишней оценкой задачи), запросы и токены идут в шаг родителя
        pkey = f"{agent}:{rec['parent']}" if rec.get("parent") else None
        child = bool(pkey and pkey != s_ and pkey in STEP_OF)
        if child:
            STEP_OF[s_] = STEP_OF[pkey]
        cur_step = STEPS.get(STEP_OF[s_]) if s_ in STEP_OF else None
        if not child and (cur_step is None or (cur_step.get("turn") != rec.get("turn") and not rec.get("retry"))):
            info = dict(addr=f"{agent}:{sid}" if sid else None, mode=SETTINGS["mode"], perms=SETTINGS["perms"], policy=POL["name"],
                        pinned=int(bool(pin)), pin_scope=(pin or {}).get("scope"), pin_model=(pin or {}).get("model"),
                        pin_think=int(bool((pin or {}).get("think"))) if pin else None, pin_form=(pin or {}).get("agent"),
                        model_start=model, think_start=rec["think"], form_start=rec.get("form"), rung_start=rec.get("rung"),
                        rung_label_start=rung_label(s_, rec.get("rung")) if rec.get("rung") is not None else ("фиксация" if pin else None),
                        route_why=rule[:300], user_chars=len(u))
            cwd = SH.find_cwd(sys_text(body))
            if cwd and os.path.isdir(cwd):
                info["project"] = cwd
            STEP_OF[s_] = STEPS.open(rec, info)
            publish("step", {"id": STEP_OF[s_], "open": True, "session": s_})     # ЦУП видит шаг сразу, не после загрузки модели
            # оценивает уже загруженная модель (ничего не перезагружаем ради оценки; до переключения — без «туда-обратно»);
            # не загружено ничего подходящего (пусто, монстр, без цензуры) — модель шага: её всё равно грузить
            rp = PROFILES.get(running or "", {})
            tri_m = running if running and rp.get("agents", True) and not rp.get("uncensored") and not rp.get("night") else model
            # 07.10 (живой прогон): модель занята чужим запросом (однослотовая omni-q6, opencode читает 70K) — оценка ждала очереди
            # 120 с, падала по таймауту, а запрос claude всё это время стоял. Теперь — в фоне, запрос агента не ждёт
            busy = sum(GUARD.active.values()) > 0 and PROFILES.get(tri_m, {}).get("slots", 1) == 1
            # Служебная оценка уступает слот ответу агента с обязательным рассуждением.
            allow_self = not any(PROFILES.get(name, {}).get("thinking_effort") for name in (model, tri_m))
            background = busy or not allow_self
            task = asyncio.create_task(step_prelude(STEP_OF[s_], tri_m, u, prev_user(body, SESS.adapter(agent).get("continue_markers", [])),
                                                    info.get("project"), background=background, allow_self=allow_self))
            pre = None if background else task
        rec["step_id"] = STEP_OF.get(s_)
        if s_ in DELIVER and rec["step_id"]:
            CONS.set(DELIVER[s_]["cid"], delivered_step=rec["step_id"])
    # ---- B4: страховка — авария, приоритет Windows, «влезет ли», очередь
    age = GUARD.relief()
    if age is not None:
        return stop("СТОП: аварийная разгрузка — сторож Windows сообщил о перегреве или просадке питания. Продолжим позже.", f"relief {age:.0f} с назад")
    if GUARD.yielding and POL["guard"]:
        return stop("СТОП: уступил Windows — ей нужна память. Продолжим, когда освободится.", f"уступил Windows: свободно {GUARD.mem.get('win_free_gb')} ГБ")
    running = await running_model()
    pinned_pair = (pin or {}).get("model") == model and model in SIBLING and PROFILES[model].get("slots", 1) > 1
    wait_for_pair = pinned_pair
    # An explicit two-slot selection takes precedence over automatic sibling reuse.
    if (client == "agent" and not rec.get("service") and rec.get("model_req") in (None, "", "auto")
            and SETTINGS.get("pair_x2", True) and not pinned_pair
            and (not (pin and pin.get("model")) or (POL.get("manual") and model in SIBLING))):
        warm = running or await running_model("starting")
        model, why2 = sibling_choice(model, warm, est, rec.get("session"))
        if why2:
            rule += " · " + why2
        wait_for_pair = model == SIBLING.get(warm) and PROFILES[model].get("slots", 1) > 1
        # чат ЦУП — кнопки человека; грузящаяся модель — тоже «загружена» (иначе в момент загрузки проверка пропускалась и модели чередовались)
        # ручной режим: выбор человека не подменяется «не выгоняю чужую модель» — спор за видеокарту решает очередь (дождаться и сменить)
        m3, why3 = (no_evict_choice(model, warm, est, rec.get("session"))
                    if agent != "cup" and not POL.get("manual") else (model, None))
        if why3:
            model, rule = m3, rule + " · " + why3
            body["chat_template_kwargs"] = dict(body.get("chat_template_kwargs") or {}, enable_thinking=True)
    if client == "agent" and agent == "cup" and rec.get("model_req") in (None, "", "auto") and not (pin and pin.get("model")):
        m4, why4 = chat_keep_choice(model, running or await running_model("starting"), est, rec.get("session"))
        if why4:
            model, rule = m4, rule + " · " + why4
    if rec.get("session"):
        LAST_MODEL[rec["session"]] = model
    if model != running and POL["guard"]:
        ok, free = GUARD.fits(model, running)
        if not ok:
            # 09.10 (живой прогон kimi + claude): VRAM виден с утра (до этого проверка молча пропускалась) — и в момент смены
            # omni-q4 → omni-q4x2 наша же выгружаемая модель («stopping») считалась ЧУЖОЙ: kimi получил «не влезает, держит Windows».
            # Ждём, пока llama-swap закончит смену (до 30 с), и меряем заново
            await swap_settled(30)
            await asyncio.to_thread(GUARD.refresh_vram)
            running = await running_model()
            ok, free = GUARD.fits(model, running or await running_model("starting"))
        fallback = (_gcfg.get("vram_fallback") or {}).get(model)
        if not ok and fallback in PROFILES and GUARD.fits(fallback, running)[0]:
            model, rule = fallback, rule + f" → {fallback}: свободно {free} МиБ"
        elif not ok:
            return stop(f"СТОП: модель {model} не влезает в видеопамять (свободно {free} МиБ) — её занимают не наши модели (игра, браузер, "
                        "ComfyUI?). Попробуй позже.", f"не влезает: свободно {free} МиБ")
    if rec.get("_live") and LIVE.get(rec["session"], {}).get("rq") == rec["_live"] and GUARD.current not in (None, model) and sum(GUARD.active.values()):
        # 07.10: в карточке ЦУП видно, ЧЕГО ждёт запрос: «omni-q4 — очередь: занята omni-q4x2»
        LIVE[rec["session"]].update(model=model, phase=f"очередь: {queue_busy_by()}", why=rule[-160:])
    if not await upstream_ready(_gcfg.get("upstream_wait_s", 60)):
        return stop("СТОП: модели недоступны — llama-swap не отвечает минуту. Проверь стек (ЦУП → Состояние).", "llama-swap не отвечает")
    if CONS.running and model != (CFG.get("consult") or {}).get("model", "monster"):
        # 08.10: монстр не держит видеокарту, когда пришёл человек (агент, чат): иначе утром запрос стоял 600 с и падал, а ночной ответ
        # (0.15 ток/с) шёл до обеда. Консультация — обратно в очередь; запущенную кнопкой «Сейчас» не трогаем — так решил человек
        if preempt_consult(f"прервано: запрос {agent or client} к {model} — вернётся в очередь"):
            rule += " · ночная консультация прервана (вернётся в очередь)"
    async def take(want):
        alt = SIBLING.get(want)
        # переход на двойную ради параллельности — НЕ подменяем на занятую одинарную (иначе переход не случался никогда: два агента
        # чередовались на одинарной, и каждый запрос видел её занятой); ждём, пока одинарная освободится, и переключаем
        if (client == "agent" and agent != "cup" and rec.get("model_req") in (None, "", "auto") and alt
                and SETTINGS.get("pair_x2", True) and (not (pin and pin.get("model")) or POL.get("manual"))
                and not wait_for_pair and PROFILES.get(alt, {}).get("ctx", 0) - CFG.get("max_tokens_cap", 8192) >= est):
            return await GUARD.acquire_any([want, alt], _gcfg.get("queue_timeout_s", 600))      # 07.10: брат, занятый другими, — без перезагрузки
        await GUARD.acquire(want, _gcfg.get("queue_timeout_s", 600))
        return want

    def took(got):
        """модель досталась (возможно, брат) — запись и карточка ЦУП"""
        nonlocal model, rule
        if got != model:
            model, rule = got, rule + f" · пока ждал очередь, загрузили брата {got} — на нём"
        body["model"] = model
        if rec.get("session"):
            LAST_MODEL[rec["session"]] = model
        if rec.get("_live") and LIVE.get(rec["session"], {}).get("rq") == rec["_live"]:
            LIVE[rec["session"]].update(model=model, phase="оценка задачи" if pre else "запрос")

    # 09.10 (тест на заглушке монстра): пока запрос ждал очередь (консультация «Сейчас» — часами), клиенту не уходило ни байта:
    # у kimi (undici) предел ожидания заголовков 300 с — обрыв и переспрос. Поток: если очередь не наша сразу, ждём её ВНУТРИ
    # ответа (заголовки ушли, keep-alive идут); целый ответ (не поток) — как раньше
    acq = asyncio.create_task(take(model))
    acq_wait = None
    if not body.get("stream") or (await asyncio.wait({acq}, timeout=0.3))[0]:
        try:
            acquired = await acq if body.get("stream") else await CP.while_connected(request.receive, lambda: acq)
            if acquired is None:
                rec.update(status=499, note="клиент закрыл запрос в очереди", sec=0); JOURNAL.write(rec)
                return Response(status_code=499)
            took(acquired)
        except asyncio.TimeoutError:
            return stop(queue_stop_text(), "таймаут очереди")
    else:
        acq_wait = acq
        body["model"] = model
    if set_profile_reasoning(body, model) and body.get("stream") and not anthropic:
        body["return_progress"] = True
    rec["think"] = int((body.get("chat_template_kwargs") or {}).get("enable_thinking") is True)
    if agent_turn and not rec.get("service"):
        save_transcript(rec.get("session"), body, {"agent": agent, "addr": f"{agent}:{sid}" if sid else None, "model": model,
                                                   "rung": rec.get("rung"), "form": rec.get("form"), "think": rec["think"], "turn": rec.get("turn"),
                                                   # 07.10: какие инструменты модель реально видела (после формы агента) — hermes звал мост как shell-команду
                                                   "tools": [t.get("name") or (t.get("function") or {}).get("name") for t in body.get("tools") or []]})
        rec["_tr"] = time.time()          # 07.10: ответ модели допишется в этот транскрипт (save_reply в JOURNAL.write)
    clamp_tokens(body)
    rec.update(model=model, rule=rule)
    # ---- B3: оценка-совет в фоне (только новый ход, только многослотовый загруженный профиль, второй слот)
    tri_model = TRI.should(rec, running, model) if not pre else None    # шаг агента уже оценивается — старая B3 не нужна
    if tri_model:
        async def _triage(sess=rec["session"], turn=rec["turn"], uh=rec["user_hash"], text=u, est_=est, m=tri_model):
            j, ms, err = await TRI.rate(CLIENT, UP, m, text, est_)
            j = j or {}
            JOURNAL.write_advice((time.time(), sess, turn, m, j.get("difficulty"), j.get("context"), j.get("reasoning"), j.get("type"), ms, err, uh))
        asyncio.create_task(_triage())
    t0 = time.monotonic()   # грабля §17.16: только монотонные часы
    url = UP + up_path + q
    held = [model]          # модель, под которую сейчас взята очередь (при эскалации меняется)
    ep0 = GUARD.unloads     # 09.10: выгрузки сторожем памяти до начала запроса

    def cut_by_guard():
        """09.10 (живой тест gen под нехваткой памяти): сторож выгрузил модель посреди этого запроса. Раньше ответ, который писался,
        обрывался МОЛЧА (поток просто кончался — агент принял бы обрывок за готовый ответ), а ждавший в очереди llama-server получал
        пустую ошибку 502 вместо «уступил Windows»"""
        if GUARD.unloads == ep0:
            return False
        rec["note"] = f"уступил Windows: модель выгружена посреди запроса (свободно {GUARD.mem.get('win_free_gb')} ГБ)"
        return True

    def cut_event():
        """часть ответа уже ушла клиенту — честная ошибка (клиент переспросит и получит «уступил Windows» обычным ответом)"""
        msg = "FUJION: ответ оборван — Windows не хватило памяти, модель выгружена (уступил Windows). Повтори позже."
        if anthropic:
            return b"event: error\ndata: " + json.dumps({"type": "error", "error": {"type": "overloaded_error", "message": msg}}, ensure_ascii=False).encode() + b"\n\n"
        return ("data: " + json.dumps({"error": {"message": msg, "type": "server_error", "code": 503}}, ensure_ascii=False) + "\n\n").encode()

    def stream_failure(text, code=503):
        if anthropic:
            return b"event: error\ndata: " + json.dumps({"type": "error", "error": {"type": "api_error", "message": text}}, ensure_ascii=False).encode() + b"\n\n"
        return ("data: " + json.dumps({"error": {"message": text, "type": "server_error", "code": code}}, ensure_ascii=False) + "\n\n").encode()

    def finished(b):
        return b"[DONE]" in b or b"message_stop" in b

    acq_ok = [acq_wait is None]

    async def ka_acq():
        """09.10: очередь модели — внутри потока, с keep-alive. После: acq_ok[0] — досталась ли"""
        if acq_wait is None:
            return
        while not acq_wait.done():
            if not (await asyncio.wait({acq_wait}, timeout=KA))[0]:
                yield b": keep-alive (FUJION: queue)\n\n"
        try:
            took(acq_wait.result())
        except asyncio.TimeoutError:
            rec["note"] = "таймаут очереди"
            return
        held[0] = model
        rec.update(model=model, rule=rule)
        acq_ok[0] = True

    async def release_held():
        """отдать очередь — только если она была наша (поток мог кончиться, пока ждали: тогда ожидание отменяем)"""
        if acq_wait is not None:
            if not acq_wait.done():
                acq_wait.cancel(); return
            if acq_wait.cancelled() or acq_wait.exception() is not None:
                return
            if not acq_ok[0]:
                held[0] = acq_wait.result()
        await GUARD.release(held[0])

    # оценка задачи НЕ входит в телеметрию шага: часы запроса (t0) и начало шага — после неё; её keep-alive не считаются
    def after_pre():
        nonlocal t0
        if pre:
            t0 = time.monotonic()
            if LIVE.get(rec["session"], {}).get("rq") == rec.get("_live"):
                LIVE[rec["session"]]["phase"] = "запрос"

    async def wait_pre():
        """оценка задачи — до запроса агента (очередь модели уже наша); кэш агента переживает её (--cache-ram)"""
        if pre:
            try:
                await pre
            except Exception:
                pass
        after_pre()

    def yielded():
        """08.10: «уступил Windows» включился, пока запрос ждал очередь / оценку задачи — к модели не идём. Проверка на входе
        этого не ловила: такой запрос после ручной выгрузки gen тут же загружал его снова (у Windows было 0.5 ГБ)"""
        if not (GUARD.yielding and POL["guard"]):
            return None
        rec["note"] = f"уступил Windows (ждал очередь/оценку): свободно {GUARD.mem.get('win_free_gb')} ГБ"
        return "СТОП: уступил Windows — ей нужна память. Продолжим, когда освободится."

    async def ka_pre():
        """то же для потока: заголовки ушли, пока идёт оценка — keep-alive-комментарии SSE"""
        while pre and not pre.done():
            done, _ = await asyncio.wait({pre}, timeout=KA)
            if not done:
                yield b": keep-alive (FUJION: task triage)\n\n"
        after_pre()

    async def switch_model(new):
        if new != held[0]:
            await GUARD.release(held[0]); await GUARD.acquire(new, _gcfg.get("queue_timeout_s", 600)); held[0] = new

    def absorb_sse(raw):
        for line in raw.split(b"\n"):
            if line.startswith(b"data:") and line[5:].strip() not in (b"", b"[DONE]"):
                try:
                    absorb(json.loads(line[5:]), rec)
                except Exception:
                    pass

    def decide(raw, is_stream, cur, hops=0):
        """после ответа модели: escalate? «готово» без проверки? -> (финальные байты | None, следующий запрос | None)"""
        try:
            calls = E.calls_in_sse(raw, anthropic) if is_stream else E.calls_in_response(json.loads(raw), anthropic)
        except Exception:
            calls = []
        if not calls and done_on and hops < ECFG.get("max_hops", 2):
            # H4: модель объявила «готово» -> проверка по тому, что видит агент (история хода), без скрытых тестов
            d = DONE.setdefault((rec.get("session"), rec.get("turn")), {"rejects": 0, "asked": set()})
            state, detail = DC.verdict(cur)
            rec["done_state"] = state
            if d["rejects"] < POL["done_max_rejects"]:
                kind, note = DC.note_for(state, detail, POL["done_check"], d["asked"])
                if note:
                    d["rejects"] += 1; d["asked"].add(kind); rec["done_rejects"] = d["rejects"]
                    if esc_on:
                        ESC.state(rec["session"])["attempts"].append(1)    # отказ «готово» = неудача хода (для эскалации)
                    said = DC.final_text_sse(raw, anthropic) if is_stream else DC.final_text_response(raw, anthropic)
                    return None, DC.reject_hop(cur, anthropic, said, note)
            return raw, None
        esc = [c for c in calls if c[0] == E.ESC_NAME]
        if not esc or not esc_on:
            return raw, None
        s = ESC.state(rec["session"])
        if ESC.earned(rec["session"]):
            ESC.up(rec["session"], "модель попросила помощи (право заработано)")
            spec, _ = ESC.rung_spec(rec["session"])
            rec.update(rung=s["rung"], esc_why="escalate от модели (заработано)")
            if spec is None:
                return None, None
            nb = build(spec, s["rung"], s["tried"])
            nb["model"] = spec["model"]
            clamp_tokens(nb)
            return None, nb
        s["esc_early"] += 1; rec["esc_early"] = (rec.get("esc_early") or 0) + 1
        return None, E.early_hop(cur, anthropic, esc[0][2], esc[0][1], "; ".join(s["tried"]))

    top_text = "СТОП: модель просит помощи, а выше ступеней нет (или лимит внутренних повторов). Нужна помощь человека."

    # ---- эскалация или проверка «готово»: ответ модели буферизуется целиком (иначе не вырезать), keep-alive идёт.
    # Буфер — только когда есть что вырезать (escalate подмешан или проверка «готово»); чат ЦУП идёт потоком (01.10 вечер)
    if esc_tool or done_on:
        if not body.get("stream"):
            cur, hops = body, 0
            try:
                await wait_pre()
                while True:
                    if (y := yielded()):
                        rec.update(status=200, sec=round(time.monotonic() - t0, 3), hops=hops); JOURNAL.write(rec)
                        return JSONResponse(stop_reply(y, anthropic, cur["model"]))
                    await switch_model(cur["model"])
                    try:
                        r = await CLIENT.post(url, content=json.dumps(cur).encode(), headers=hdrs)
                    except Exception as e:
                        if cut_by_guard():
                            rec.update(status=200, sec=round(time.monotonic() - t0, 3), hops=hops); JOURNAL.write(rec)
                            return JSONResponse(stop_reply(Y_TXT, anthropic, cur["model"]))
                        rec.update(status=502, note=f"upstream: {e}"[:300], sec=round(time.monotonic() - t0, 3), hops=hops); JOURNAL.write(rec)
                        return JSONResponse(stop_reply(f"СТОП: модели недоступны ({e}).", anthropic, model))
                    if r.status_code >= 400 and cut_by_guard():
                        rec.update(status=200, sec=round(time.monotonic() - t0, 3), hops=hops); JOURNAL.write(rec)
                        return JSONResponse(stop_reply(Y_TXT, anthropic, cur["model"]))
                    try:
                        absorb(r.json(), rec)
                    except Exception:
                        pass
                    final, nxt = (r.content, None) if r.status_code >= 400 else decide(r.content, False, cur, hops)
                    if final is not None or nxt is None or hops >= ECFG.get("max_hops", 2):
                        rec.update(status=r.status_code, sec=round(time.monotonic() - t0, 3), hops=hops, model=cur["model"]); JOURNAL.write(rec)
                        if final is None:
                            return JSONResponse(stop_reply(top_text, anthropic, cur["model"]))
                        return Response(final, status_code=r.status_code, media_type=r.headers.get("content-type", "application/json"))
                    cur, hops = nxt, hops + 1
            finally:
                await GUARD.release(held[0])

        async def gen_esc():
            cur, hops, status = body, 0, None
            try:
                async for k in ka_acq():
                    yield k
                if not acq_ok[0]:
                    status = 200
                    yield E.sse_stop(queue_stop_text(), anthropic, model); return
                async for k in ka_pre():
                    yield k
                while True:
                    if (y := yielded()):
                        status = 200
                        yield E.sse_stop(y, anthropic, cur["model"]); break
                    await switch_model(cur["model"])
                    qu: asyncio.Queue = asyncio.Queue()

                    async def pump(b=cur):
                        try:
                            async with CLIENT.stream("POST", url, content=json.dumps(b).encode(), headers=hdrs) as r:
                                await qu.put(("status", r.status_code))
                                async for chunk in r.aiter_raw():
                                    await qu.put(("data", chunk))
                        except Exception as e:
                            await qu.put(("error", str(e)))
                        finally:
                            await qu.put(("end", None))
                    task = asyncio.create_task(pump())
                    raw, err = b"", None
                    # 08.10: keep-alive — по часам с последней отправки КЛИЕНТУ, а не по тишине модели: пока модель пишет (токены идут
                    # непрерывно), ответ копится здесь, а клиент не получал ни байта — длинный ответ (> 300 с, таймаут undici у kimi)
                    # рвался, агент переспрашивал, а лестница считала повторы застреванием и гнала ступени вверх
                    sent = time.monotonic()
                    while True:
                        try:
                            kind, val = await asyncio.wait_for(qu.get(), timeout=max(0.5, KA - (time.monotonic() - sent)))
                        except asyncio.TimeoutError:
                            kind = None
                        if time.monotonic() - sent >= KA:
                            rec["keepalives"] += 1; sent = time.monotonic()
                            yield b": keep-alive (FUJION: model working)\n\n"
                        if kind is None:
                            continue
                        if kind == "status":
                            status = val
                        elif kind == "data":
                            raw += val
                        elif kind == "error":
                            err = val
                        elif kind == "end":
                            break
                    task.cancel()
                    if not finished(raw) and cut_by_guard():
                        status = 200                  # клиенту ещё ничего не ушло (ответ копится) — «уступил» обычным ответом
                        yield E.sse_stop(Y_TXT, anthropic, cur["model"]); break
                    if err:
                        status = 502; rec["note"] = f"upstream: {err}"[:300]
                        yield E.sse_stop(f"СТОП: модели недоступны ({err}).", anthropic, cur["model"]); break
                    if status and status >= 400:
                        rec["note"] = raw.decode("utf-8", "replace")[:300]
                        yield ("data: " + json.dumps({"error": {"message": rec["note"], "code": status}}, ensure_ascii=False) + "\n\n").encode(); break
                    absorb_sse(raw)
                    final, nxt = decide(raw, True, cur, hops)
                    if final is not None:
                        rec["model"] = cur["model"]; yield final; break
                    if nxt is None or hops >= ECFG.get("max_hops", 2):
                        yield E.sse_stop(top_text, anthropic, cur["model"]); break
                    cur, hops = nxt, hops + 1
            finally:
                await release_held()
                rec.update(status=status or 499, sec=round(time.monotonic() - t0, 3), hops=hops); JOURNAL.write(rec)

        return StreamingResponse(gen_esc(), media_type="text/event-stream", headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})

    def retry_compaction():
        if rec.get("service") != "compaction":
            return None
        budget = int(est_tokens(body) * 0.65)
        COMPACTION_BUDGETS[compaction_key] = budget
        while len(COMPACTION_BUDGETS) > 128:
            COMPACTION_BUDGETS.pop(next(iter(COMPACTION_BUDGETS)))
        try:
            smaller, _ = CP.prepare(compaction_source, previous, SESS.adapter(agent).get("continue_markers", []), budget, est_tokens, anthropic)
        except ValueError:
            return None
        smaller.update(model=model, stream=bool(body.get("stream")))
        rec.update(est_tokens=est_tokens(smaller), note=(rec.get("note") or "") + "; повтор сжатия с меньшим вводом")
        return smaller

    recovery = retry_compaction if rec.get("service") == "compaction" else None

    if not body.get("stream"):
        try:
            await wait_pre()
            if (y := yielded()):
                if rec.get("service"):
                    return stop(y, "служебный запрос: уступил Windows")
                rec.update(status=200, sec=round(time.monotonic() - t0, 3)); JOURNAL.write(rec)
                return JSONResponse(stop_reply(y, anthropic, model))
            r = await CP.while_connected(request.receive, lambda: CP.post(CLIENT, url, body, hdrs, recovery))
            if r is None:
                rec.update(status=499, note="клиент закрыл запрос", sec=round(time.monotonic() - t0, 3))
                JOURNAL.write(rec)
                return Response(status_code=499)
            if r.status_code >= 400 and cut_by_guard():
                if rec.get("service"):
                    return stop(Y_TXT, "служебный запрос прерван сторожем")
                rec.update(status=200, sec=round(time.monotonic() - t0, 3)); JOURNAL.write(rec)
                return JSONResponse(stop_reply(Y_TXT, anthropic, model))
        except Exception as e:
            if rec.get("service"):
                return stop("Сжатие/служебный запрос не завершён; исходная история сохранена. Повтори позже.", f"upstream: {type(e).__name__}")
            if cut_by_guard():
                rec.update(status=200, sec=round(time.monotonic() - t0, 3)); JOURNAL.write(rec)
                return JSONResponse(stop_reply(Y_TXT, anthropic, model))
            rec.update(status=502, note=f"upstream: {e}"[:300], sec=round(time.monotonic() - t0, 3)); JOURNAL.write(rec)
            return JSONResponse(stop_reply(f"СТОП: модели недоступны ({e}). Проверь llama-swap и диск моделей (models-up).", anthropic, model))
        finally:
            await GUARD.release(model)
        try:
            absorb(r.json(), rec)
        except Exception:
            pass
        rec.update(status=r.status_code, sec=round(time.monotonic() - t0, 3)); JOURNAL.write(rec)
        return Response(r.content, status_code=r.status_code, media_type=r.headers.get("content-type", "application/json"))

    # поток: заголовки отдаём сразу, пока upstream молчит (загрузка модели, чтение промпта) — keep-alive-комментарии SSE (§11)
    async def gen():
        qu: asyncio.Queue = asyncio.Queue()

        async def pump():
            try:      # тело — на момент отправки: пока ждали очередь, модель могла смениться на брата (body["model"])
                async with CP.stream(CLIENT, url, body, hdrs, recovery) as r:
                    await qu.put(("status", r.status_code))
                    if r.status_code >= 400:
                        await qu.put(("upstream_error", (r.status_code, (await r.aread()).decode("utf-8", "replace")[:1000])))
                        return
                    async for chunk in r.aiter_bytes():
                        await qu.put(("data", chunk))
            except Exception as e:
                await qu.put(("error", str(e)))
            finally:
                await qu.put(("end", None))

        task, tail, buf, status = None, b"\n\n", b"", None
        sent = stream_complete = frame_complete = False
        finished_choices = set()
        n_choices = body.get("n", 1)
        n_choices = max(1, n_choices) if isinstance(n_choices, int) else 1

        def cut():
            """модель выгрузил сторож, а конца ответа не было -> «уступил» (ничего не ушло) или честная ошибка (обрывок ушёл)"""
            nonlocal status
            if stream_complete or not cut_by_guard():
                return None
            status = 503 if sent else 200
            return cut_event() if sent else (stream_failure(Y_TXT) if rec.get("service") else E.sse_stop(Y_TXT, anthropic, model))
        try:
            async for k in ka_acq():          # 09.10: очередь модели — с keep-alive
                yield k
            if not acq_ok[0]:
                status = 503 if rec.get("service") else 200
                yield stream_failure(queue_stop_text()) if rec.get("service") else E.sse_stop(queue_stop_text(), anthropic, model)
                return
            async for k in ka_pre():          # оценка задачи — до запроса агента
                yield k
            if (y := yielded()):
                status = 503 if rec.get("service") else 200
                yield stream_failure(y) if rec.get("service") else E.sse_stop(y, anthropic, model)
                return
            task = asyncio.create_task(pump())
            while True:
                try:
                    kind, val = await asyncio.wait_for(qu.get(), timeout=KA)
                except asyncio.TimeoutError:
                    if tail.endswith(b"\n\n"):          # только на границе событий — не рвать чужое событие пополам
                        rec["keepalives"] += 1
                        yield b": keep-alive (FUJION: model loading/reading prompt)\n\n"
                    continue
                if kind == "status":
                    status = val
                elif kind == "data":
                    if status and status >= 400:
                        buf += val; continue
                    tail = (tail + val)[-2:]
                    sent = sent or b"data:" in val
                    buf += val
                    while b"\n" in buf:
                        line, buf = buf.split(b"\n", 1)
                        if not line.rstrip(b"\r"):
                            stream_complete |= frame_complete
                            frame_complete = False
                        elif line.startswith(b"data:"):
                            payload = line[5:].strip()
                            if payload == b"[DONE]":
                                frame_complete = True
                                continue
                            try:
                                obj = json.loads(payload)
                                absorb(obj, rec)
                                if anthropic:
                                    frame_complete |= obj.get("type") == "message_stop"
                                else:
                                    finished_choices.update(c.get("index", 0) for c in obj.get("choices") or ()
                                                            if c.get("finish_reason") is not None)
                                    frame_complete |= len(finished_choices) >= n_choices
                            except Exception:
                                pass
                    # Consumers can close immediately on the final event, before the next iteration.
                    yield val
                elif kind == "upstream_error":
                    status, rec["note"] = val
                    yield stream_failure(rec["note"], status)
                    break
                elif kind == "error":
                    if (c := cut()):
                        yield c; break
                    status = 502; rec["note"] = f"upstream: {val}"[:300]
                    yield stream_failure(f"FUJION: модели недоступны ({val})", 502)
                elif kind == "end":
                    if (c := cut()):
                        yield c
                    elif status and status >= 400:
                        rec["note"] = buf.decode("utf-8", "replace")[:300]
                        yield ("data: " + json.dumps({"error": {"message": rec["note"], "code": status}}, ensure_ascii=False) + "\n\n").encode()
                    break
        except asyncio.CancelledError:
            if not stream_complete and status in (None, 200):
                status = 499
                rec["note"] = "клиент закрыл поток"
            raise
        finally:
            with anyio.CancelScope(shield=True):
                if task:
                    task.cancel()
                    await asyncio.gather(task, return_exceptions=True)
                await release_held()
            rec.update(status=status or 499, sec=round(time.monotonic() - t0, 3)); JOURNAL.write(rec)

    return StreamingResponse(gen(), media_type="text/event-stream", headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host=CFG["listen"]["host"], port=int(os.environ.get("DISPATCHER_PORT", CFG["listen"]["port"])), log_level="warning",
                timeout_graceful_shutdown=3)   # поток /admin/events у ЦУП не закрывается сам — без этого остановка ждала 90 с
