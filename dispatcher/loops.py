"""Повторы вызовов инструментов (правки 05.11, пп. 8 и «сворачивание»; 12.11).

lab_atom 28.10: opencode 49 раз подряд опрашивал зависшую задачу и получал ОДИН И ТОТ ЖЕ ответ — каждый раз он ехал в контекст целиком,
а модель не понимала, что ничего не меняется. Здесь две вещи над телом запроса (до оценки размера и маршрута):

  collapse — подряд идущие одинаковые (вызов + результат) сворачиваются: первый и последний остаются, середина заменяется короткой
             пометкой (стабильный текст — кэш префикса не рвётся при каждом новом повторе);
  detect   — последняя серия одинаковых пар из ≥ N → к последнему результату дописывается подсказка агенту («ничего не меняется,
             займись другим или спроси человека»), а сессия попадает в ACTIVE — лампа «петля» в карточке ЦУП.

Оба формата: OpenAI (assistant.tool_calls + role=tool) и Anthropic (tool_use / tool_result в content). Тело не портится — копия."""
import copy
import json
import time

MARK = "[Диспетчер: повтор — тот же вызов вернул тот же результат, текст опущен]"
MIN_COLLAPSE = 200          # короче — не стоит (и пометка не короче)
RUN_COLLAPSE = 3            # серия от стольких одинаковых пар сворачивается
LOOP_N = 5                  # столько одинаковых пар подряд в конце — «петля»
ACTIVE = {}                 # сессия -> {"n", "tool", "ts"}
ACTIVE_TTL = 1800


def _text(c):
    if isinstance(c, str):
        return c
    if isinstance(c, list):
        return "".join(b.get("text", "") for b in c if isinstance(b, dict) and b.get("type") == "text")
    return ""


def _sig(name, args):
    if not isinstance(args, str):
        args = json.dumps(args, sort_keys=True, ensure_ascii=False)
    return f"{name}|{args}"


def pairs_of(msgs):
    """[(индекс сообщения, подпись вызова, имя, текст результата, функция-замена текста)] в порядке разговора"""
    calls, out = {}, []
    for i, m in enumerate(msgs):
        role, c = m.get("role"), m.get("content")
        if role == "assistant":
            for t in m.get("tool_calls") or []:
                f = t.get("function") or {}
                calls[t.get("id")] = (f.get("name") or "", _sig(f.get("name") or "", f.get("arguments") or ""))
            if isinstance(c, list):
                for b in c:
                    if isinstance(b, dict) and b.get("type") == "tool_use":
                        calls[b.get("id")] = (b.get("name") or "", _sig(b.get("name") or "", b.get("input") or {}))
        elif role == "tool":
            name, sig = calls.get(m.get("tool_call_id"), (None, None))
            if sig:
                out.append((i, sig, name, _text(c), (lambda v, m=m: m.__setitem__("content", v))))
        elif role == "user" and isinstance(c, list):
            for b in c:
                if isinstance(b, dict) and b.get("type") == "tool_result":
                    name, sig = calls.get(b.get("tool_use_id"), (None, None))
                    if sig:
                        out.append((i, sig, name, _text(b.get("content")), (lambda v, b=b: b.__setitem__("content", v))))
    return out


def runs_of(msgs, pairs, markers=()):
    """серии подряд идущих одинаковых пар (вызов + результат); человек между ними серию рвёт"""
    import sessions as S
    runs, cur = [], []
    for k, p in enumerate(pairs):
        if cur:
            q = pairs[cur[-1]]
            same = p[1] == q[1] and p[3] == q[3]
            if same and any(S.human_text(msgs, j, markers) for j in range(q[0] + 1, p[0] + 1)):
                same = False
            if same:
                cur.append(k)
                continue
            runs.append(cur)
        cur = [k]
    if cur:
        runs.append(cur)
    return runs


def process(body, markers=(), loop_n=LOOP_N, collapse=True):
    """-> (тело, {"collapsed": сколько результатов свёрнуто, "saved": символов, "loop": {"n", "tool"} | None})"""
    msgs = body.get("messages") or []
    pairs = pairs_of(msgs)
    info = {"collapsed": 0, "saved": 0, "loop": None}
    if len(pairs) < 2:
        return body, info
    runs = runs_of(msgs, pairs, markers)
    last = runs[-1]
    tail_loop = len(last) >= loop_n and pairs[last[-1]][0] >= max([i for i in range(len(msgs)) if _human(msgs, i, markers)] or [-1])
    todo = [r for r in runs if collapse and len(r) >= RUN_COLLAPSE and len(pairs[r[0]][3]) >= MIN_COLLAPSE]
    if not todo and not tail_loop:
        return body, info
    body = copy.deepcopy(body)
    msgs = body["messages"]
    pairs = pairs_of(msgs)                         # те же позиции, но в копии: замены идут в неё
    for r in todo:
        for k in r[1:-1]:
            if pairs[k][3] != MARK:
                info["saved"] += len(pairs[k][3]) - len(MARK)
                pairs[k][4](MARK)
                info["collapsed"] += 1
    if tail_loop:
        k = last[-1]
        n, tool = len(last), pairs[k][2]
        info["loop"] = {"n": n, "tool": tool}
        note = (f"\n\n[FUJION: ты уже {n} раз подряд вызвал {tool} с теми же аргументами и получил тот же результат — ничего не меняется. "
                "Не повторяй этот вызов: измени подход, займись другим или спроси человека.]")
        cur = pairs[k][3]
        pairs[k][4]((cur if cur != MARK else "") + note)
    return body, info


def _human(msgs, i, markers):
    import sessions as S
    return S.human_text(msgs, i, markers)


def register(session, info):
    """лампа «петля»: сессия в ACTIVE, пока последняя серия повторов не оборвётся"""
    now = time.time()
    for s in [s for s, v in ACTIVE.items() if now - v["ts"] > ACTIVE_TTL]:
        ACTIVE.pop(s, None)
    if not session:
        return
    if info and info.get("loop"):
        ACTIVE[session] = dict(info["loop"], ts=now)
    else:
        ACTIVE.pop(session, None)


def active():
    now = time.time()
    return [dict(v, session=s, age_s=round(now - v["ts"])) for s, v in ACTIVE.items() if now - v["ts"] <= ACTIVE_TTL]
