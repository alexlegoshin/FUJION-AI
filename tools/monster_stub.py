#!/usr/bin/env python3
"""Заглушка ночного монстра (09.10, просьба Алексея: проверить стыки агент ↔ консультант, не гоняя настоящий монстр часами).

Запускается llama-swap'ом ВМЕСТО llama-server в профиле monster (порт ${PORT}); ведёт себя только так, как настоящий монстр вёл себя
08.10 (консультации №1–3, журнал консультаций + блокнот), во времени, сжатом в scale раз:
- загрузка 270 с (/health = 503 «Loading model», как у llama-server; живьём 2.3–4.5 мин);
- чтение промпта ~5.3 ток/с (1590 ток. ≈ 5 мин), вывод ~0.07 ток/с (788 ток. итога ≈ 2.5 ч), один слот (-np 1): второй запрос ждёт;
- с инструментами — сначала 3 просмотра (№3: 3 просмотра, потом итог), итог тремя разделами Markdown по-русски;
- без инструментов — итог; сценарий textcall: вместо итога вызов read_file ТЕКСТОМ (№1, дословно);
- сценарий crash: процесс умирает посреди генерации (№2: llama-swap «proxy error: EOF», консультации — «upstream 502: »);
- клиент отключился — генерация прекращается (llama-server проверяет соединение между токенами).
Формат ответа — снят с настоящего llama-server той же сборки (b1-2145525) 09.10.
ЧТО НЕ ВИДЕЛ (придумано, помечено): какие именно файлы монстр смотрел — заглушка берёт list_dir → read_file первого файла →
transcript/grep. Текст итога — шаблон, не мысль.

Управление на лету: /tmp/monster_stub.json {"scale": 0.015, "scenario": "normal|textcall|crash", "views": 3, "answer_tokens": 788,
"load_s": 270, "prompt_tps": 5.3, "gen_tps": 0.07}. Журнал: /tmp/monster_stub.log."""
import json, os, random, select, socket, string, sys, threading, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

CTL = "/tmp/monster_stub.json"
LOG = "/tmp/monster_stub.log"
DEF = {"scale": 0.015, "scenario": "normal", "views": 3, "answer_tokens": 788, "load_s": 270, "prompt_tps": 5.3, "gen_tps": 0.07}
T0 = time.time()
SLOT = threading.Lock()                 # -np 1
STATE = {"prev_prompt": "", "processing": False, "n_prompt": 0, "n_done": 0, "n_decoded": 0}
TEXTCALL = "<tool_call>\n<function=read_file>\n<parameter=path>\nindex.html\n</parameter>\n</function>\n</tool_call>"   # №1, дословно


def ctl():
    c = dict(DEF)
    try:
        c.update(json.load(open(CTL)))
    except Exception:
        pass
    return c


def log(s):
    with open(LOG, "a", encoding="utf-8") as f:
        f.write(f"{time.strftime('%H:%M:%S')} {s}\n")


def ntok(text):
    return max(1, int(len(text) / 2.6))          # 08.10: вопрос №3 (~4 тыс. символов с системой) ≈ 1590 ток.


def rid(n=32):
    return "".join(random.choice(string.ascii_letters + string.digits) for _ in range(n))


