"""B5 (ТЗ §9, §9а): эскалация.
- Инструмент `escalate` ВСЕГДА в списке (кэш промпта цел). Вызов до того, как право заработано, перехватывается:
  модели отвечаем «рано, попробуй иначе: вот что уже не сработало», агент этого вызова не видит.
- Сигналы застревания (не зависят от честности модели): один и тот же вызов инструмента N_rep раз подряд;
  ≥ K неудач среди последних W попыток (как LiteLLM stall-escalation); бюджет хода (запросов).
  Сработал → ступень вверх без согласия модели. Заработанный `escalate` (неудач ≥ N_earn) — тоже вверх.
- Лестница по модели хода; вершина → «нужна помощь человека». Вниз посреди хода не спускаемся.
- Память провала (§4): новый ход той же сессии в течение memory_s не ниже достигнутой ступени."""
import hashlib, json, re, time

ESC_NAME = "escalate"
ESC_DESC = ("Use ONLY when you are genuinely stuck after several real attempts. Hands the task to a stronger setup. "
            "Arguments: what you tried and where exactly you are stuck.")
ESC_PARAMS = {"type": "object", "properties": {"tried": {"type": "string"}, "stuck": {"type": "string"}}, "required": ["tried", "stuck"]}


def inject_tool(body, anthropic):
    tools = body.get("tools")
    if not tools:
        return False
    if any((t.get("name") or (t.get("function") or {}).get("name")) == ESC_NAME for t in tools):
        return True
    if anthropic:
        tools.append({"name": ESC_NAME, "description": ESC_DESC, "input_schema": ESC_PARAMS})
    else:
        tools.append({"type": "function", "function": {"name": ESC_NAME, "description": ESC_DESC, "parameters": ESC_PARAMS}})
    return True


def calls_in_response(obj, anthropic):
    """вызовы инструментов в НЕпотоковом ответе: [(имя, аргументы-строкой, id)]"""
    out = []
    if anthropic:
        for b in obj.get("content") or []:
            if isinstance(b, dict) and b.get("type") == "tool_use":
                out.append((b.get("name"), json.dumps(b.get("input"), ensure_ascii=False), b.get("id")))
    else:
        for ch in obj.get("choices") or []:
            for tc in (ch.get("message") or {}).get("tool_calls") or []:
                f = tc.get("function") or {}
                out.append((f.get("name"), f.get("arguments", ""), tc.get("id")))
    return out


def calls_in_sse(raw, anthropic):
    """вызовы инструментов в буферизованном потоке SSE (OpenAI: дельты tool_calls; Anthropic: content_block_start tool_use)"""
    names, out = {}, []
    for line in raw.decode("utf-8", "replace").splitlines():
        if not line.startswith("data:"):
            continue
        try:
            o = json.loads(line[5:])
        except Exception:
            continue
        if anthropic:
            cb = o.get("content_block") or {}
            if o.get("type") == "content_block_start" and cb.get("type") == "tool_use":
                out.append((cb.get("name"), "", cb.get("id")))
        else:
            for ch in o.get("choices") or []:
                for tc in (ch.get("delta") or {}).get("tool_calls") or []:
                    i = tc.get("index", 0)
                    f = tc.get("function") or {}
                    if f.get("name"):
                        names[i] = [f["name"], "", tc.get("id")]
                    if i in names and f.get("arguments"):
                        names[i][1] += f["arguments"]
    return out + [tuple(v) for v in names.values()]


def early_hop(body, anthropic, call_id, args, tried):
    """добавить в историю вызов escalate и ответ Диспетчера «рано» — модель продолжит сама"""
    note = ("Рано: сначала сделай ещё несколько настоящих попыток другим способом. "
            + (f"Уже не сработало: {tried}. " if tried else "") + "Прочитай ошибку внимательно и измени подход.")
    b = json.loads(json.dumps(body))
    if anthropic:
        b["messages"] += [{"role": "assistant", "content": [{"type": "tool_use", "id": call_id or "esc", "name": ESC_NAME, "input": json.loads(args or "{}") if args else {}}]},
                          {"role": "user", "content": [{"type": "tool_result", "tool_use_id": call_id or "esc", "content": note}]}]
    else:
        b["messages"] += [{"role": "assistant", "content": "", "tool_calls": [{"id": call_id or "esc", "type": "function", "function": {"name": ESC_NAME, "arguments": args or "{}"}}]},
                          {"role": "tool", "tool_call_id": call_id or "esc", "content": note}]
    return b


