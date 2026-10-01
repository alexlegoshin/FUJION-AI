#!/usr/bin/env python3
"""meter.py — счётчик между агентом и llama-swap (заготовка Диспетчера B1). Слушает 127.0.0.1:8089, всё пересылает на :8080.
Пишет КАЖДЫЙ запрос в журнал прогона: вес промпта, сколько взято из кэша, вывод, время ввода/вывода, число инструментов,
повторы одинаковых вызовов инструментов. Умеет /v1/chat/completions и Anthropic /v1/messages, потоковые (SSE) и обычные.

Управление (стенд):
  POST /_run   {"id": "...", "max_requests": 40, "max_repeats": 3}  — начать прогон (все следующие запросы — его)
  GET  /_stats                                                      — сводка текущего прогона (JSON)
Обрыв: > max_requests запросов или один и тот же вызов инструмента max_repeats раз подряд → ответ 429 и stuck=причина
(стенд видит stuck в /_stats и гасит агента). Журнал: bench/results/<набор>/meter/<id>.jsonl"""
import hashlib, http.client, json, os, sys, threading, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

UP = ("127.0.0.1", int(os.environ.get("METER_UPSTREAM_PORT", 8080)))   # 8090 — через Диспетчер (прогон задаёт prefix /a/<агент>/<id>)
LOGDIR = os.environ.get("METER_LOGDIR", "/home/phoenix/fujion/bench/results/meter")
LOCK = threading.Lock()
RUN = {"id": "idle", "max_requests": 10**9, "max_repeats": 10**9}
STATS = {}


def new_stats(rid):
    return dict(id=rid, t0=time.time(), requests=0, prompt_tokens=0, cached_tokens=0, gen_tokens=0, prompt_ms=0.0, gen_ms=0.0,
                wall_in_llm=0.0, first_prompt_tokens=None, max_prompt_tokens=0, tools_count=None, tool_calls=0,
                last_call=None, repeat=0, max_repeat=0, errors=0, stuck=None, t_last=None, iv=[])


def union_len(iv):
    """длина объединения интервалов: агенты шлют запросы параллельно (opencode — заголовок сессии), сумма > стенового времени"""
    tot, cur = 0.0, None
    for a, b in sorted(iv):
        if cur is None or a > cur[1]:
            if cur:
                tot += cur[1] - cur[0]
            cur = [a, b]
        else:
            cur[1] = max(cur[1], b)
    return tot + (cur[1] - cur[0] if cur else 0.0)


def last_tool_call(body):
    """Последний вызов инструмента ассистентом в истории запроса (OpenAI и Anthropic форматы) -> хэш имени+аргументов."""
    for m in reversed(body.get("messages") or []):
        if m.get("role") != "assistant":
            continue
        tc = m.get("tool_calls")
        if tc:
            f = tc[-1].get("function", {})
            return hashlib.md5((f.get("name", "") + str(f.get("arguments", ""))).encode()).hexdigest()
        c = m.get("content")
        if isinstance(c, list):
            for part in reversed(c):
                if isinstance(part, dict) and part.get("type") == "tool_use":
                    return hashlib.md5((part.get("name", "") + json.dumps(part.get("input"), sort_keys=True)).encode()).hexdigest()
        return None
    return None


