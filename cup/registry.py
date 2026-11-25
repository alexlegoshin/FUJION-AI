"""Реестр ЦУП (01.10): разговоры чата и запуски агентов — чтобы из пульта продолжать одной кнопкой с теми же параметрами.
sqlite cup/cup.db. Ничего не удаляется: «скрыть» — флаг hidden. Транскрипт агента — в Диспетчере (/admin/transcript), здесь —
что, где и как запускали (агент, проект, профиль, фиксация), и цепочка «продолжено из»."""
import hashlib, json, os, sqlite3, threading, time, uuid

DB = os.environ.get("CUP_DB", os.path.join(os.path.dirname(os.path.abspath(__file__)), "cup.db"))
LOCK = threading.Lock()
db = sqlite3.connect(DB, check_same_thread=False)
db.execute("CREATE TABLE IF NOT EXISTS chats (id TEXT PRIMARY KEY, title TEXT, project TEXT, created REAL, updated REAL, messages TEXT, hidden INTEGER DEFAULT 0)")
db.execute("CREATE TABLE IF NOT EXISTS launches (rid TEXT PRIMARY KEY, agent TEXT, project TEXT, profile TEXT, pin TEXT, created REAL, parent TEXT, hidden INTEGER DEFAULT 0)")
if "perms" not in {r[1] for r in db.execute("PRAGMA table_info(launches)")}:
    db.execute("ALTER TABLE launches ADD COLUMN perms TEXT")       # 01.10: normal | bypass — с каким режимом запущен
if "title_src" not in {r[1] for r in db.execute("PRAGMA table_info(chats)")}:
    db.execute("ALTER TABLE chats ADD COLUMN title_src TEXT")      # 07.10: first (первое сообщение) | auto (придумала модель) | manual (человек)
db.commit()
db.execute('CREATE TABLE IF NOT EXISTS chat_evidence (id INTEGER PRIMARY KEY, cid TEXT, hash TEXT, message TEXT, UNIQUE(cid,hash))')
db.commit()


def archive_chat(cid, messages):
    """Original messages and tool results, append-only until explicit conversation deletion."""
    with LOCK, db:
        for m in messages:
            if m.get('role') not in ('user', 'assistant', 'tool'):
                continue
            data = json.dumps({k: m[k] for k in ('role', 'content', 'tool_calls', 'tool_call_id') if k in m}, ensure_ascii=False, sort_keys=True)
            db.execute('INSERT OR IGNORE INTO chat_evidence(cid,hash,message) VALUES (?,?,?)',
                       (cid, hashlib.sha256(data.encode()).hexdigest(), data))


def evidence(cid):
    with LOCK:
        return [json.loads(r[0]) for r in db.execute('SELECT message FROM chat_evidence WHERE cid=? ORDER BY id', (cid,))]


def compare_messages(cid, old, new):
    with LOCK, db:
        return db.execute('UPDATE chats SET messages=? WHERE id=? AND messages=?',
            (json.dumps(new, ensure_ascii=False), cid, json.dumps(old, ensure_ascii=False))).rowcount == 1


def new_id(prefix=""):
    return prefix + uuid.uuid4().hex[:8]


# ---------------- чат
def chats():
    with LOCK:
        rows = db.execute("SELECT id, title, project, created, updated, messages, title_src FROM chats WHERE hidden=0 ORDER BY updated DESC LIMIT 200").fetchall()
    out = []
    for r in rows:
        m = json.loads(r[5] or "[]")
        out.append({"id": r[0], "title": r[1], "project": r[2], "created": r[3], "updated": r[4], "title_src": r[6] or "first",
                    "n": sum(1 for x in m if x.get("role") in ("user", "assistant")), "compacted": any(x.get("role") == "summary" for x in m)})
    return out


def chat(cid):
    with LOCK:
        r = db.execute("SELECT id, title, project, created, updated, messages, title_src FROM chats WHERE id=?", (cid,)).fetchone()
    return {"id": r[0], "title": r[1], "project": r[2], "created": r[3], "updated": r[4], "messages": json.loads(r[5] or "[]"),
            "title_src": r[6] or "first"} if r else None


def set_title(cid, title, src):
    """07.10: src = auto (название придумала модель по первому сообщению) | manual (переименовал человек — авто больше не трогает)"""
    with LOCK:
        db.execute("UPDATE chats SET title=?, title_src=? WHERE id=?", (title, src, cid)); db.commit()


