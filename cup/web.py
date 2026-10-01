"""ЦУП FUJION — веб v0 (фаза II). 127.0.0.1:7000, из Windows — http://localhost:7000 (проброс localhost WSL).
Данные — те же функции, что у cup (CLI). Запуск: ~/fujion/dispatcher/.venv/bin/python ~/fujion/cup/web.py"""
import asyncio, json, os, sys, time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cup  # noqa: E402
from fastapi import FastAPI, Request  # noqa: E402
from fastapi.responses import FileResponse, JSONResponse  # noqa: E402

app = FastAPI(title="ЦУП FUJION", docs_url=None, redoc_url=None)
HERE = os.path.dirname(os.path.abspath(__file__))
_cache = {"status": (0, None)}


@app.get("/")
async def index():
    return FileResponse(os.path.join(HERE, "static", "index.html"), headers={"Cache-Control": "no-store"})


@app.get("/work")
async def work():
    """01.10: пульт снова одностраничный — старый адрес ведёт на главную"""
    from fastapi.responses import RedirectResponse
    return RedirectResponse("/")


@app.get("/api/status")
async def status():
    t, v = _cache["status"]
    if not v or time.time() - t > 8:                       # powershell из WSL медленный — не чаще раза в 8 с
        v = await asyncio.to_thread(cup.collect_status)
        _cache["status"] = (time.time(), v)
    return {"ts": time.time(), "items": [i for i in v if i.get("name") not in ("стенд", "счётчик стенда")]}   # стенд — инструмент разработки, не пульта


@app.get("/api/models")
async def models():
    return await asyncio.to_thread(cup.models_data)


@app.get("/api/bench")
async def bench(name: str | None = None):
    return await asyncio.to_thread(cup.bench_data, name)


@app.get("/api/log")
async def log(n: int = 40):
    return await asyncio.to_thread(cup.log_data, n)


@app.post("/api/load")
async def load(request: Request):
    m = (await request.json()).get("model")
    ids = [x["id"] for x in cup.models_data()]
    if m not in ids:
        return JSONResponse({"error": f"нет профиля {m}"}, status_code=400)
    t0 = time.time()
    await asyncio.to_thread(cup.load, m)
    return {"ok": True, "model": m, "sec": round(time.time() - t0)}


BRIDGE = "http://127.0.0.1:7010"


@app.get("/api/bridge")
async def bridge_state():
    p = await asyncio.to_thread(cup.get, BRIDGE + "/pending", 2)
    h = await asyncio.to_thread(cup.get, BRIDGE + "/history?n=15", 2)
    return {"up": p is not None, "pending": p or [], "history": h or []}


@app.post("/api/bridge/decide/{iid}")
async def bridge_decide(iid: str, request: Request):
    d = (await request.json()).get("decision")
    if d not in ("allow", "allow_session", "deny"):
        return JSONResponse({"error": "decision"}, status_code=400)
    import urllib.request
    req = urllib.request.Request(f"{BRIDGE}/decide/{iid}", json.dumps({"decision": d}).encode(), {"Content-Type": "application/json"}, method="POST")
    try:
        await asyncio.to_thread(lambda: urllib.request.urlopen(req, timeout=5).read())
        return {"ok": True}
    except Exception as e:
        return JSONResponse({"error": str(e)}, status_code=502)


@app.post("/api/unload")
async def unload():
    await asyncio.to_thread(cup.get, cup.SWAP + "/unload", 30)
    return {"ok": True}


# ---------------------------------------------------------------- Диспетчер (01.10): консоль, сессии, лестница, оценки, консультант
import httpx  # noqa: E402
from fastapi.responses import StreamingResponse  # noqa: E402

DISP = "http://127.0.0.1:8090"
HC = httpx.AsyncClient(timeout=httpx.Timeout(3600, connect=5))
ADMIN_OK = {"state", "log", "ladder", "ratings", "consults", "rate", "pin", "estimate", "consult", "consult/run", "unload"}


@app.api_route("/api/d/{path:path}", methods=["GET", "POST"])
async def disp(path: str, request: Request):
    """прокси к служебному API Диспетчера (только перечисленные пути + consult/<id>)"""
    if path not in ADMIN_OK and not (path.startswith("consult/") and path.split("/")[1].isdigit()):
        return JSONResponse({"error": "нет такого"}, status_code=404)
    try:
        r = await HC.request(request.method, f"{DISP}/admin/{path}", params=dict(request.query_params),
                             content=await request.body() or None, headers={"Content-Type": "application/json"}, timeout=120)
        return JSONResponse(r.json(), status_code=r.status_code)
    except Exception as e:
        return JSONResponse({"error": f"Диспетчер недоступен: {e}"}, status_code=502)