def add_note(body, anthropic, note):
    """системная заметка «что пробовали и где застряли» для новой ступени"""
    b = json.loads(json.dumps(body))
    if anthropic:
        b["system"] = ((b.get("system") or "") + "\n\n" + note).strip()
    else:
        msgs = b.get("messages") or []
        if msgs and msgs[0].get("role") == "system" and isinstance(msgs[0].get("content"), str):
            msgs[0]["content"] += "\n\n" + note
        else:
            b["messages"] = [{"role": "system", "content": note}] + msgs
    return b


# 08.10: ожидание — не застревание. wait_decision (человек ещё не решил в ЦУП) и job_status (сервер стартует) законно зовут
# подряд с теми же аргументами; детектор повторов поднимал за это ступень (opencode/habits: 3 × wait_decision → 12 → 13)
WAITING_TOOL = re.compile(r"(^|_)(wait_decision|job_status)$")


def last_call_hash(body):
    """хэш последнего вызова инструмента ассистентом в истории (OpenAI и Anthropic) — для детектора повторов; ожидание — None"""
    h = lambda name, args: None if WAITING_TOOL.search(name or "") else hashlib.md5(((name or "") + args).encode()).hexdigest()
    for m in reversed(body.get("messages") or []):
        if m.get("role") != "assistant":
            continue
        tc = m.get("tool_calls")
        if tc:
            f = tc[-1].get("function", {})
            return h(f.get("name", ""), str(f.get("arguments", "")))
        c = m.get("content")
        if isinstance(c, list):
            for p in reversed(c):
                if isinstance(p, dict) and p.get("type") == "tool_use":
                    return h(p.get("name", ""), json.dumps(p.get("input"), sort_keys=True))
        return None
    return None


def apply_spec(body, spec, think_params, tried):
    """ступень -> модель, рассуждение, заметка «что пробовали»"""
    b = json.loads(json.dumps(body))
    b["model"] = spec["model"]
    if spec.get("think"):
        b["chat_template_kwargs"] = dict(b.get("chat_template_kwargs") or {}, enable_thinking=True)
        b.update(think_params or {})
    elif "think" in spec:                       # ступень явно «быстро» (slim после core-думает) — рассуждение выключить
        b["chat_template_kwargs"] = dict(b.get("chat_template_kwargs") or {}, enable_thinking=False)
    return b


def sse_stop(text, anthropic, model):
    """ответ «СТОП» потоком SSE — для клиентов, просивших stream"""
    ev = lambda o: ("data: " + json.dumps(o, ensure_ascii=False) + "\n\n").encode()
    if anthropic:
        return (b"event: message_start\n" + ev({"type": "message_start", "message": {"id": "fujion-stop", "type": "message", "role": "assistant", "model": model, "content": [], "usage": {"input_tokens": 0, "output_tokens": 0}}})
                + b"event: content_block_start\n" + ev({"type": "content_block_start", "index": 0, "content_block": {"type": "text", "text": ""}})
                + b"event: content_block_delta\n" + ev({"type": "content_block_delta", "index": 0, "delta": {"type": "text_delta", "text": text}})
                + b"event: content_block_stop\n" + ev({"type": "content_block_stop", "index": 0})
                + b"event: message_delta\n" + ev({"type": "message_delta", "delta": {"stop_reason": "end_turn"}, "usage": {"output_tokens": 0}})
                + b"event: message_stop\n" + ev({"type": "message_stop"}))
    return (ev({"id": "fujion-stop", "object": "chat.completion.chunk", "model": model, "choices": [{"index": 0, "delta": {"role": "assistant", "content": text}}]})
            + ev({"id": "fujion-stop", "object": "chat.completion.chunk", "model": model, "choices": [{"index": 0, "delta": {}, "finish_reason": "stop"}]})
            + b"data: [DONE]\n\n")