def parse_usage(obj, rec):
    """Достаём цифры из ответа llama-server: timings (OpenAI-путь) или usage (оба пути)."""
    t = obj.get("timings") or {}
    if t:
        rec["prompt_n"] = t.get("prompt_n", rec.get("prompt_n")); rec["cache_n"] = t.get("cache_n", rec.get("cache_n"))
        rec["gen_n"] = t.get("predicted_n", rec.get("gen_n")); rec["prompt_ms"] = t.get("prompt_ms", rec.get("prompt_ms"))
        rec["gen_ms"] = t.get("predicted_ms", rec.get("gen_ms"))
    u = obj.get("usage") or (obj.get("message") or {}).get("usage") or {}
    if u:
        rec.setdefault("usage", {}).update({k: v for k, v in u.items() if isinstance(v, (int, float))})
    # первый токен ответа (часы): Anthropic-путь llama-server не отдаёт timings -> ввод = до первого токена, вывод = после (01.10)
    # out_text — видимый текст ответа (для разбора «готово»), до 3000 символов
    any_tok, text = False, ""
    if obj.get("type") == "content_block_delta":
        d = obj.get("delta") or {}
        text = d.get("text") or ""
        any_tok = bool(text or d.get("thinking") or d.get("partial_json"))
    elif obj.get("type") == "message":
        text = "".join(p.get("text", "") for p in obj.get("content") or [] if isinstance(p, dict))
        any_tok = True
    ch = obj.get("choices") or []
    if ch:
        m0 = ch[0].get("message") or ch[0].get("delta") or {}
        text = m0.get("content") or ""
        any_tok = bool(text or m0.get("reasoning_content") or m0.get("tool_calls"))
    if any_tok:
        rec.setdefault("t_first", time.time())
    if text and isinstance(text, str):
        rec["out_text"] = (rec.get("out_text", "") + text)[:3000]
    if ch:
        msg = ch[0].get("message") or ch[0].get("delta") or {}
        if msg.get("tool_calls"):
            rec["tool_calls_out"] = rec.get("tool_calls_out", 0) + (len(msg["tool_calls"]) if "message" in ch[0] else 0) or 1
    if obj.get("type") == "content_block_start" and (obj.get("content_block") or {}).get("type") == "tool_use":
        rec["tool_calls_out"] = rec.get("tool_calls_out", 0) + 1
    if obj.get("type") == "message" and any(isinstance(p, dict) and p.get("type") == "tool_use" for p in obj.get("content") or []):
        rec["tool_calls_out"] = sum(1 for p in obj["content"] if p.get("type") == "tool_use")