@app.post("/api/chat/{sid}")
async def chat(sid: str, request: Request):
    """консоль ЦУП → Диспетчер /a/cup/<sid>/v1 (поток SSE как есть): модель auto, эскалация — по кнопкам оценки"""
    body = await request.json()
    body.update(stream=True, model=body.get("model") or "auto")

    async def gen():
        try:
            async with HC.stream("POST", f"{DISP}/a/cup/{sid}/v1/chat/completions", json=body) as r:
                async for chunk in r.aiter_raw():
                    yield chunk
        except Exception as e:
            yield ("data: " + json.dumps({"error": {"message": f"Диспетчер недоступен: {e}"}}, ensure_ascii=False) + "\n\n").encode()
    return StreamingResponse(gen(), media_type="text/event-stream", headers={"Cache-Control": "no-cache"})


import re  # noqa: E402
import subprocess  # noqa: E402
import yaml  # noqa: E402

AGENT_NAMES = ("opencode", "hermes", "kimi", "prime", "claude")


def agents_cfg():
    return yaml.safe_load(open(os.path.join(HERE, "agents.yaml"), encoding="utf-8"))


@app.post("/api/agent/suggest")
async def agent_suggest(request: Request):
    """подсказка агента по описанию задачи (cup/agents.yaml) — решает человек"""
    text = ((await request.json()).get("text") or "").lower()
    c = agents_cfg()
    for r in c.get("rules") or []:
        hit = next((w for w in r["words"] if w in text), None)
        if hit:
            return {"agent": r["agent"], "why": f"по слову «{hit}»", "agents": c["agents"]}
    return {"agent": c.get("default", "claude"), "why": "по умолчанию", "agents": c["agents"]}


@app.post("/api/agent/start")
async def agent_start(request: Request):
    """открыть окно терминала Windows с агентом в песочнице: cup agent <агент> <проект> (проект — папка в E:\\Documents\\Agents)"""
    j = await request.json()
    a, p = j.get("agent"), (j.get("project") or "scratch").strip()
    if a not in AGENT_NAMES or not re.fullmatch(r"[\w.\- ]{1,60}", p):
        return JSONResponse({"error": "агент из списка, проект — имя папки (буквы, цифры, . _ -)"}, status_code=400)
    cmd = ["/mnt/c/Windows/System32/cmd.exe", "/c", "start", f"FUJION {a} · {p}", "C:\\Windows\\System32\\wsl.exe", "-d", "Ubuntu-24.04",
           "-u", "phoenix", "--", "bash", "-lc", f"cup agent {a} '{p}'; echo; read -p 'Агент завершён — Enter, чтобы закрыть окно'"]
    try:
        subprocess.Popen(cmd, cwd="/mnt/c/Windows", stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return {"ok": True, "agent": a, "project": p}
    except Exception as e:
        return JSONResponse({"error": str(e)}, status_code=500)


import media  # noqa: E402  (фото и видео: ComfyUI)


@app.get("/api/media")
async def media_state():
    return {"running": await asyncio.to_thread(media.running), "kinds": media.KINDS}


@app.post("/api/media/start")
async def media_start():
    return {"state": await asyncio.to_thread(media.start)}


@app.post("/api/media/stop")
async def media_stop():
    return {"state": await asyncio.to_thread(media.stop)}


@app.post("/api/media/gen")
async def media_gen(request: Request):
    j = await request.json()
    if j.get("kind") not in media.KINDS or not (j.get("prompt") or "").strip():
        return JSONResponse({"error": "нужны вид и описание"}, status_code=400)
    if not await asyncio.to_thread(media.running):
        return JSONResponse({"error": "ComfyUI не запущен — нажми «Запустить»"}, status_code=409)
    try:
        return {"id": await asyncio.to_thread(media.submit, j["kind"], j["prompt"].strip())}
    except Exception as e:
        return JSONResponse({"error": str(e)[:300]}, status_code=500)


@app.get("/api/media/job/{pid}")
async def media_job(pid: str):
    try:
        return await asyncio.to_thread(media.job, pid)
    except Exception as e:
        return {"state": "error", "error": str(e)[:300]}


@app.get("/api/media/file")
async def media_file(path: str):
    if not media.allowed_file(path):
        return JSONResponse({"error": "нет такого файла"}, status_code=404)
    return FileResponse(path)


@app.get("/api/events")
async def events():
    async def gen():
        try:
            async with HC.stream("GET", f"{DISP}/admin/events", timeout=None) as r:
                async for chunk in r.aiter_raw():
                    yield chunk
        except Exception:
            yield b": dispatcher down\n\n"
    return StreamingResponse(gen(), media_type="text/event-stream", headers={"Cache-Control": "no-cache"})


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="127.0.0.1", port=int(os.environ.get("CUP_PORT", 7000)), log_level="warning")
