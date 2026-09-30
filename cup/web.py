"""ЦУП FUJION — веб v0 (фаза II). 127.0.0.1:7000, из Windows — http://localhost:7000 (проброс localhost WSL).
Данные — те же функции, что у cup (CLI). Запуск: ~/fujion/dispatcher/.venv/bin/python ~/fujion/cup/web.py"""
import asyncio, os, sys, time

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


@app.get("/api/status")
async def status():
    t, v = _cache["status"]
    if not v or time.time() - t > 8:                       # powershell из WSL медленный — не чаще раза в 8 с
        v = await asyncio.to_thread(cup.collect_status)
        _cache["status"] = (time.time(), v)
    return {"ts": time.time(), "items": v}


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


@app.post("/api/unload")
async def unload():
    await asyncio.to_thread(cup.get, cup.SWAP + "/unload", 30)
    return {"ok": True}


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="127.0.0.1", port=int(os.environ.get("CUP_PORT", 7000)), log_level="warning")
