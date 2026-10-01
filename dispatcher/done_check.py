"""Проверка «готово» (01.10, гипотеза H4). Главный отказ на стенде — ложное «готово», а не застревание.

Правило честности: проверке доступно ТОЛЬКО то, что видит сам агент, — переписка, которая проходит через Диспетчер
(вызовы инструментов и их вывод). Скрытые тесты стенда, файлы на диске, эталоны — никогда (иначе политика выигрывает
за счёт подсматривания).

Когда модель отвечает без вызовов инструментов (= объявила, что закончила), смотрим историю хода:
  - tests:  после последней правки тесты не запускались → «запусти тесты»; последний запуск красный → «тесты красные»;
  - review: тесты зелёные (или их нет) → один раз попросить сверить код с КАЖДЫМ требованием задачи (на стенде baseline-v1
            у всех 27 ложных «готово» видимые агенту тесты были зелёными или отсутствовали — тестами их не поймать).
Отказ = внутренний повтор (агент его не видит) + неудача хода для эскалации. Не больше max_rejects отказов на ход."""
import json, re

SHELLISH = re.compile(r"bash|shell|terminal|exec|command|run|ipython|python", re.I)
EDITISH = re.compile(r"edit|write|patch|replace|create|apply|insert|str_replace", re.I)
# 01.10: только настоящие запуски тестов. Было ещё «test_\w+\.py|tests?/» — ловило любые пути со словом test
# (в InteropTools папка Testing: git/grep считались тестами → ложные отказы «тесты не зелёные» в живой сессии opencode)
TESTCMD = re.compile(r"\b(python3?|py)\s+-m\s+(unittest|pytest)\b|\bpytest\b|\bnpm (run )?test\b|\byarn test\b|\bpnpm test\b|\bgo test\b|"
                     r"\bcargo test\b|\bmake (test|check)\b|\btox\b|\bjest\b|\bvitest\b|\bdotnet test\b|\bmvn test\b|\bgradle test\b|\bctest\b")
SHELL_EDIT = re.compile(r"sed -i|>\s*\S+\.\w+|tee \S+\.\w+|cat\s*>|apply_patch|patch -p")
RED = re.compile(r"FAILED|\bFAIL\b|Traceback|\bError\b|\bfailed\b|errors?=\d|AssertionError|[1-9]\d* failed")
GREEN = re.compile(r"\bOK\b|\bpassed\b|0 failed|PASSED|All tests pass")


def _text(c):
    if isinstance(c, str):
        return c
    if isinstance(c, list):
        out = []
        for b in c:
            if isinstance(b, dict):
                if b.get("type") == "text":
                    out.append(b.get("text", ""))
                elif b.get("type") == "tool_result":
                    out.append(_text(b.get("content")))
        return "\n".join(out)
    return ""


def events(body):
    """история -> [(kind, name, args, result)]: kind = call; result подтягивается из ответа инструмента (OpenAI и Anthropic)"""
    ev, by_id = [], {}
    for m in body.get("messages") or []:
        role, c = m.get("role"), m.get("content")
        if role == "assistant":
            for tc in m.get("tool_calls") or []:
                f = tc.get("function") or {}
                e = ["call", f.get("name", ""), str(f.get("arguments", "")), None]; ev.append(e); by_id[tc.get("id")] = e
            if isinstance(c, list):
                for b in c:
                    if isinstance(b, dict) and b.get("type") == "tool_use":
                        e = ["call", b.get("name", ""), json.dumps(b.get("input"), ensure_ascii=False), None]; ev.append(e); by_id[b.get("id")] = e
        elif role == "tool":
            e = by_id.get(m.get("tool_call_id"))
            if e is not None:
                e[3] = _text(c)
        elif role == "user" and isinstance(c, list):
            for b in c:
                if isinstance(b, dict) and b.get("type") == "tool_result":
                    e = by_id.get(b.get("tool_use_id"))
                    if e is not None:
                        e[3] = _text(b.get("content"))
    return ev


