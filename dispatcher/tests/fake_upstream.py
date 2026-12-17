"""Фальшивый llama-swap для тестов Диспетчера (ТЗ §16): /running, /v1/models, chat (обычный/поток, задержка, ошибка), /v1/messages."""
import asyncio, json, os

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, Response, StreamingResponse

app = FastAPI()
LAST = {}
STATE = {"running": os.environ.get("FAKE_RUNNING", ""), "events": []}   # как llama-swap: загружена та, что спросили последней


def ev(kind, model, extra=None):
    import time
    STATE["events"].append([kind, model, time.monotonic(), extra or {}])


def fake_reply(body):
    """поведение «модели» для тестов эскалации: FAKE_ESCALATE в последнем user → вызов escalate; после «Рано» → нормальный ответ"""
    msgs = body.get("messages") or []
    last = msgs[-1] if msgs else {}
    txt = lambda c: c if isinstance(c, str) else " ".join(b.get("text", "") or str(b.get("content", "")) for b in (c or []) if isinstance(b, dict))
    last_user = next((txt(m.get("content")) for m in reversed(msgs) if m.get("role") == "user"), "")
    if body.get("model") == "monster":                 # ночной консультант: сначала смотрит папку, потом итог
        if last.get("role") != "tool" and body.get("tools"):
            return {"tool": ("list_dir", '{"path": "."}')}
        if not body.get("tools") and not str(last.get("content", "")).startswith("Просмотры файлов закончились"):
            # 08.10: как настоящий монстр — инструменты убрали, а о конце просмотров не сказали: «зовёт» инструмент текстом
            return {"content": "<tool_call>\n<function=read_file>\n<parameter=path>\nindex.html\n</parameter>\n</function>\n</tool_call>"}
        seen = next((m.get("content", "") for m in reversed(msgs) if m.get("role") == "tool"), "")
        return {"content": "1. Диагноз: x\n2. План: y\n3. Риски: z\nВидел: " + str(seen)[:200]}
    if body.get("response_format"):                    # оценка-совет (B3): строгий JSON
        return {"content": json.dumps({"difficulty": 3, "context": "small", "reasoning": False, "type": "write"})}
    if last.get("role") == "tool" and str(last.get("content", "")).startswith("Рано"):
        return {"content": "ok после рано"}
    if body.get("model") == "gen":
        return {"content": "ok-gen"}
    if "FAKE_ESCALATE" in last_user and body.get("tools"):
        return {"tool": ("escalate", '{"tried":"всё","stuck":"тут"}')}
    return {"content": "ok"}


@app.get("/unload")
async def unload():
    ev("unload", STATE["running"]); STATE["running"] = ""
    STATE["unloads"] = STATE.get("unloads", 0) + 1     # 09.10: как llama-swap — идущие ответы обрываются (поток без [DONE], ждавший — 502)
    return {"ok": True}


@app.get("/_events")
async def events():
    return STATE["events"]


SLOW = {}   # 08.10: задержка по имени модели (запросы без заголовка x-fake-delay — например, ночной консультант)


@app.get("/_slow")
async def slow(model: str, sec: float = 0):
    SLOW[model] = sec
    return SLOW


DRIP = {}   # 08.10: модель «пишет» медленно — N кусков потока с паузой (длинная генерация)


@app.get("/_drip")
async def drip(model: str, sec: float = 0, n: int = 10):
    DRIP[model] = (sec, n)
    return DRIP
MODELS = json.loads(os.environ.get("FAKE_MODELS", '["omni-q4", "omni-q4x2", "gen", "inkling-mini", "monster", "free-qwen", "free-gemma"]'))
TIMINGS = {"prompt_n": 120, "cache_n": 900, "predicted_n": 3, "prompt_ms": 50.0, "predicted_ms": 30.0}


@app.get("/running")
async def running():
    m = STATE["running"]
    tr = STATE.get("transient")      # 09.10: модель в смене (stopping/starting) — как llama-swap посреди переключения
    return {"running": ([{"model": m, "state": "ready"}] if m else []) + ([tr] if tr else [])}


@app.get("/_transient")
async def transient(model: str, state: str = "stopping", sec: float = 2):
    STATE["transient"] = {"model": model, "state": state}

    async def clear():
        await asyncio.sleep(sec); STATE["transient"] = None
    asyncio.create_task(clear())
    return {"ok": True}


@app.get("/v1/models")
async def models():
    return {"object": "list", "data": [{"id": m, "object": "model"} for m in MODELS]}


@app.get("/_last")
async def last():
    return LAST


