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


STICKY = ("TITAN X", "FX-8320", "RAM Windows")   # 01.10: не пропадают, если опрос не успел — последнее значение с возрастом
_last = {}


@app.get("/api/status")
async def status():
    t, v = _cache["status"]
    if not v or time.time() - t > 8:                       # powershell из WSL медленный — не чаще раза в 8 с
        v = await asyncio.to_thread(cup.collect_status)
        _cache["status"] = (time.time(), v)
    items = [dict(i) for i in v if i.get("name") not in ("стенд", "счётчик стенда")]   # стенд — инструмент разработки, не пульта
    now, names = time.time(), {i["name"] for i in items}
    for i in items:
        if i["name"] in STICKY:
            _last[i["name"]] = (now, dict(i))
    for n in STICKY:
        if n not in names and n in _last:
            ts, it = _last[n]
            it["text"] += f" · {now - ts:.0f} с назад"; it["stale"] = True
            items.append(it)
    order = ["WSL", "FX-8320", "TITAN X", "RAM Windows", "RAM WSL", "сторож", "диск моделей", "llama-swap", "Диспетчер", "Offline-папка"]
    items.sort(key=lambda i: order.index(i["name"]) if i["name"] in order else 99)
    return {"ts": now, "items": items}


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
    if cup.LOADING:      # проверка и отметка без await между ними — двойной клик не пройдёт
        return JSONResponse({"error": f"уже грузится {cup.LOADING['model']} — дождись, иначе загрузки перебьют друг друга"}, status_code=409)
    cup.LOADING.update(model=m, ts=time.time())
    try:
        data = await asyncio.to_thread(cup.models_data)
        if m not in [x["id"] for x in data]:
            return JSONResponse({"error": f"нет профиля {m}"}, status_code=400)
        busy = next((x["id"] for x in data if x["loading"] and x["id"] != m), None)    # грузит Диспетчер (запрос агента)
        if busy:
            return JSONResponse({"error": f"уже грузится {busy} — дождись, иначе загрузки перебьют друг друга"}, status_code=409)
        t0 = time.time()
        err = await asyncio.to_thread(cup._load, m)
    finally:
        cup.LOADING.clear()
    if err:
        return JSONResponse({"error": f"{err} — загрузку перебил другой запрос или выгрузка, попробуй ещё раз"}, status_code=502)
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
ADMIN_OK = {"state", "log", "ladder", "ratings", "consults", "rate", "pin", "estimate", "consult", "consult/run", "unload", "transcript",
            "consult/settings", "consult/drain", "consult/cancel", "consult/edit",
            "settings", "rung", "step/rate", "steps", "steps/scales"}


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
import registry  # noqa: E402  (реестр: чаты и запуски агентов — «Продолжить» одной кнопкой)

AGENT_NAMES = ("opencode", "hermes", "kimi", "prime", "claude")
PROFILES_OK = ("auto", "core", "slim", "stock")   # auto — форму задаёт Диспетчер по ступеням (core → slim → full)