def classify(e):
    _, name, args, _r = e
    if TESTCMD.search(args) and (SHELLISH.search(name) or "bash(" in args):
        return "test"
    if EDITISH.search(name) or (SHELLISH.search(name) and SHELL_EDIT.search(args)):
        return "edit"
    return "other"


def verdict(body):
    """-> (state, detail): no_tests_after_edit | red | green | no_tests | no_edits"""
    ev = events(body)
    last_edit = max((i for i, e in enumerate(ev) if classify(e) == "edit"), default=-1)
    tests = [(i, e) for i, e in enumerate(ev) if classify(e) == "test"]
    if last_edit < 0 and not tests:
        return "no_edits", ""
    if not tests:
        return "no_tests", ""
    i, e = tests[-1]
    res = (e[3] or "")[-1500:]
    if i < last_edit:
        return "no_tests_after_edit", ""
    if RED.search(res) and not re.search(r"\bOK\b\s*$", res.strip()):
        return "red", res[-400:]
    return ("green" if GREEN.search(res) else "red?"), res[-200:]


def note_for(state, detail, mode, asked=()):
    """-> (вид, текст внутреннего отказа) или (None, None) — принять «готово». вид: tests | no_tests | review.
    asked — виды, уже предъявленные в этом ходе: «тестов нет» и сверка — по разу; красные тесты — каждый раз (конкретный сбой)."""
    if mode in ("tests", "tests+review"):
        if state == "no_tests_after_edit":
            return "tests", ("[FUJION] Ты закончил, но после последней правки тесты не запускались. Запусти тесты проекта и проверь вывод. "
                             "Если тестов нет — напиши минимальные на каждое требование задачи и запусти.")
        if state == "red":                      # «red?» (вывод неясный) — не повод отказывать
            return "tests", f"[FUJION] Последний запуск тестов не зелёный:\n{detail}\nИсправь и запусти тесты снова, прежде чем заканчивать."
        if state == "no_tests" and "no_tests" not in asked:
            return "no_tests", "[FUJION] Ты не запускал тесты. Запусти тесты проекта (или напиши минимальные на требования задачи) и проверь вывод."
    if mode in ("review", "tests+review") and "review" not in asked and state != "no_edits":
        return "review", ("[FUJION] Прежде чем закончить: перечитай задачу и сверь код с КАЖДЫМ её требованием по отдельности "
                          "(формат вывода, крайние случаи, «не должно остаться …», что уже было и должно сохраниться). "
                          "Найдёшь расхождение — исправь и прогони тесты. Всё сходится — коротко перечисли требования и где каждое выполнено.")
    return None, None


def final_text_response(raw, anthropic):
    try:
        o = json.loads(raw)
    except Exception:
        return ""
    if anthropic:
        return "".join(b.get("text", "") for b in o.get("content") or [] if isinstance(b, dict) and b.get("type") == "text")
    return "".join(((ch.get("message") or {}).get("content") or "") for ch in o.get("choices") or [])


def final_text_sse(raw, anthropic):
    out = []
    for line in raw.decode("utf-8", "replace").splitlines():
        if not line.startswith("data:"):
            continue
        try:
            o = json.loads(line[5:])
        except Exception:
            continue
        if anthropic:
            if o.get("type") == "content_block_delta":
                out.append((o.get("delta") or {}).get("text") or "")
        else:
            for ch in o.get("choices") or []:
                out.append((ch.get("delta") or {}).get("content") or "")
    return "".join(out)


def reject_hop(body, anthropic, said, note):
    """дописать в историю «готово» модели и внутренний отказ — модель продолжит сама (агент этого не видит)"""
    b = json.loads(json.dumps(body))
    if anthropic:
        b["messages"] += [{"role": "assistant", "content": [{"type": "text", "text": said or "(готово)"}]},
                          {"role": "user", "content": [{"type": "text", "text": note}]}]
    else:
        b["messages"] += [{"role": "assistant", "content": said or "(готово)"}, {"role": "user", "content": note}]
    return b