@app.post("/v1/chat/completions")
async def chat(request: Request):
    body = await request.json()
    if ((body.get("response_format") or {}).get("json_schema") or {}).get("name") == "step_triage":   # оценка шага (01.10)
        ev("triage", body.get("model"), {"text": body["messages"][0]["content"][-400:]})
        j = {"types": ["bugfix", "tests"], "complexity": 4, "context": 3, "reasoning": 4, "steps": 4, "knowledge": 2,
             "ambiguity": 2, "risk": 3, "external": 1, "verify": 2, "note": "починить тест"}
        return {"object": "chat.completion", "model": body["model"], "timings": TIMINGS,
                "choices": [{"index": 0, "message": {"role": "assistant", "content": json.dumps(j)}, "finish_reason": "stop"}]}
    LAST.clear(); LAST.update(body)
    delay = float(request.headers.get("x-fake-delay", 0)) or SLOW.get(body.get("model"), 0)
    if body.get("model") == "boom":
        return JSONResponse({"error": {"message": "fake upstream failure"}}, status_code=500)
    think = (body.get("chat_template_kwargs") or {}).get("enable_thinking") is True
    note = any("[FUJION]" in str(m.get("content", "")) for m in body.get("messages") or [] if m.get("role") == "system")
    STATE["running"] = body.get("model", ""); ev("start", body.get("model"), {"think": think, "note": note, "tools": [((t.get("function") or {}).get("name")) for t in body.get("tools") or []]})
    rep = fake_reply(body)
    u0 = STATE.get("unloads", 0)
    if not body.get("stream"):
        await asyncio.sleep(delay)
        if STATE.get("unloads", 0) != u0:
            ev("end", body.get("model"))
            return Response(b"", status_code=502)
        ev("end", body.get("model"))
        msg = {"role": "assistant", "content": rep.get("content", "")}
        if "tool" in rep:
            msg["tool_calls"] = [{"id": "call_esc", "type": "function", "function": {"name": rep["tool"][0], "arguments": rep["tool"][1]}}]
        return {"object": "chat.completion", "model": body["model"], "timings": TIMINGS,
                "choices": [{"index": 0, "message": msg, "finish_reason": "tool_calls" if "tool" in rep else "stop"}]}

    async def gen():
        await asyncio.sleep(delay)
        if "tool" in rep:
            yield f'data: {json.dumps({"choices": [{"delta": {"tool_calls": [{"index": 0, "id": "call_esc", "function": {"name": rep["tool"][0], "arguments": ""}}]}}]})}\n\n'.encode()
            yield f'data: {json.dumps({"choices": [{"delta": {"tool_calls": [{"index": 0, "function": {"arguments": rep["tool"][1]}}]}}]}, ensure_ascii=False)}\n\n'.encode()
        elif rep["content"] != "ok":
            yield f'data: {json.dumps({"choices": [{"delta": {"content": rep["content"]}}]}, ensure_ascii=False)}\n\n'.encode()
        elif body.get("model") in DRIP and DRIP[body["model"]][0] > 0:
            sec, n = DRIP[body["model"]]
            for i in range(n):
                await asyncio.sleep(sec)
                if STATE.get("unloads", 0) != u0:
                    ev("end", body.get("model")); return
                yield f'data: {json.dumps({"choices": [{"delta": {"content": f"слово{i} "}}]}, ensure_ascii=False)}\n\n'.encode()
        else:
            for w in ("раз", "два", "три"):
                yield f'data: {json.dumps({"choices": [{"delta": {"content": w}}]}, ensure_ascii=False)}\n\n'.encode()
        await asyncio.sleep(float(request.headers.get("x-fake-final-delay", 0)))
        yield f'data: {json.dumps({"choices": [{"delta": {}, "finish_reason": "stop"}], "timings": TIMINGS})}\n\n'.encode()
        await asyncio.sleep(float(request.headers.get("x-fake-tail-delay", 0)))
        yield b"data: [DONE]\n\n"
        ev("end", body.get("model"))
    return StreamingResponse(gen(), media_type="text/event-stream")


@app.post("/v1/messages")
async def messages(request: Request):
    body = await request.json(); LAST.clear(); LAST.update(body)
    if any(m.get("role") == "system" for m in body.get("messages", [])) or isinstance(body.get("system"), list):
        return JSONResponse({"error": {"message": "System message must be at the beginning"}}, status_code=500)   # как шаблон Qwen
    return {"type": "message", "role": "assistant", "content": [{"type": "text", "text": "ok"}], "stop_reason": "end_turn",
            "usage": {"input_tokens": 77, "output_tokens": 2, "cache_read_input_tokens": 500}}


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="127.0.0.1", port=int(os.environ.get("FAKE_PORT", 18080)), log_level="warning")