def set_messages(cid, messages):
    """07.10: после сжатия — та же история + вставленная сводка (updated не трогаем — это не новое сообщение)"""
    with LOCK:
        db.execute("UPDATE chats SET messages=? WHERE id=?", (json.dumps(messages, ensure_ascii=False), cid)); db.commit()


def save_chat(cid, messages, title=None, project=None):
    archive_chat(cid, messages)
    now = time.time()
    first = next((m.get("content", "") for m in messages if m.get("role") == "user"), "") or "Новый разговор"
    with LOCK:
        if db.execute("SELECT 1 FROM chats WHERE id=?", (cid,)).fetchone():
            db.execute("UPDATE chats SET messages=?, updated=?, title=COALESCE(?, title), project=COALESCE(?, project) WHERE id=?",
                       (json.dumps(messages, ensure_ascii=False), now, title, project, cid))
        else:
            db.execute("INSERT INTO chats (id, title, project, created, updated, messages, title_src) VALUES (?,?,?,?,?,?,?)",
                       (cid, title or first[:60], project, now, now, json.dumps(messages, ensure_ascii=False), "manual" if title else "first"))
        db.commit()


def delete_chat(cid):
    """насовсем (Алексей 01.10: разговоры чата удалять с концами)"""
    with LOCK:
        db.execute('DELETE FROM chat_evidence WHERE cid=?', (cid,))
        db.execute("DELETE FROM chats WHERE id=?", (cid,)); db.commit()


def hide_chat(cid):
    with LOCK:
        db.execute("UPDATE chats SET hidden=1 WHERE id=?", (cid,)); db.commit()


# ---------------- агенты
def current_model(model):
    return {"omni-q6": "omni-q4", "omni-q6x2": "omni-q4x2"}.get(model, model)


def decode_pin(raw):
    pin = json.loads(raw) if raw else None
    if pin and pin.get("model"):
        pin["model"] = current_model(pin["model"])
    return pin


def add_launch(rid, agent, project, profile, pin=None, parent=None, perms=None):
    with LOCK:
        db.execute("INSERT INTO launches (rid, agent, project, profile, pin, created, parent, perms) VALUES (?,?,?,?,?,?,?,?)",
                   (rid, agent, project, profile, json.dumps(pin) if pin else None, time.time(), parent, perms))
        db.commit()


def launches(n=60):
    with LOCK:
        rows = db.execute("SELECT rid, agent, project, profile, pin, created, parent, perms FROM launches WHERE hidden=0 ORDER BY created DESC LIMIT ?", (n,)).fetchall()
    return [{"rid": r[0], "agent": r[1], "project": r[2], "profile": r[3], "pin": decode_pin(r[4]), "created": r[5], "parent": r[6],
             "perms": r[7]} for r in rows]


def launch(rid, hidden=False):
    if hidden:     # и скрытые — для цепочек «Продолжить» (начало цепочки могли скрыть)
        with LOCK:
            r = db.execute("SELECT rid, agent, project, profile, pin, created, parent FROM launches WHERE rid=?", (rid,)).fetchone()
        return {"rid": r[0], "agent": r[1], "project": r[2], "profile": r[3], "pin": decode_pin(r[4]), "created": r[5], "parent": r[6]} if r else None
    return next((x for x in launches(10000) if x["rid"] == rid), None)


def set_pin(rid, pin):
    with LOCK:
        db.execute("UPDATE launches SET pin=? WHERE rid=?", (json.dumps(pin) if pin else None, rid)); db.commit()


# ---------------- уборка (02.10): ЦУП → Управление → «Уборка»
def counts():
    with LOCK:
        return {"chats": db.execute("SELECT COUNT(*) FROM chats").fetchone()[0], "launches": db.execute("SELECT COUNT(*) FROM launches").fetchone()[0]}


def all_chat_ids():
    with LOCK:
        return [r[0] for r in db.execute("SELECT id FROM chats").fetchall()]


def wipe_chats():
    """все разговоры чата, включая скрытые, насовсем"""
    with LOCK:
        n = db.execute("DELETE FROM chats").rowcount; db.commit()
    return n


def wipe_launches():
    with LOCK:
        n = db.execute("DELETE FROM launches").rowcount; db.commit()
    return n


def hide_launch(rid):
    with LOCK:
        db.execute("UPDATE launches SET hidden=1 WHERE rid=?", (rid,)); db.commit()
