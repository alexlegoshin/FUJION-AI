"""Фальшивый llama-swap для тестов Диспетчера (ТЗ §16): /running, /v1/models, chat (обычный/поток, задержка, ошибка), /v1/messages."""
import asyncio, json, os

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, StreamingResponse

app = FastAPI()
LAST = {}
STATE = {"running": os.environ.get("FAKE_RUNNING", ""), "events": []}   # как llama-swap: загружена та, что спросили последней


def ev(kind, model):
    import time
    STATE["events"].append([kind, model, time.monotonic()])


@app.get("/unload")
async def unload():
    ev("unload", STATE["running"]); STATE["running"] = ""
    return {"ok": True}


@app.get("/_events")
async def events():
    return STATE["events"]
MODELS = ["omni-q6", "omni-q6x2", "omni-q4", "omni-q4x2", "gen", "monster", "free-qwen", "free-gemma"]
TIMINGS = {"prompt_n": 120, "cache_n": 900, "predicted_n": 3, "prompt_ms": 50.0, "predicted_ms": 30.0}


@app.get("/running")
async def running():
    m = STATE["running"]
    return {"running": [{"model": m, "state": "ready"}] if m else []}


@app.get("/v1/models")
async def models():
    return {"object": "list", "data": [{"id": m, "object": "model"} for m in MODELS]}


@app.get("/_last")
async def last():
    return LAST


@app.post("/v1/chat/completions")
async def chat(request: Request):
    body = await request.json(); LAST.clear(); LAST.update(body)
    delay = float(request.headers.get("x-fake-delay", 0))
    if body.get("model") == "boom":
        return JSONResponse({"error": {"message": "fake upstream failure"}}, status_code=500)
    STATE["running"] = body.get("model", ""); ev("start", body.get("model"))
    if not body.get("stream"):
        await asyncio.sleep(delay)
        ev("end", body.get("model"))
        return {"object": "chat.completion", "model": body["model"], "timings": TIMINGS,
                "choices": [{"index": 0, "message": {"role": "assistant", "content": "ok"}, "finish_reason": "stop"}]}

    async def gen():
        await asyncio.sleep(delay)
        for w in ("раз", "два", "три"):
            yield f'data: {json.dumps({"choices": [{"delta": {"content": w}}]}, ensure_ascii=False)}\n\n'.encode()
        yield f'data: {json.dumps({"choices": [{"delta": {}, "finish_reason": "stop"}], "timings": TIMINGS})}\n\n'.encode()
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