class H(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *a):
        pass

    def send_json(self, code, obj):
        b = json.dumps(obj, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        self.wfile.write(b)

    def loading(self):
        c = ctl()
        return time.time() - T0 < c["load_s"] * c["scale"]

    def do_GET(self):
        if self.path.startswith("/health"):
            if self.loading():
                return self.send_json(503, {"error": {"code": 503, "message": "Loading model", "type": "unavailable_error"}})
            return self.send_json(200, {"status": "ok"})
        if self.path.startswith("/v1/models"):
            return self.send_json(200, {"object": "list", "data": [{"id": "monster-stub", "object": "model"}]})
        if self.path.startswith("/slots"):
            return self.send_json(200, [{"id": 0, "is_processing": STATE["processing"], "n_prompt_tokens": STATE["n_prompt"],
                                         "n_prompt_tokens_processed": STATE["n_done"], "next_token": [{"n_decoded": STATE["n_decoded"]}]}])
        self.send_json(404, {"error": "нет"})

    def gone(self):
        """клиент отключился? (llama-server бросает генерацию между токенами)"""
        try:
            r, _, _ = select.select([self.connection], [], [], 0)
            return bool(r) and self.connection.recv(1, socket.MSG_PEEK) == b""
        except Exception:
            return True

    def wait(self, sec, what):
        end = time.time() + sec
        while time.time() < end:
            if self.gone():
                log(f"клиент отключился ({what}) — бросаю")
                return False
            time.sleep(min(0.5, max(0, end - time.time())))
        return True

    def do_POST(self):
        if not self.path.startswith("/v1/chat/completions"):
            return self.send_json(404, {"error": "нет"})
        if self.loading():
            return self.send_json(503, {"error": {"code": 503, "message": "Loading model", "type": "unavailable_error"}})
        body = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"{}")
        c = ctl()
        with SLOT:
            return self.answer(body, c)

    def answer(self, body, c):
        msgs = body.get("messages") or []
        prompt = json.dumps(msgs, ensure_ascii=False) + json.dumps(body.get("tools") or [], ensure_ascii=False)
        pref = os.path.commonprefix([prompt, STATE["prev_prompt"]])
        cache_n, total = ntok(pref) if pref else 0, ntok(prompt)
        new = max(1, total - cache_n)
        tools = {(t.get("function") or {}).get("name") for t in body.get("tools") or []}
        seen = [m for m in msgs if m.get("role") == "tool"]
        views_done = sum(1 for m in msgs if m.get("role") == "assistant" and m.get("tool_calls"))
        log(f"запрос: сообщений {len(msgs)}, инструментов {len(tools)}, просмотров было {views_done}, промпт {total} ток. (кэш {cache_n}), "
            f"max_tokens {body.get('max_tokens')}, сценарий {c['scenario']}")
        STATE.update(processing=True, n_prompt=total, n_done=cache_n, n_decoded=0)
        try:
            t_p = new / c["prompt_tps"] * c["scale"]
            if not self.wait(t_p, "чтение промпта"):
                return
            STATE.update(n_done=total)
            call = None
            if tools and views_done < c["views"]:
                if views_done == 0 and "list_dir" in tools:
                    call = ("list_dir", {"path": "."})
                elif views_done == 1 and "read_file" in tools:
                    files = [x for x in (seen[-1].get("content") or "").splitlines() if x and not x.endswith("/")] if seen else []
                    call = ("read_file", {"path": files[0] if files else "README.md", "start": 1, "lines": 200})
                elif "transcript" in tools:
                    call = ("transcript", {"start": 1, "lines": 200})
                else:
                    call = ("grep", {"pattern": "TODO|FIXME", "path": "."})
            if call:
                out_n = 30
                text = ""
            elif c["scenario"] == "textcall":
                text = TEXTCALL; out_n = 51        # №1: 51 токен
            else:
                files = [json.loads(m["tool_calls"][0]["function"]["arguments"]).get("path") for m in msgs
                         if m.get("role") == "assistant" and m.get("tool_calls")]
                body_txt = ("### 1. Диагноз\n[заглушка монстра] Посмотрел: " + ", ".join(str(f) for f in files if f) + ".\n\n"
                            "### 2. План\n1. Шаг первый.\n2. Шаг второй.\n\n### 3. Риски\n* Проверить после правки.\n")
                out_n = c["answer_tokens"]
                text = body_txt + "\n" + ("Подробность. " * max(0, int(out_n * 2.6 / 13) - 20))
            limit = int(body.get("max_tokens") or 2048)
            finish = "tool_calls" if call else "stop"
            if not call and out_n > limit:
                out_n, text, finish = limit, text[:int(limit * 2.6)], "length"
            t_g = out_n / c["gen_tps"] * c["scale"]
            if c["scenario"] == "crash" and not call:
                self.wait(t_g / 3, "генерация")
                log("сценарий crash — процесс умирает посреди генерации (как №2)")
                os._exit(1)
            step = max(0.5, t_g / 20)
            t_end = time.time() + t_g
            while time.time() < t_end:
                if not self.wait(min(step, t_end - time.time()), "генерация"):
                    return
                STATE["n_decoded"] = int(out_n * (1 - max(0, t_end - time.time()) / t_g))
            STATE["prev_prompt"] = prompt
            msg = {"role": "assistant", "content": text}
            if call:
                msg["tool_calls"] = [{"type": "function", "function": {"name": call[0], "arguments": json.dumps(call[1], ensure_ascii=False)}, "id": rid()}]
            tm = {"cache_n": cache_n, "prompt_n": new, "prompt_ms": t_p * 1000 / c["scale"], "predicted_n": out_n,
                  "predicted_ms": t_g * 1000 / c["scale"], "predicted_per_second": c["gen_tps"], "prompt_per_second": c["prompt_tps"]}
            log(f"ответ: {'вызов ' + call[0] if call else 'итог'} {out_n} ток., finish={finish}, {t_p + t_g:.0f} с (≈ {(t_p + t_g) / c['scale'] / 60:.0f} мин живьём)")
            self.send_json(200, {"choices": [{"finish_reason": finish, "index": 0, "message": msg}], "created": int(time.time()),
                                 "model": "monster-stub", "system_fingerprint": "b1-2145525", "object": "chat.completion",
                                 "usage": {"completion_tokens": out_n, "prompt_tokens": total, "total_tokens": total + out_n,
                                           "prompt_tokens_details": {"cached_tokens": cache_n}},
                                 "id": "chatcmpl-" + rid(), "timings": tm})
        finally:
            STATE.update(processing=False)


if __name__ == "__main__":
    port = int(sys.argv[sys.argv.index("--port") + 1]) if "--port" in sys.argv else 5899
    log(f"старт заглушки на :{port}, {ctl()}")
    ThreadingHTTPServer(("127.0.0.1", port), H).serve_forever()