class Escalation:
    def __init__(self, cfg):
        self.cfg = cfg or {}
        self.st = {}          # сессия -> состояние

    def state(self, session):
        return self.st.setdefault(session, dict(turn=None, base=None, rung=0, attempts=[], last_call=None, rep=0, requests=0,
                                               tried=[], floor=(0, 0), esc_early=0))

    def ladder(self, base, aware=False):
        """ladder_kind (политики, 01.10): full — усилие, потом модель; model_only — только смена модели (как LiteLLM);
        effort_only — только рассуждение той же модели (как Ares); full+agent — усилие → полнота агента → модель
        (aware — Диспетчер умеет менять форму этого агента: core ↔ полный, dispatcher/shape.py)."""
        rungs = self._rungs(base)
        kind = self.cfg.get("ladder_kind", "full")
        if kind == "full+agent" and aware:
            return [{"model": base, "think": False, "agent": "core"}] + [dict(x, agent=x.get("agent", "full")) for x in rungs]
        out, seen = [], {(base, False)}            # без формы агента: остаются только новые пары (модель, рассуждение)
        for x in rungs:
            x.pop("agent", None)
            if (x["model"], x["think"]) not in seen:
                seen.add((x["model"], x["think"])); out.append(x)
        rungs = out
        if kind == "model_only":
            seen, out = set(), []
            for x in rungs:
                if x["model"] != base and x["model"] not in seen:
                    seen.add(x["model"]); out.append({"model": x["model"], "think": False})
            rungs = out
        elif kind == "effort_only":
            rungs = [x for x in rungs if x["model"] == base]
        return [{"model": base, "think": False}] + rungs

    def _rungs(self, base):
        """ступени после базовой. spans (01.10 вечер, Алексей): пролёты «модель × рассуждение», в каждом — все формы агента
        (core → slim → full); иначе — явный список ladder (старый формат, тесты)."""
        spans = (self.cfg.get("spans") or {}).get(base)
        if spans:
            forms = self.cfg.get("forms") or ["core", "slim", "full"]
            full = [{"model": m, "think": bool(t), "agent": f} for m, t in spans for f in forms]
            return full[1:]                                   # первая — сама база (база · быстро · core)
        return [dict(x) for x in self.cfg.get("ladder", {}).get(base, [])]

    def jump(self, session, kind, why):
        """прыжок по оценке человека (01.10 вечер): span — в начало следующего пролёта (Q4 → Q6, Q6 → Q4 думает,
        Q6 думает → gen быстро); gen — сразу gen быстрый («Провал»; если уже там или выше — следующий пролёт)"""
        s = self.state(session)
        lad = self.ladder(s["base"], s.get("aware", False)) if s["base"] else []
        if not lad:
            return self.up(session, why)
        r = min(s["rung"], len(lad) - 1)
        key = lambda i: (lad[i]["model"], bool(lad[i].get("think")))
        nxt = next((i for i in range(r + 1, len(lad)) if key(i) != key(r)), len(lad))
        if kind == "gen":
            g = next((i for i in range(len(lad)) if lad[i]["model"] == "gen" and not lad[i].get("think")), None)
            if g is not None and g > r:
                nxt = g
        s["rung"] = nxt
        s["attempts"], s["rep"], s["requests"] = [], 0, 0
        s["floor"] = (s["rung"], time.time())
        s["tried"].append(why)
        return s["rung"]

    def step(self, session, turn, turn_new, base_model, tool_errors, delta_calls, last_call_hash, manual=False):
        """учесть запрос хода; вернуть (ступень, причина подъёма или None).
        manual (режим «вручную», 01.10): ступень меняет только человек (/admin/rung) — сигналы застревания не поднимают её,
        новый ход её не сбрасывает; счётчики ведутся (для журнала)."""
        s = self.state(session)
        now = time.time()
        scope = self.cfg.get("scope", "turn")   # на чём держится достигнутая ступень: turn (+память провала) | session | request
        if manual and s["turn"] != turn:
            s.update(turn=turn, base=s["base"] or base_model, attempts=[], rep=0, requests=0, esc_early=0)
        if manual:
            if s["base"] is None:
                s["base"] = base_model
            s["requests"] += 1
            return s["rung"], None
        if scope == "request":
            s["rung"] = 0
        if s["turn"] != turn:                                  # новый ход
            floor_rung, floor_ts = s["floor"]
            keep = floor_rung if (scope == "session" or now - floor_ts <= self.cfg.get("memory_s", 1800)) else 0
            if scope == "request":
                keep = 0
            # с поднятой ступенью (память провала, оценка «не справилась») причины переходят в новый ход — модель их видит
            s.update(turn=turn, base=s["base"] if keep and s["base"] else base_model, rung=keep, attempts=[], rep=0, requests=0,
                     tried=s["tried"][-4:] if keep else [], esc_early=0)
        if s["base"] is None:                                  # ступень подняли до первого запроса (оценка человека)
            s["base"] = base_model
        s["requests"] += 1
        s["attempts"] += [1] * tool_errors + [0] * max(0, delta_calls - tool_errors)
        s["attempts"] = s["attempts"][-self.cfg.get("window", 6):]
        if last_call_hash and last_call_hash == s["last_call"]:
            s["rep"] += 1
        else:
            s["rep"] = 1 if last_call_hash else 0
        s["last_call"] = last_call_hash
        why = None
        if s["rep"] >= self.cfg.get("repeat_n", 3):
            why = f"один и тот же вызов {s['rep']} раз подряд"
        elif sum(s["attempts"]) >= self.cfg.get("fail_k", 3):
            why = f"{sum(s['attempts'])} неудач из последних {len(s['attempts'])}"
        elif s["requests"] > self.cfg.get("turn_budget_requests", 40):
            why = f"бюджет хода: {s['requests']} запросов"
        if why:
            self.up(session, why)
        return s["rung"], why

    def earned(self, session):
        if self.cfg.get("mode", "earned") == "free":     # вариант «принимается сразу»
            return True
        s = self.state(session)
        return sum(s["attempts"]) >= self.cfg.get("earn_n", 3)

    def tool_enabled(self):
        return self.cfg.get("mode", "earned") != "none"   # вариант «инструмента нет»

    def up(self, session, why):
        s = self.state(session)
        s["rung"] += 1
        s["attempts"], s["rep"], s["requests"] = [], 0, 0      # новая ступень — новый счёт
        s["floor"] = (s["rung"], time.time())
        s["tried"].append(why)
        return s["rung"]

    SNAP_KEYS = ("rung", "floor", "tried", "attempts", "rep", "requests")

    def snapshot(self, session):
        """02.10: снимок ступени и памяти провала — чтобы эффект оценки человека можно было откатить, когда он оценку поменял"""
        s = self.state(session)
        return {k: (list(s[k]) if isinstance(s[k], list) else s[k]) for k in self.SNAP_KEYS}

    def restore(self, session, snap):
        s = self.state(session)
        for k in self.SNAP_KEYS:
            s[k] = list(snap[k]) if isinstance(snap[k], list) else snap[k]

    def set_rung(self, session, rung, why="выбор человека"):
        """ступень вручную (ЦУП): в пределах лестницы; память провала держит её на следующих ходах (в авто)"""
        s = self.state(session)
        lad = self.ladder(s["base"], s.get("aware", False)) if s["base"] else []
        rung = max(0, min(int(rung), max(len(lad) - 1, 0)))
        # не в tried: tried уходит модели заметкой «предыдущая попытка не удалась» — выбор человека ей знать не нужно
        s.setdefault("human", []).append(f"{why}: ступень {s['rung']} → {rung}")
        s.update(rung=rung, attempts=[], rep=0, requests=0, floor=(rung, time.time()))
        return rung

    def fit(self, model, need):
        """модель, вмещающая need токенов: сама или более широкий профиль той же модели (переход вбок, не ступень):
        omni-q6x2 → omni-q6 → omni-q4, omni-q4x2 → omni-q4. None — не влезает никуда."""
        ctx, reserve = self.cfg.get("ctx") or {}, self.cfg.get("reserve", 8192)
        for m in [model] + list((self.cfg.get("wider") or {}).get(model, [])):
            if not ctx or m not in ctx or ctx[m] - reserve >= need:
                return m
        return None

    def rung_spec(self, session, need=0):
        """спецификация текущей ступени; ступени, чья модель не вмещает контекст (need), пропускаются с записью в tried"""
        s = self.state(session)
        lad = self.ladder(s["base"], s.get("aware", False))
        while s["rung"] < len(lad):
            spec = dict(lad[s["rung"]])
            m = self.fit(spec["model"], need) if need else spec["model"]
            if m:
                if m != spec["model"]:
                    spec["lateral"] = f"{spec['model']} → {m}: контекст ~{need // 1000}K"
                spec["model"] = m
                return spec, len(lad)
            s["tried"].append(f"пропущена ступень {s['rung']}: {spec['model']} не вмещает ~{need // 1000}K")
            s["rung"] += 1
            s["floor"] = (s["rung"], time.time())
        return None, len(lad)