def open_terminal(agent, project, rid, profile="auto", resume=False, perms="normal"):
    """окно терминала Windows с агентом в песочнице: cup agent <агент> <проект> --rid … [--core|--slim|--stock] [--resume] [--bypass]"""
    flags = f" --rid {rid}" + ("" if profile == "auto" else f" --{profile}") + (" --resume" if resume else "") + (" --bypass" if perms == "bypass" else "")
    title = f"FUJION {agent} · {project}" + (" · продолжение" if resume else "") + (" · BYPASS" if perms == "bypass" else "")
    cmd = ["/mnt/c/Windows/System32/cmd.exe", "/c", "start", title, "C:\\Windows\\System32\\wsl.exe", "-d", "Ubuntu-24.04",
           # python3 …/cup.py, а не `cup`: правка через \\wsl.localhost сбрасывает флаг исполнения (01.10 «Permission denied»)
           "-u", "phoenix", "--", "bash", "-lc", f"python3 ~/fujion/cup/cup.py agent {agent} '{project}'{flags}; echo; read -p 'Агент завершён — Enter, чтобы закрыть окно'"]
    subprocess.Popen(cmd, cwd="/mnt/c/Windows", stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    place_windows(rid)


WINPLACE = None


def place_windows(rid):
    """01.10 вечер (Алексей): ЦУП — левая половина, агент — правая (один монитор); разные мониторы — оба развёрнуты.
    cup/winplace.ps1 ждёт окно агента (до 20 с) по процессу wsl.exe с --rid; не мешает, если не нашёл"""
    global WINPLACE
    try:
        if not WINPLACE:
            WINPLACE = subprocess.run(["wslpath", "-w", os.path.join(os.path.dirname(os.path.abspath(__file__)), "winplace.ps1")],
                                      capture_output=True, text=True, timeout=5).stdout.strip()
        subprocess.Popen([cup.PS, "-NoProfile", "-ExecutionPolicy", "Bypass", "-WindowStyle", "Hidden", "-File", WINPLACE, "-Rid", rid],
                         cwd="/mnt/c/Windows", stdout=open("/tmp/cup_winplace.log", "a"), stderr=subprocess.STDOUT)
    except Exception:
        pass


async def current_perms():
    try:
        return (await HC.get(f"{DISP}/admin/settings", timeout=3)).json().get("perms", "normal")
    except Exception:
        return "normal"


async def put_pin(agent, rid, pin):
    """фиксация по адресу запуска «агент:rid» — действует с первого запроса"""
    if pin and (pin.get("model") or pin.get("think") or pin.get("agent")):
        try:
            await HC.post(f"{DISP}/admin/pin", json={"session": f"{agent}:{rid}", **pin}, timeout=10)
        except Exception:
            pass


@app.post("/api/agent/start")
async def agent_start(request: Request):
    """{agent, project, profile?, pin?} — новый запуск: запись в реестр, фиксация (если задана), окно терминала"""
    j = await request.json()
    a, p, prof = j.get("agent"), (j.get("project") or "scratch").strip(), j.get("profile") or "auto"
    if a not in AGENT_NAMES or prof not in PROFILES_OK or not re.fullmatch(r"[\w.\- ]{1,60}", p):
        return JSONResponse({"error": "агент из списка, проект — имя папки (буквы, цифры, . _ -)"}, status_code=400)
    rid = registry.new_id("r")
    pm = await current_perms()
    registry.add_launch(rid, a, p, prof, j.get("pin"), perms=pm)
    await put_pin(a, rid, j.get("pin"))
    try:
        open_terminal(a, p, rid, prof, perms=pm)
        return {"ok": True, "rid": rid, "agent": a, "project": p}
    except Exception as e:
        return JSONResponse({"error": str(e)}, status_code=500)


@app.post("/api/agent/resume/{rid}")
async def agent_resume(rid: str):
    """продолжить запуск: тот же агент, проект, профиль и фиксация; агент продолжает свою последнюю сессию в проекте"""
    old = registry.launch(rid)
    if not old:
        return JSONResponse({"error": "нет такого запуска"}, status_code=404)
    new = registry.new_id("r")
    pm = await current_perms()           # режим разрешений — текущий из Управления (не из старого запуска)
    registry.add_launch(new, old["agent"], old["project"], old["profile"], old["pin"], parent=rid, perms=pm)
    await put_pin(old["agent"], new, old["pin"])
    open_terminal(old["agent"], old["project"], new, old["profile"] or "auto", resume=True, perms=pm)
    return {"ok": True, "rid": new, "agent": old["agent"], "project": old["project"]}


def chains(L):
    """«Продолжить» создаёт новый запуск с parent — для ЦУП это одна сессия: показываем только последний запуск цепочки,
    chain = [последний, …, первый]"""
    by, kids = {x["rid"]: x for x in L}, {x.get("parent") for x in L if x.get("parent")}
    out = []
    for x in L:
        if x["rid"] in kids:
            continue
        ch, p = [x["rid"]], x.get("parent")
        while p and p not in ch:
            ch.append(p)
            p = (by.get(p) or registry.launch(p, hidden=True) or {}).get("parent")
        first = by.get(ch[-1]) or registry.launch(ch[-1], hidden=True) or x
        out.append(dict(x, chain=ch, created_first=first["created"]))
    return out


def addrs_of(agent, chain):
    return [f"{agent}:{r}" for r in chain]


@app.get("/api/agent/launches")
async def agent_launches():
    """запуски из реестра (цепочки «Продолжить» — одной карточкой) + живое состояние из Диспетчера
    (ступень, лестница, что пробовали) по адресам «агент:rid» цепочки"""
    L = chains(registry.launches())
    lad = {}
    try:
        r = await HC.get(f"{DISP}/admin/ladder", timeout=5)
        for s, x in r.json().get("sessions", {}).items():
            if x.get("addr"):
                lad[x["addr"]] = dict(x, session=s)
    except Exception:
        pass
    for x in L:
        x["live"] = next((lad[a] for a in addrs_of(x["agent"], x["chain"]) if a in lad), None)
    return L


@app.post("/api/agent/pin/{rid}")
async def agent_pin(rid: str, request: Request):
    """фиксация запуска (сохраняется в реестре — «Продолжить» восстановит её): {model?, think?, agent?} или {clear:true}"""
    j = await request.json()
    old = registry.launch(rid)
    if not old:
        return JSONResponse({"error": "нет такого запуска"}, status_code=404)
    live = (await agent_launches_one(rid)) or {}
    keys = {f"{old['agent']}:{rid}"} | ({live["session"]} if live.get("session") else set())
    for k in keys:
        await HC.post(f"{DISP}/admin/pin", json={"session": k, "clear": True} if j.get("clear") else {"session": k, **j}, timeout=10)
    registry.set_pin(rid, None if j.get("clear") else j)
    return {"ok": True}


async def agent_launches_one(rid, full=False):
    for x in await agent_launches():
        if x["rid"] == rid or rid in x["chain"]:
            return x if full else x["live"]
    return None


@app.get("/api/agent/transcript/{rid}")
async def agent_transcript(rid: str):
    x = await agent_launches_one(rid, full=True)
    if not x:
        return JSONResponse({"error": "нет такого запуска"}, status_code=404)
    p = {"addr": ",".join(addrs_of(x["agent"], x["chain"]))}
    if x.get("live"):
        p["session"] = x["live"]["session"]
    r = await HC.get(f"{DISP}/admin/transcript", params=p, timeout=10)
    return JSONResponse(r.json(), status_code=r.status_code)


@app.get("/api/agent/steps/{rid}")
async def agent_steps(rid: str):
    """шаги цепочки запуска (таблица agent_steps Диспетчера) — новые сверху"""
    x = await agent_launches_one(rid, full=True)
    if not x:
        return JSONResponse({"error": "нет такого запуска"}, status_code=404)
    p = {"addr": ",".join(addrs_of(x["agent"], x["chain"]))}
    if x.get("live"):
        p["session"] = x["live"]["session"]
    r = await HC.get(f"{DISP}/admin/steps", params=p, timeout=10)
    return JSONResponse(r.json(), status_code=r.status_code)


@app.get("/api/steps.csv")
async def steps_csv():
    """вся таблица шагов агентов (пусто = NaN) — для анализа в pandas / Excel"""
    from fastapi.responses import Response
    r = await HC.get(f"{DISP}/admin/steps.csv", timeout=30)
    return Response(r.content, media_type="text/csv; charset=utf-8", headers={"Content-Disposition": "attachment; filename=agent_steps.csv"})


def project_path(p):
    return p if p.startswith("/") else f"/mnt/e/Documents/Agents/{p}"


@app.get("/api/agent/consult/{rid}")
async def agent_consult_draft(rid: str):
    """черновик вопроса консультанту: контекст сессии (задача, шаги агента, лестница) — человек правит и отправляет"""
    x = await agent_launches_one(rid, full=True)
    if not x:
        return JSONResponse({"error": "нет такого запуска"}, status_code=404)
    r = await HC.post(f"{DISP}/admin/consult/brief", json={"session": (x.get("live") or {}).get("session"),
                                                          "addrs": addrs_of(x["agent"], x["chain"])}, timeout=20)
    return dict(r.json(), project=project_path(x["project"]))


@app.post("/api/agent/consult/{rid}")
async def agent_consult(rid: str, request: Request):
    """{question, transcript: bool} -> в очередь консультанта с перепиской сессии"""
    j = await request.json()
    x = await agent_launches_one(rid, full=True)
    if not x:
        return JSONResponse({"error": "нет такого запуска"}, status_code=404)
    r = await HC.post(f"{DISP}/admin/consult", json={"project": project_path(x["project"]), "question": j.get("question"),
                                                    "session": (x.get("live") or {}).get("session"), "transcript": j.get("transcript", True),
                                                    "addrs": addrs_of(x["agent"], x["chain"])}, timeout=30)
    return JSONResponse(r.json(), status_code=r.status_code)


@app.post("/api/agent/hide/{rid}")
async def agent_hide(rid: str):
    x = await agent_launches_one(rid, full=True)
    for r in (x["chain"] if x else [rid]):     # цепочка «Продолжить» скрывается целиком
        registry.hide_launch(r)
    return {"ok": True}


# ---------------- чат: разговоры хранятся — продолжить можно в любой момент
@app.get("/api/chats")
async def chats_list():
    return registry.chats()


@app.get("/api/chats/{cid}")
async def chat_get(cid: str):
    c = registry.chat(cid)
    return c or JSONResponse({"error": "нет такого"}, status_code=404)


@app.post("/api/chats/{cid}")
async def chat_save(cid: str, request: Request):
    j = await request.json()
    registry.save_chat(cid, j.get("messages") or [], j.get("title"), j.get("project"))
    return {"ok": True}


@app.post("/api/chats/{cid}/hide")
async def chat_hide(cid: str):
    registry.hide_chat(cid)
    return {"ok": True}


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


@app.get("/api/media/gallery")
async def media_gallery(n: int = 60):
    """готовые картинки и видео (F:\\Pictures\\FUJION, F:\\Videos\\FUJION), новые сверху"""
    out = []
    for d in (media.PIC, media.VID):
        if os.path.isdir(d):
            for fn in os.listdir(d):
                p = os.path.join(d, fn)
                if os.path.isfile(p) and fn.lower().endswith((".png", ".jpg", ".jpeg", ".webp", ".gif", ".mp4", ".webm")):
                    out.append({"path": p, "name": fn, "ts": os.path.getmtime(p), "video": d == media.VID})
    return sorted(out, key=lambda x: -x["ts"])[:n]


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
