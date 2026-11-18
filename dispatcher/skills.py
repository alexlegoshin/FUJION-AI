"""Skills по выбору человека (правки 05.11, п. 11; 12.11).

Раньше список skills (имена + правило «читай SKILL.md») был в системном промпте КАЖДОГО агента: за 31 сессию правило стояло у 28, а файлы skills/
не открыл ни разу. Теперь в промпте списка нет. В ЦУП — каталог с ценой в токенах; включённый для сессии skill ложится в системный
промпт ТЕКСТОМ (SKILL.md целиком). По умолчанию все выключены.

Каталог: ~/fujion/skills/**/SKILL.md (common/skills — база anthropics/skills, <агент>/… — вынутые из агентов). Идентификатор — путь
папки относительно skills/ (common/skills/pdf)."""
import glob
import os
import re

ROOT = os.environ.get("FUJION_SKILLS", os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "skills"))
CHARS_PER_TOKEN = 3.3
MAX_TOTAL_CHARS = 60000          # все включённые skills вместе — не больше (иначе съедят контекст маленькой модели)
_CACHE = {"t": 0, "items": None}


def front(text, path):
    m = re.match(r"^---\s*\n(.*?)\n---", text, re.S)
    meta, cur = {}, None
    if m:
        for line in m.group(1).splitlines():
            kv = re.match(r"^([A-Za-z_-]+):\s*(.*)$", line)
            if kv:
                cur = kv.group(1)
                meta[cur] = kv.group(2).strip().strip("\"'")
            elif cur and line.startswith((" ", "\t")):
                meta[cur] = (meta[cur] + " " + line.strip()).strip()
    name = meta.get("name") or os.path.basename(os.path.dirname(path))
    desc = re.sub(r"\s+", " ", meta.get("description", "")).strip(" >|")
    return name, desc


def catalog(refresh=False):
    """[{id, name, group, description, chars, tokens}] — по алфавиту группы и имени"""
    import time
    if not refresh and _CACHE["items"] is not None and time.time() - _CACHE["t"] < 60:
        return _CACHE["items"]
    out = []
    for p in sorted(glob.glob(os.path.join(ROOT, "**", "SKILL.md"), recursive=True)):
        try:
            t = open(p, encoding="utf-8", errors="replace").read()
        except OSError:
            continue
        sid = os.path.relpath(os.path.dirname(p), ROOT).replace(os.sep, "/")
        name, desc = front(t, p)
        out.append({"id": sid, "name": name, "group": sid.split("/")[0], "description": desc[:300], "chars": len(t), "tokens": round(len(t) / CHARS_PER_TOKEN)})
    out.sort(key=lambda x: (x["group"], x["name"].lower()))
    _CACHE.update(t=time.time(), items=out)
    return out


def find(sid):
    return next((x for x in catalog() if x["id"] == sid), None)


def text(ids):
    """текст включённых skills для системного промпта (None — ничего не выбрано / не найдено). Папка skill — с файлами; модель читает
    SKILL.md из промпта, а соседние файлы (scripts/, references/) — по пути, который указан в заголовке"""
    parts, total = [], 0
    for sid in ids or []:
        it = find(sid)
        if not it:
            continue
        p = os.path.join(ROOT, sid, "SKILL.md")
        try:
            body = open(p, encoding="utf-8", errors="replace").read()
        except OSError:
            continue
        body = re.sub(r"^---\s*\n.*?\n---\s*\n", "", body, count=1, flags=re.S).strip()
        block = f"## Skill: {it['name']}\n(files of this skill: {os.path.join(ROOT, sid)})\n\n{body}"
        if total + len(block) > MAX_TOTAL_CHARS:
            parts.append(f"## Skill: {it['name']}\n(not included — the selected skills exceed the size limit; read {p} yourself if needed)")
            continue
        parts.append(block)
        total += len(block)
    if not parts:
        return None
    return "The human switched on these skills for this session. Follow them where they apply.\n\n" + "\n\n".join(parts)
