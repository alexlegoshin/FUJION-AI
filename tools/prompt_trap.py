#!/usr/bin/env python3
"""Ловушка-модель: притворяется LLM-сервером (OpenAI /v1/chat/completions и Anthropic /v1/messages, поток и без),
сохраняет каждый запрос агента целиком и отвечает «OK». Нужна, чтобы измерить «вес» промпта агента без модели и GPU.
Запуск: prompt_trap.py <агент> [порт=8095]. Файлы: bench/results/prompts/<агент>_<N>.json
"""
import json, os, sys, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

AGENT = sys.argv[1] if len(sys.argv) > 1 else "unknown"
PORT = int(sys.argv[2]) if len(sys.argv) > 2 else 8095
OUT = "/home/phoenix/fujion/bench/results/prompts"
os.makedirs(OUT, exist_ok=True)
N = [0]


class H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _json(self, obj, code=200):
        b = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        self.wfile.write(b)

    def _sse(self, events):
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Cache-Control", "no-cache")
        self.end_headers()
        for ev, data in events:
            if ev:
                self.wfile.write(f"event: {ev}\n".encode())
            self.wfile.write(f"data: {data if isinstance(data, str) else json.dumps(data)}\n\n".encode())
            self.wfile.flush()

    def do_GET(self):
        if self.path.rstrip("/").endswith("/models"):
            return self._json({"object": "list", "data": [{"id": "trap", "object": "model", "owned_by": "fujion"}]})
        self._json({"ok": True})

    def do_POST(self):
        body = self.rfile.read(int(self.headers.get("Content-Length", 0)) or 0)
        try:
            req = json.loads(body or b"{}")
        except Exception:
            req = {"_raw": body.decode(errors="ignore")}
        N[0] += 1
        rec = {"agent": AGENT, "n": N[0], "time": time.strftime("%Y-%m-%dT%H:%M:%S"), "path": self.path,
               "headers": {k: v for k, v in self.headers.items() if k.lower() not in ("authorization", "x-api-key")}, "request": req}
        with open(os.path.join(OUT, f"{AGENT}_{N[0]:03d}.json"), "w", encoding="utf-8") as f:
            json.dump(rec, f, ensure_ascii=False, indent=1)
        stream = bool(req.get("stream"))
        if "/messages" in self.path:  # Anthropic
            msg = {"id": "msg_trap", "type": "message", "role": "assistant", "model": req.get("model", "trap"),
                   "content": [{"type": "text", "text": "OK"}], "stop_reason": "end_turn", "stop_sequence": None,
                   "usage": {"input_tokens": 1, "output_tokens": 1}}
            if not stream:
                return self._json(msg)
            m0 = dict(msg, content=[], stop_reason=None)
            return self._sse([("message_start", {"type": "message_start", "message": m0}),
                              ("content_block_start", {"type": "content_block_start", "index": 0, "content_block": {"type": "text", "text": ""}}),
                              ("content_block_delta", {"type": "content_block_delta", "index": 0, "delta": {"type": "text_delta", "text": "OK"}}),
                              ("content_block_stop", {"type": "content_block_stop", "index": 0}),
                              ("message_delta", {"type": "message_delta", "delta": {"stop_reason": "end_turn", "stop_sequence": None}, "usage": {"output_tokens": 1}}),
                              ("message_stop", {"type": "message_stop"})])
        base = {"id": "chatcmpl-trap", "created": int(time.time()), "model": req.get("model", "trap")}
        if not stream:
            return self._json(dict(base, object="chat.completion", choices=[{"index": 0, "message": {"role": "assistant", "content": "OK"}, "finish_reason": "stop"}],
                                   usage={"prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2}))
        ch = dict(base, object="chat.completion.chunk")
        self._sse([(None, dict(ch, choices=[{"index": 0, "delta": {"role": "assistant", "content": "OK"}, "finish_reason": None}])),
                   (None, dict(ch, choices=[{"index": 0, "delta": {}, "finish_reason": "stop"}], usage={"prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2})),
                   (None, "[DONE]")])


if __name__ == "__main__":
    print(f"ловушка для «{AGENT}» на 127.0.0.1:{PORT}, запросы -> {OUT}", flush=True)
    ThreadingHTTPServer(("127.0.0.1", PORT), H).serve_forever()