class H(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *a):
        pass

    def _json(self, code, obj):
        b = json.dumps(obj, ensure_ascii=False).encode()
        self.send_response(code); self.send_header("Content-Type", "application/json"); self.send_header("Content-Length", str(len(b)))
        self.end_headers(); self.wfile.write(b)

    def do_GET(self):
        if self.path.startswith("/_stats"):
            with LOCK:
                return self._json(200, STATS.get(RUN["id"], new_stats(RUN["id"])))
        self._proxy(b"")

    def do_POST(self):
        n = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(n) if n else b""
        if self.path == "/_run":
            cfg = json.loads(raw or b"{}")
            with LOCK:
                RUN.update(id=cfg["id"], max_requests=cfg.get("max_requests", 40), max_repeats=cfg.get("max_repeats", 3),
                           force=cfg.get("force") or {}, strip=cfg.get("strip") or [], prefix=cfg.get("prefix") or "")
                STATS[cfg["id"]] = new_stats(cfg["id"])
            return self._json(200, {"ok": True, "run": RUN})
        self._proxy(raw)

    def _proxy(self, raw):
        rid = RUN["id"]
        try:
            body = json.loads(raw) if raw else {}
        except json.JSONDecodeError:
            body = {}
        # Anthropic-путь: system списком блоков llama-server раскладывает в несколько system-сообщений, а шаблон Qwen требует одно
        # в начале («System message must be at the beginning», claude-code 30.09) -> склеиваем в одну строку
        if body and self.path.split("?")[0].endswith("/messages") and isinstance(body.get("system"), list):
            body["system"] = "\n\n".join(b.get("text", "") for b in body["system"] if isinstance(b, dict))
            raw = json.dumps(body).encode()
        # claude-code 2.1.285 кладёт role=system ВНУТРЬ messages. Ведущие system -> в общий system (шаблон Qwen: один system в начале);
        # system посреди переписки -> на месте, как user <system-reminder>. 01.10: раньше переносили ВСЕ наверх -> конец system менялся
        # каждый запрос, кэш застывал на ~15K и переписка пересчитывалась целиком (claude: кэш 70–76 % против 86–96 % у остальных).
        # Та же логика, что dispatcher/app.py compat().
        if body and self.path.split("?")[0].endswith("/messages") and any(m.get("role") == "system" for m in body.get("messages") or []):
            msgs = body["messages"]
            txt = lambda m: m["content"] if isinstance(m.get("content"), str) else "\n".join(b.get("text", "") for b in m.get("content") or [] if isinstance(b, dict))
            lead = 0
            while lead < len(msgs) and msgs[lead].get("role") == "system":
                lead += 1
            head = [txt(m) for m in msgs[:lead]]
            body["messages"] = [({"role": "user", "content": [{"type": "text", "text": f"<system-reminder>\n{txt(m)}\n</system-reminder>"}]}
                                 if m.get("role") == "system" else m) for m in msgs[lead:]]
            if head:
                body["system"] = "\n\n".join([body.get("system") or ""] + head).strip()
            raw = json.dumps(body).encode()
        # режим прогона одинаково для всех агентов: убрать их собственные поля рассуждения и подставить свои (force)
        if body and self.path.split("?")[0].endswith(("/chat/completions", "/messages")) and (RUN.get("force") or RUN.get("strip")):
            rec_strip = [k for k in RUN.get("strip", []) if k in body]
            for k in rec_strip:
                body.pop(k, None)
            for k, v in RUN.get("force", {}).items():
                body[k] = v
            raw = json.dumps(body).encode()
        # первое тело запроса каждого прогона (после правок) — для разбора промптов агентов; results/<набор>/meter/<id>.first.json
        if body and self.path.split("?")[0].endswith(("/chat/completions", "/messages")):
            fp = os.path.join(LOGDIR, f"{rid}.first.json")
            if not os.path.exists(fp):
                os.makedirs(LOGDIR, exist_ok=True); open(fp, "w").write(json.dumps(body, ensure_ascii=False, indent=1))
            # 01.10: последнее тело запроса = полная переписка прогона (что агент видел от инструментов, чем кончил) -> <id>.last.json
            if rid != "idle" and body.get("tools"):   # только рабочие запросы (служебные — заголовки, сводки — без инструментов)
                open(os.path.join(LOGDIR, f"{rid}.last.json"), "w").write(json.dumps(body, ensure_ascii=False, indent=1))
        rec = dict(t=time.time(), path=self.path, model=body.get("model"), stream=bool(body.get("stream")),
                   n_msgs=len(body.get("messages") or []), n_tools=len(body.get("tools") or []), req_bytes=len(raw))
        with LOCK:
            st = STATS.setdefault(rid, new_stats(rid))
            if self.path.split("?")[0].endswith(("/chat/completions", "/messages")):
                st["requests"] += 1
                call = last_tool_call(body)
                if call and call == st["last_call"]:
                    st["repeat"] += 1
                else:
                    st["repeat"] = 1 if call else 0
                st["last_call"] = call; st["max_repeat"] = max(st["max_repeat"], st["repeat"])
                if st["tools_count"] is None:
                    st["tools_count"] = rec["n_tools"]
                if st["requests"] > RUN["max_requests"]:
                    st["stuck"] = st["stuck"] or f"больше {RUN['max_requests']} запросов"
                elif st["repeat"] >= RUN["max_repeats"]:
                    st["stuck"] = st["stuck"] or f"один и тот же вызов {st['repeat']} раз подряд"
                stuck = st["stuck"]
            else:
                stuck = None
        if stuck:
            rec.update(status=429, stuck=stuck); self._log(rid, rec)
            return self._json(429, {"error": {"message": f"meter: прогон остановлен — {stuck}", "type": "meter_stop"}})
        t0 = time.time()
        try:
            c = http.client.HTTPConnection(*UP, timeout=3600)
            hdrs = {k: v for k, v in self.headers.items() if k.lower() not in ("host", "content-length", "connection", "accept-encoding")}
            c.request(self.command, RUN.get("prefix", "") + self.path, body=raw if raw else None, headers=hdrs)
            r = c.getresponse()
            self.send_response(r.status)
            ctype = r.getheader("Content-Type", "")
            is_sse = "text/event-stream" in ctype
            for k, v in r.getheaders():
                if k.lower() not in ("content-length", "transfer-encoding", "connection"):
                    self.send_header(k, v)
            if is_sse:
                self.send_header("Transfer-Encoding", "chunked"); self.end_headers()
                buf = b""
                while True:
                    chunk = r.read1(65536) if hasattr(r, "read1") else r.read(4096)
                    if not chunk:
                        break
                    self.wfile.write(b"%x\r\n%s\r\n" % (len(chunk), chunk)); self.wfile.flush()
                    buf += chunk
                    while b"\n" in buf:
                        line, buf = buf.split(b"\n", 1)
                        if line.startswith(b"data:") and line[5:].strip() not in (b"[DONE]", b""):
                            try:
                                parse_usage(json.loads(line[5:]), rec)
                            except Exception:
                                pass
                self.wfile.write(b"0\r\n\r\n"); self.wfile.flush()
            else:
                data = r.read()
                self.send_header("Content-Length", str(len(data))); self.end_headers(); self.wfile.write(data)
                try:
                    parse_usage(json.loads(data), rec)
                except Exception:
                    pass
            rec["status"] = r.status
        except Exception as e:
            rec["status"] = 502; rec["error"] = str(e)[:200]
            try:
                self._json(502, {"error": {"message": f"meter: {e}"}})
            except Exception:
                pass
        rec["sec"] = round(time.time() - t0, 3)
        if self.path.split("?")[0].endswith(("/chat/completions", "/messages")):
            u = rec.get("usage", {})
            p = rec.get("prompt_n")
            if p is None:   # Anthropic-путь без timings
                p = u.get("input_tokens", u.get("prompt_tokens")); rec["prompt_n"] = p
            if rec.get("gen_n") is None:
                rec["gen_n"] = u.get("output_tokens", u.get("completion_tokens"))
            if rec.get("cache_n") is None:
                rec["cache_n"] = u.get("cache_read_input_tokens")
            if rec.get("prompt_ms") is None and rec.get("t_first"):   # Anthropic-путь: время по часам счётчика
                rec["prompt_ms"] = round((rec["t_first"] - t0) * 1000, 1)
                rec["gen_ms"] = round((t0 + rec["sec"] - rec["t_first"]) * 1000, 1); rec["timing"] = "clock"
            rec.pop("t_first", None)
            with LOCK:
                st = STATS[rid]
                full = (p or 0) + (rec.get("cache_n") or 0)   # prompt_n llama-server — только непрочитанное из кэша; полный промпт = + cache_n
                st["prompt_tokens"] += p or 0; st["cached_tokens"] += rec.get("cache_n") or 0; st["gen_tokens"] += rec.get("gen_n") or 0
                st["prompt_ms"] += rec.get("prompt_ms") or 0; st["gen_ms"] += rec.get("gen_ms") or 0
                st["iv"].append((t0, t0 + rec["sec"])); st["wall_in_llm"] = round(union_len(st["iv"]), 2)
                st["max_prompt_tokens"] = max(st["max_prompt_tokens"], full)
                if st["first_prompt_tokens"] is None and rec["n_tools"]:
                    st["first_prompt_tokens"] = full
                st["tool_calls"] += rec.get("tool_calls_out", 0) or 0
                st["errors"] += rec["status"] >= 400
                st["t_last"] = time.time()
        self._log(rid, rec)

    def _log(self, rid, rec):
        os.makedirs(LOGDIR, exist_ok=True)
        with LOCK:
            open(os.path.join(LOGDIR, f"{rid}.jsonl"), "a").write(json.dumps(rec, ensure_ascii=False) + "\n")


if __name__ == "__main__":
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8089
    print(f"meter :{port} -> {UP[0]}:{UP[1]}, журнал {LOGDIR}", flush=True)
    ThreadingHTTPServer(("127.0.0.1", port), H).serve_forever()
