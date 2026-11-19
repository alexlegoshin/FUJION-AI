#!/usr/bin/env python3
"""cupctl — консольный дублёр ЦУП (07.10, просьба Алексея): каждая КНОПКА пульта = своя команда. Команда делает ровно то же,
что кнопка на странице cup/static/index.html — тот же адрес пульта (http://127.0.0.1:7000/api/…), та же полезная нагрузка, тот же
порядок вызовов — и печатает то же, что видит человек (карточки, строки состояния, всплывающие сообщения «toast»).
Так тесты из консоли идут один в один как у человека. Только стандартная библиотека — работает и в WSL, и в Windows-python.

  cupctl buttons                 — таблица «кнопка ЦУП → команда»
  cupctl fields                  — таблица «поле вывода ЦУП → команда» (что видит человек → чем это увидеть здесь)
  cupctl events                  — живые события, по которым страница обновляется сама
  cupctl <группа> <действие> …   — см. `cupctl buttons` и `cupctl <группа> -h`
  --json                         — сырой ответ пульта вместо текста
  CUP_URL=http://127.0.0.1:7000  — адрес пульта (по умолчанию)

Привязка к кнопке, а не к функции: если в странице у кнопки поменяется запрос — править здесь ту же команду (BUTTONS ниже)."""
import argparse, json, os, re, sys, time, urllib.parse, urllib.request, uuid

try:
    sys.stdout.reconfigure(encoding="utf-8"); sys.stderr.reconfigure(encoding="utf-8")
except Exception:
    pass
URL = os.environ.get("CUP_URL", "http://127.0.0.1:7000")
JSON = False


# ---------------------------------------------------------------- как страница: j() / post() (null при сбое — «пульт недоступен»)
def j(path, method="GET", body=None, raw=None, timeout=900, ctype="application/json"):
    data = raw if raw is not None else (json.dumps(body).encode() if body is not None else None)
    req = urllib.request.Request(URL + path, data=data, method=method, headers={"Content-Type": ctype} if data is not None else {})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            t = r.read()
    except urllib.error.HTTPError as e:
        t = e.read()
    except Exception as e:
        print(f"[пульт недоступен: {e}]", file=sys.stderr)
        return None
    try:
        return json.loads(t)
    except Exception:
        return {"_raw": t.decode("utf-8", "replace")}


def post(path, body=None):
    return j(path, "POST", body or {})


def toast(t):
    print(f"» {t}")


def out(obj, text_fn):
    """--json — сырой ответ; иначе — как на странице"""
    if JSON:
        print(json.dumps(obj, ensure_ascii=False, indent=1))
    else:
        text_fn(obj)


def ago(ts):
    if not ts:
        return ""
    s = time.time() - ts
    return "только что" if s < 60 else f"{int(s // 60)} мин назад" if s < 3600 else f"{int(s // 3600)} ч назад" if s < 86400 else f"{int(s // 86400)} дн назад"


def err(r):
    return (r or {}).get("error") or ("пульт недоступен" if r is None else "не вышло")


SCORES = {1: "Провал", 2: "Очень плохо", 3: "Плохо", 4: "Нормально", 5: "Хорошо", 6: "Отлично", 7: "Блестяще"}
PERM_NAME = {"light": "лайт-контроль", "bypass": "bypass"}


# ================================================================ СОСТОЯНИЕ (левая панель) и подтверждения Windows (на всех вкладках)
def c_status(a):
    s = j("/api/status")
    if not s:
        return

    def show(s):
        bad = sum(1 for i in s["items"] if i["state"] == "bad"); warn = sum(1 for i in s["items"] if i["state"] == "warn")
        print(f"[{'внимание: %d' % bad if bad else 'предупреждений: %d' % warn if warn else 'всё в порядке'}]")
        for i in s["items"]:
            print(f"  {'●' if i['state'] == 'ok' else '▲' if i['state'] == 'warn' else '✖'} {i['name']}: {i['text']}{' (устарело)' if i.get('stale') else ''}")
    out(s, show)


KIND = {"win_cmd": "команда", "job_start": "запустить задачу", "job_stop": "остановить задачу"}


def c_bridge(a):
    b = j("/api/bridge")
    if not b:
        return

    def show(b):
        p = b.get("pending", []) if b.get("up") else []
        if not b.get("up"):
            print("Мост к Windows не запущен.")
        if not p:
            print("Подтверждений Windows нет.")
        for x in p:
            print(f"[{x['id']}] Windows: {KIND.get(x['kind'], x['kind'])} · {x.get('risk_why') or ''} · {x['agent']} · {x['session']}\n    {x['command']}\n    {x.get('cwd') or ''}")
    out(b, show)


def c_bridge_decide(a):
    r = post(f"/api/bridge/decide/{a.id}", {"decision": a.decision, "note": a.note or ""})     # 07.10: --note — причина отказа агенту
    toast("Запрещено" if a.decision == "deny" else "Разрешено") if r and r.get("ok") else toast(err(r))


# ================================================================ ЧАТ
def chat_models():
    return {m["id"]: m for m in (j("/api/chat/models") or [])}


def c_chat_list(a):
    L = j("/api/chats") or []
    out(L, lambda L: print("\n".join(f"{c['id']}  {c['title']}  · {ago(c['updated'])} · {c['n']} сообщ.{' · сжат' if c.get('compacted') else ''}"
                                     for c in L) or "пока пусто"))


def render_conv(msgs):
    for i, m in enumerate(msgs):
        if m["role"] == "user":
            print(f"\n— ты:\n{m['content']}")
        elif m["role"] == "summary":
            print(f"\n[история выше сжата ({m.get('covers', '?')} сообщ.) · {m.get('model', '')}]\n{m['content']}\n[/сводка]")
        else:
            if m.get("reasoning"):
                print(f"\n(рассуждение · {len(m['reasoning'])} симв.)")
            for t in m.get("tools") or []:
                print(f"  → {t.get('name')} {t.get('args', '')}")
            print(f"\n— модель:\n{m.get('content') or '…'}\n  [{m.get('meta') or ''}]")


def c_chat_open(a):
    c = j(f"/api/chats/{a.id}")
    if not c or c.get("error"):
        return toast(err(c))
    out(c, lambda c: (print(f"# {c['title']}  ({c['id']})"), render_conv(c["messages"])))


def payload(msgs, exclude=None):
    k = max((i for i, m in enumerate(msgs) if m["role"] == "summary"), default=-1)
    o = [{"role": "assistant", "content": "Сводка предыдущего состояния (выполненное не повторять):\n" + msgs[k]["content"]}] if k >= 0 else []
    o += [{"role": m["role"], "content": m["content"]} for m in msgs[k + 1:] if m is not exclude and m["role"] in ("user", "assistant")]
    return {"messages": o, "compacted": k >= 0}


def compact_now(cid, msgs, model, auto):
    n = sum(1 for m in msgs if m["role"] in ("user", "assistant"))
    if n < 4:
        if not auto:
            toast("Сжимать нечего — разговор короткий")
        return None
    print("история подходит к окну модели — сжимаю…" if auto else "сжимаю историю…")
    r = post(f"/api/chats/{cid}/compact", {"model": model, "keep": 6})
    if r and r.get("ok") and r.get("messages") and not r.get("skipped"):
        print(f"история сжата ({r['covers']} сообщ.) · {r['model']}")
        return r["messages"]
    toast(r.get("error") or r.get("skipped") if r else "пульт недоступен")
    return None


def c_chat_estimate(a):
    """строка под полем ввода (c-est): оценка до загрузки; preload — как при наборе первого сообщения разговора"""
    e = post("/api/d/estimate", {"agent": "cup", "rid": a.chat or "c" + uuid.uuid4().hex[:8], "message": a.text, "preload": a.preload})
    out(e, lambda e: print(e.get("error") if not e or e.get("error") else f"~{round(e['need_tokens'] / 1000)}K токенов → {e['model']}{' · загружается' if e.get('preloading') else ''}"))


def c_chat_send(a):
    """«Отправить» (c-send): тот же порядок, что send() на странице: [оценка с предзагрузкой для нового разговора «авто»] →
    [автосжатие] → поток /api/chat/<id> → сохранение разговора → [автоназвание после первого ответа]"""
    model, models = a.model, chat_models()
    cid, msgs, new = a.chat, [], not a.chat
    if cid:
        c = j(f"/api/chats/{cid}")
        if c and not c.get("error"):
            msgs = [dict(m, done=True) for m in c["messages"]]
        elif c is None or not re.fullmatch(r"c[0-9a-f]{8}", cid):
            return toast(err(c))
        else:
            new = True                       # 08.10: id из «chat new» — разговора на сервере ещё нет (как на странице до первого сообщения)
    else:
        cid = "c" + uuid.uuid4().hex[:8]
        print(f"новый разговор {cid}")
    if model == "auto" and new:                                         # на странице — при наборе текста (estimate(!C.estimated))
        e = post("/api/d/estimate", {"agent": "cup", "rid": cid, "message": a.text, "preload": True})
        if e and not e.get("error"):
            print(f"~{round(e['need_tokens'] / 1000)}K токенов → {e['model']}{' · загружается' if e.get('preloading') else ''}")
    chars = sum(len(m["content"] or "") for m in payload(msgs)["messages"]) + len(a.text)
    if chars / 3.3 > 0.6 * (models.get(model, {}).get("ctx") or 65536):
        msgs = compact_now(cid, msgs, model, True) or msgs
    msgs.append({"role": "user", "content": a.text, "done": True})
    post(f'/api/chats/{cid}', {'messages': msgs})
    asst = {"role": "assistant", "content": "", "reasoning": "", "meta": "жду модель…", "done": False, "tools": [], "model": model}
    body = dict({"model": model, "think": a.think, "files": not a.no_files,
                 'web': bool(a.web) and model not in ('free-qwen', 'free-gemma')}, **payload(msgs, None))
    msgs.append(asst)
    t0, mname = time.time(), ""
    req = urllib.request.Request(f"{URL}/api/chat/{cid}", data=json.dumps(body).encode(), headers={"Content-Type": "application/json"}, method="POST")
    print("— модель:")
    try:
        with urllib.request.urlopen(req, timeout=3600) as r:
            for line in r:
                line = line.decode("utf-8", "replace").strip()
                if not line.startswith("data:") or line == "data: [DONE]":
                    continue
                try:
                    o = json.loads(line[5:])
                except Exception:
                    continue
                if o.get("error"):
                    asst["content"] += f"\n[ошибка: {o['error'].get('message')}]"; print(f"\n[ошибка: {o['error'].get('message')}]"); continue
                if o.get("fujion_tool"):
                    asst["tools"].append(o["fujion_tool"]); print(f"\n  → {o['fujion_tool']['name']} {o['fujion_tool']['args']}")
                    for source in o['fujion_tool'].get('sources', []):
                        print('  ' + source.get('url', ''))
                    continue
                if o.get('fujion_compacted'):
                    msgs = o['fujion_compacted']['messages'] + [asst]
                    continue
                mname = (o.get("model") or "").split("/")[-1].replace(".gguf", "") or mname
                d = ((o.get("choices") or [{}])[0].get("delta") or {})
                if d.get("reasoning_content") and a.show_reasoning:
                    print(d["reasoning_content"], end="", flush=True)
                asst["reasoning"] += d.get("reasoning_content") or ""
                if d.get("content"):
                    asst["content"] += d["content"]; print(d["content"], end="", flush=True)
    except Exception as e:
        asst["content"] += f"\n[ошибка связи: {e}]"; print(f"\n[ошибка связи: {e}]")
    asst["meta"] = f"{mname or '…'} · {round(time.time() - t0)} с"; asst["done"] = True
    print(f"\n  [{asst['meta']}]")
    keep = ("role", "content", "reasoning", "meta", "tools", "model", "covers", "ts")
    post(f"/api/chats/{cid}", {"messages": [{k: m.get(k) for k in keep} for m in msgs]})
    if new or sum(1 for m in msgs if m["role"] == "user") == 1:          # автоназвание после первого ответа
        r = post(f"/api/chats/{cid}/autotitle", {"model": model})
        if r and r.get("ok") and not r.get("skipped"):
            print(f"название: {r['title']}")
    if model == "auto":
        print(f"оценка ответа: cupctl chat rate {cid} good|ok|bad")


def c_chat_new(a):
    cid = "c" + uuid.uuid4().hex[:8]
    out({"id": cid}, lambda o: print(f"{o['id']}  (разговор появится в списке после первого сообщения: cupctl chat send --chat {o['id']} \"…\")"))


def c_chat_rename(a):
    r = post(f"/api/chats/{a.id}/rename", {"title": a.title})
    toast("Переименовано" if r and r.get("ok") else err(r))


def c_chat_delete(a):
    if not a.yes:
        return toast("удаление насовсем — на странице вторым нажатием; здесь добавь --yes")
    fr = j(f"/api/chats/{a.id}", "DELETE")
    toast(f"Разговор удалён насовсем (у Диспетчера: транскриптов {fr.get('transcripts')}, записей журнала {fr.get('requests')})" if fr and fr.get("ok")
          else (fr or {}).get("error") or "удалён из списка, Диспетчер не ответил")


def c_chat_compact(a):
    c = j(f"/api/chats/{a.id}")
    if not c or c.get("error"):
        return toast(err(c))
    compact_now(a.id, c["messages"], a.model, False)


def c_chat_rate(a):
    r = post("/api/d/rate", {"session": f"cup:{a.id}", "verdict": a.verdict})
    toast(f"Оценка записана: {r['effect']}" if r and r.get("ok") else err(r) if r else "Диспетчер недоступен")


def c_chat_models(a):
    out(list(chat_models().values()), lambda L: print("\n".join(f"{m['id']:<10} {m['name']}  (окно {m['ctx'] // 1024}K)" for m in L)))


def c_chat_offline(a):
    L = j("/api/offline") or []
    out(L, lambda L: print("\n".join(f"{x['name']}  {x['kb']} КБ" for x in L) or "папка Offline пуста"))


def c_chat_upload(a):
    name = os.path.basename(a.file)
    r = j(f"/api/offline/upload?name={urllib.parse.quote(name)}", "POST", raw=open(a.file, "rb").read(), ctype="application/octet-stream")
    toast(f"В Offline: {r['name']} ({r['kb']} КБ) — в текст сообщения добавь: [файл в папке Offline: {r['name']}]" if r and r.get("ok") else err(r))


def c_chat_stt(a):
    r = j("/api/voice/stt", "POST", raw=open(a.wav, "rb").read(), ctype="audio/wav")
    print(f"{r['text']}\n(распознано за {r['sec']} с, {'видеокарта' if r.get('gpu') else 'процессор'})" if r and r.get("text") else err(r) or "речь не распознана")


def c_chat_tts(a):
    req = urllib.request.Request(f"{URL}/api/voice/tts?voice={urllib.parse.quote(a.voice)}", data=a.text.encode(), method="POST")
    with urllib.request.urlopen(req, timeout=300) as r:
        open(a.out, "wb").write(r.read())
    print(f"озвучено → {a.out}")


# ================================================================ АГЕНТЫ
def pin_txt(p):
    return f"{p.get('model') or 'модель по лестнице'} · {'думает' if p.get('think') else 'быстро'}{' · ' + p['agent'] if p.get('agent') else ''}{' · только один шаг' if p.get('once') else ''}"


def rung_label(s):
    return f"{s['model']} · {'думает' if s.get('think') else 'быстро'}" + (f" · {s['agent']}" if s.get("agent") else "") if s else "—"


def consult_pill(c):
    if not c:
        return ""
    if c["status"] == "queued":
        return f"консультант: в очереди №{c['id']}"
    if c["status"] == "running":
        return f"консультант думает №{c['id']}"
    if c["status"] == "failed":
        return f"консультант: сбой №{c['id']}"
    return {"pending": f"ответ №{c['id']} ждёт отправки агенту", "delivered": f"ответ №{c['id']} доставлен агенту",
            "skipped": f"ответ №{c['id']} не отправлен"}.get(c.get("delivery"), f"ответ консультанта №{c['id']}")


def c_agents_list(a):
    L = j("/api/agent/launches")
    if L is None:
        return print("Пульт недоступен.")

    def show(L):
        if not L:
            return print("Запусков ещё не было.")
        for x in L:
            v = x.get("live") or {}
            lad = v.get("ladder") or []
            pin = v.get("pin") or x.get("pin_addr") or (x["pin"] if x.get("pin") and not x["pin"].get("once") else None)
            state = (f"фиксация: {pin_txt(pin)}" if pin else "ещё не обращался к моделям" if not x.get("live")
                     else f"ступень {v.get('rung')}/{len(lad) - 1}: {rung_label(lad[v['rung']] if lad and v.get('rung') is not None and v['rung'] < len(lad) else None)}")
            n = len(x.get("chain") or [])
            br = "" if x["agent"] == "prime" else " [мост ✓]" if x.get("bridge_hello") else " [мост не подключён]" if time.time() - (x.get("created") or 0) > 90 and time.time() - (v.get("seen") or 0) < 600 else ""
            lp = x.get("loop")
            lamp = f" [ПЕТЛЯ: {lp['what']} ×{lp['n']}]" if lp else ""
            print(f"\n■ {x['agent']} · {x['project']}  [{state}]{' [' + PERM_NAME[x['perms']] + ']' if x.get('perms') in PERM_NAME else ''}{br}{lamp}")
            print(f"  {x['rid']} · начат {ago(x.get('created_first') or x['created'])}{(' · продолжений %d, последнее %s' % (n - 1, ago(x['created']))) if n > 1 else ''}"
                  f"{' · активен ' + ago(v['seen']) if v.get('seen') else ''}  сессия {v.get('session') or '—'}")
            w = v.get("now")                        # 07.10: строка «● сейчас: …» карточки
            if w:
                kk = lambda t: f"{t / 1000:.1f}K" if t >= 1000 else str(t)
                need = w.get("prompt_need") if w.get("prompt_need") is not None else w.get("prompt_total")
                prog = (f" — контекст {kk(w['prompt_total'])}{': ' + kk(w['prompt_cached']) + ' из кэша, ' if w.get('prompt_cached') else ': '}"
                        f"дочитано {kk(w['prompt_done'])} из {kk(need)}{' (%d %%)' % round(100 * w['prompt_done'] / need) if need else ''}"
                        if w.get("phase") in ("читает контекст", "ждёт первый токен") and w.get("prompt_total")
                        else f" · {w.get('decoded') or 0} ток." if w.get("phase") in ("пишет ответ", "думает") else "")
                print(f"  ● сейчас{' (подагент)' if w.get('sub') else ''}: {w.get('model') or 'модель выбирается'} — {w.get('phase')}{prog} · {w.get('age_s', 0) // 60}:{w.get('age_s', 0) % 60:02d}")
            if not pin and v.get("tried"):
                print(f"  пробовали: {'; '.join(v['tried'][-2:])}")
            st = v.get("step")
            if st:
                cx = f"сложность {st['complexity']}/10" if st.get("complexity") else "оценки нет" if st.get("triage_err") is not None else "оценивает…"
                print(f"  шаг {st.get('n') or ''} [id {st['id']}]: {(st.get('user_preview') or '')[:160]}")
                print(f"    {st.get('types') or ''} · {cx} · {round(st['dur_s'] / 60, 1) if st.get('dur_s') is not None else '?'} мин · {st.get('requests') or 0} запросов"
                      f" · твоя оценка: {SCORES.get(st.get('user_score'), '—')} · твоя сложность: {st.get('user_complexity') if st.get('user_complexity') is not None else '—'}")
            cp = consult_pill(x.get("consult"))
            if cp:
                print(f"  {cp}")
    out(L, show)


def c_agents_dirs(a):
    """«Выбрать…» (a-pick): подпапки Documents/<путь> — рабочей папкой агента может быть любая из них"""
    r = j("/api/fs/dirs?path=" + urllib.parse.quote(a.path or ""))
    if not r or r.get("error"):
        return print(err(r))
    print(r["win"])
    for n in r["dirs"]:
        print("  " + n)
    if r.get("recent"):
        print("недавние: " + ", ".join(r["recent"]))


def c_agents_mkdir(a):
    """«Создать и выбрать» (t-mk): новая папка внутри Documents/<путь>"""
    r = post("/api/fs/mkdir", {"path": a.path, "name": a.name})
    toast(f"создана {r['win']} — для запуска: --project \"{r['path']}\"" if r and r.get("ok") else err(r))


def c_agents_start(a):
    """«Запустить в окне терминала» (a-start) + «Параметры запуска»: профиль, фиксация модели/формы, «потом лестница» (разовая)"""
    p = {}
    if a.pin:
        m, _, t = a.pin.partition(":")
        p = {"model": m, "think": t == "think"}
    if a.form:
        p["agent"] = a.form
    if a.skill:
        p["skills"] = a.skill
    if p and a.once:
        p["once"] = True
    r = post("/api/agent/start", {"agent": a.agent, "project": a.project or "", "profile": a.profile, "pin": p or None})
    toast(f"{r['agent']} запускается в окне терминала (папка {r['project']})" if r and r.get("ok") else err(r))


def c_agents_resume(a):
    r = post(f"/api/agent/resume/{a.rid}")
    toast(f"{r['agent']} продолжает сессию в окне терминала" if r and r.get("ok") else err(r))


def c_agents_say(a):
    """напечатать в окно агента (как человек с клавиатуры) — /api/agent/say; текст из аргумента или --file"""
    text = open(a.file, encoding="utf-8").read().rstrip("\n") if a.file else a.text
    r = post(f"/api/agent/say/{a.rid}", {"text": text or "", "enter": not a.no_enter})
    toast(f"напечатано в окно {r['rid']}" if r and r.get("ok") else err(r))


def c_agents_key(a):
    r = post(f"/api/agent/key/{a.rid}", {"keys": a.keys})
    toast(f"клавиши {' '.join(a.keys)} → {r['rid']}" if r and r.get("ok") else err(r))


def c_agents_screen(a):
    r = j(f"/api/agent/screen/{a.rid}?history={a.history}")
    if not r or r.get("error"):
        return print(err(r))
    out(r, lambda r: print("\n".join(l.rstrip() for l in r["screen"].rstrip("\n").split("\n"))))


def c_agents_transcript(a):
    t = j(f"/api/agent/transcript/{a.rid}")
    if not t or t.get("error"):
        return print(f"{err(t)} — агент ещё не обращался к моделям через Диспетчер.")

    def blocks(c):
        if isinstance(c, str):
            return c
        o = []
        for b in c or []:
            if b.get("type") == "text":
                o.append(b.get("text", ""))
            elif b.get("type") == "tool_use":
                o.append(f"→ {b.get('name')} {json.dumps(b.get('input'), ensure_ascii=False)[:400]}")
            elif b.get("type") == "tool_result":
                cc = b.get("content"); o.append(f"← {(cc if isinstance(cc, str) else json.dumps(cc, ensure_ascii=False))[:600]}")
        return "\n".join(o)

    def show(t):
        print(f"{t.get('model')} · ступень {t.get('rung') if t.get('rung') is not None else '—'} · {t.get('form') or ''} · {ago(t.get('ts'))}")
        ms = (t.get("messages") or []) + ([t["reply"]] if t.get("reply") else [])     # 07.10: + последний ответ модели
        for m in ms[-a.last:] if a.last else ms:
            print(f"\n[{m.get('role')}]\n{blocks(m.get('content'))}")
            for c in m.get("tool_calls") or []:
                print(f"→ {(c.get('function') or {}).get('name')} {str((c.get('function') or {}).get('arguments'))[:400]}")
    out(t, show)


def show_steps(S):
    if not S or (isinstance(S, dict) and S.get("error")) or not len(S):
        return print((S or {}).get("error") if isinstance(S, dict) else "Шагов пока нет — агент ещё не обращался к моделям.")
    f = lambda v, d=0: "NaN" if v is None else f"{v:.{d}f}"
    for s in S:
        print(f"\n■ {'Консультант' if s['kind'] == 'consult' else 'Шаг ' + str(s.get('n') or '')} [id {s['id']}] · {time.strftime('%d.%m %H:%M', time.localtime(s['ts_start']))}"
              f"{' · ' + ('вручную' if s.get('mode') == 'manual' else 'авто') if s.get('mode') else ''}{' · ' + PERM_NAME[s['perms']] if s.get('perms') in PERM_NAME else ''}{' · фиксация' if s.get('pinned') else ''}")
        print(f"  {(s.get('user_preview') or '')[:400]}")
        print(f"  {s.get('types') or ''} · сложность {f(s.get('complexity'))}/10")
        if s.get("triage_note"):
            print(f"  модель ({s.get('triage_model')}): {s['triage_note']}")
        print(f"  {s.get('route_why') or ''}")
        print(f"  старт: {s.get('rung_label_start') or s.get('model_start') or '—'} → итог: {s.get('rung_label_end') or s.get('model_end') or '—'} · эскалаций {f(s.get('escalations'))}")
        print(f"  время {f((s.get('dur_s') or 0) / 60 if s.get('dur_s') is not None else None, 1)} мин · запросов {f(s.get('requests'))} · вызовов {f(s.get('tool_calls'))} (ошибок {f(s.get('tool_errors'))})"
              f" · токены {f((s.get('tokens_in') or 0) / 1000, 1)}K + {f((s.get('tokens_cached') or 0) / 1000, 1)}K кэш, {f(s.get('tokens_out'))} вывод")
        print(f"  {'открыт: оценить — cupctl step rate ' + str(s['id']) + ' 1..7' if s.get('open') else 'шаг закрыт'} · оценка: {s.get('user_label') or 'NaN'} · твоя сложность: {s.get('user_complexity') if s.get('user_complexity') is not None else 'NaN'}")


def c_agents_steps(a):
    out(j(f"/api/agent/steps/{a.rid}"), show_steps)


def c_agents_pin(a):
    """карточка → «Ещё» → модель / думает / форма / «только один шаг» → «Зафиксировать»"""
    r = post(f"/api/agent/pin/{a.rid}", {k: v for k, v in {"model": a.model, "think": a.think, "agent": a.form, "skills": a.skill, "once": a.once or None}.items() if v not in (None, False) or k == "think"})
    toast(("Зафиксировано на один шаг" + (" · модель загружается" if (r or {}).get("preloading") else "") if a.once else "Зафиксировано — «Продолжить» сохранит фиксацию")
          if r and r.get("ok") else "не вышло")


def c_agents_unpin(a):
    post(f"/api/agent/pin/{a.rid}", {"clear": True}); toast("Фиксация снята")


def c_agents_hide(a):
    r = post(f"/api/agent/hide/{a.rid}"); toast("скрыто" if r and r.get("ok") else err(r))


def c_agents_rung(a):
    r = post("/api/d/rung", {"session": a.session, "rung": a.rung})
    toast(f"Ступень {r['rung']}: {r['label']} — со следующего запроса агента" if r and r.get("ok") else err(r))


def c_agents_ask(a):
    """«Консультанту» — черновик: досье загруженной моделью (или --no-dossier = «Пропустить досье — краткая справка»)"""
    d = j(f"/api/agent/consult/{a.rid}" + ("?dossier=0" if a.no_dossier else ""))
    if not d or d.get("error"):
        return print(err(d))

    def show(d):
        print(f"проект {d['project']}")
        print(f"Досье подготовила {d['dossier_model']} за {d['dossier_s']} с" if d.get("dossier") else "Краткая справка без досье модели")
        print(f"переписка: {'есть' if d.get('has_transcript') else 'нет'}\n--- вопрос и досье ---\n{d['question']}")
        print(f"\nотправить: cupctl agents ask-send {a.rid} --question-file <файл> [--no-transcript]{'' if d.get('dossier') else ' --no-dossier'}")
    out(d, show)


def c_agents_ask_send(a):
    q = open(a.question_file, encoding="utf-8").read() if a.question_file else a.question
    r = post(f"/api/agent/consult/{a.rid}", {"question": (q or "").strip(), "transcript": not a.no_transcript, "dossier": not a.no_dossier})
    toast(f"В очереди консультанта (№{r['id']}){' с перепиской' if r.get('transcript') else ''} · окно {r['night']}" if r and r.get("ok") else err(r))


def c_step_rate(a):
    r = post("/api/d/step/rate", {"step_id": a.id, "score": a.score})
    toast(f"{r['label']}: {r['effect']}" if r and r.get("ok") else err(r) or "Диспетчер недоступен")


def c_step_cx(a):
    r = post("/api/d/step/rate", {"step_id": a.id, "complexity": a.value})
    toast(f"Твоя сложность {a.value} записана" if r and r.get("ok") else err(r) or "Диспетчер недоступен")


# ---- консультант (вкладка «Агенты», раздел «Ночной консультант»)
def c_consult_list(a):
    c = j("/api/d/consults")
    if not c or c.get("error"):
        return print("Диспетчер недоступен.")

    def show(c):
        live = " · выполняет очередь сейчас" if c.get("force") else " · до победного" if c.get("draining") else " · окно открыто" if c.get("in_night") else ""
        print(f"окно {c['night']}{live}{' · идёт №' + str(c['running']) if c.get('running') else ''}")
        S = {"queued": "в очереди", "running": "думает", "done": "готово", "failed": "сбой"}
        items = [x for x in c["items"] if x["status"] != "cancelled"]
        if not items:
            print("Вопросов нет.")
        for x in items[:15]:
            dl = {"pending": "ответ ждёт — уйдёт агенту", "delivered": "доставлен агенту", "skipped": "агенту не отправлен"}.get(x.get("delivery"), "")
            print(f"  №{x['id']} [{S.get(x['status'], x['status'])}{' · шагов ' + str(x.get('steps') or 0) if x['status'] == 'running' else ''}{' · ' + dl if dl else ''}] "
                  f"{(x.get('question') or '').split(chr(10) + '--- Контекст')[0][:200]}  ({x['project']})")
    out(c, show)


def c_consult_window(a):
    r = post("/api/d/consult/settings", {"start": a.start, "end": a.end})
    toast(f"Консультант: {r['night']}" if r and r.get("ok") else err(r))


def c_consult_drain(a):
    on = a.state == "on"
    r = post("/api/d/consult/drain", {"on": on})
    toast(("Консультант разбирает очередь — до победного, без окна" if on else "Остановится после текущего вопроса") if r and r.get("ok") else err(r))


def c_consult_add(a):
    r = post("/api/d/consult", {"project": a.project, "question": a.question})
    toast(f"В очереди (№{r['id']}), ночное окно {r['night']}" if r and r.get("ok") else err(r))


def c_consult_show(a):
    c = j(f"/api/d/consult/{a.id}")
    out(c, lambda c: print((f"копия: {c['mirror']}\n" if c and c.get("mirror") else "") + ((c or {}).get("text") or "нет отчёта")
                           + (f"\nоценка отчёта: cupctl step rate {c['step']['id']} 1..7" if c and c.get("step") else "")))


def c_consult_run(a):
    if not a.yes:
        return toast("Точно? Монстр займёт машину на часы — добавь --yes (на странице — второе нажатие)")
    x = post("/api/d/consult/run", {"id": a.id}); toast("Консультант запущен" if x and x.get("ok") else err(x))


def c_consult_stop(a):
    if not a.yes:
        return toast("Точно? Начатый ответ пропадёт — добавь --yes (на странице — второе нажатие)")
    x = post("/api/d/consult/stop", {"id": a.id}); toast(f"Консультация №{x['id']} остановлена — снова в очереди" if x and x.get("ok") else err(x))


def c_consult_cancel(a):
    x = post("/api/d/consult/cancel", {"id": a.id}); toast("Убрано из очереди (запись сохранена)" if x and x.get("ok") else err(x))


def c_consult_edit(a):
    q = open(a.question_file, encoding="utf-8").read() if a.question_file else a.question
    x = post("/api/d/consult/edit", {"id": a.id, "question": q}); toast("Сохранено" if x and x.get("ok") else err(x))


def c_consult_skip(a):
    r = post("/api/d/consult/skip", {"id": a.id})
    toast("Ответ не будет отправлен агенту (остаётся в ЦУП и в F:\\Documents\\Agents_Utilities\\Monster)" if r and r.get("ok") else err(r))


# ================================================================ МЕДИА
def c_media_state(a):
    m = j("/api/media")
    if not m:
        return

    def show(m):
        print("ComfyUI работает · языковые модели выключены" if m["running"] else "выключено")
        for k, v in m["kinds"].items():
            print(f"  {k:<12} {v['name']}  {v.get('eta') or ''}{'  (нужна картинка — первый кадр)' if v.get('image') else ''}")
    out(m, show)


def c_media_toggle(a):
    m = j("/api/media") or {}
    want = {"start": True, "stop": False}.get(a.action, not m.get("running"))
    if not want:
        post("/api/media/stop"); return toast("ComfyUI выключен, языковые модели вернулись")
    post("/api/media/start"); toast("ComfyUI запускается — до минуты")
    for _ in range(60):
        if (j("/api/media") or {}).get("running"):
            return print("ComfyUI работает")
        time.sleep(2)


def c_media_gen(a):
    m = j("/api/media") or {}
    k = (m.get("kinds") or {}).get(a.kind) or {}
    img = None
    if k.get("image"):
        if not a.image:
            return toast("Сначала выбери картинку — первый кадр видео (--image)")
        r = j(f"/api/media/upload?name={urllib.parse.quote(os.path.basename(a.image))}", "POST", raw=open(a.image, "rb").read(), ctype="application/octet-stream")
        if not r or not r.get("ok"):
            return print(err(r) or "не загрузилась")
        img = r["image"]; print(f"первый кадр: {os.path.basename(a.image)}")
    r = post("/api/media/gen", {"kind": a.kind, "prompt": a.prompt, "image": img})
    if not r or r.get("error"):
        return toast(err(r))
    S = {"queued": "в очереди", "running": "создаётся", "done": "готово", "error": "ошибка"}
    while True:
        time.sleep(3)
        s = j(f"/api/media/job/{r['id']}")
        if not s:
            continue
        print(f"{S.get(s['state'], s['state'])} · {s.get('sec', 0)} с{' · ' + s['error'] if s.get('error') else ''}")
        if s["state"] in ("done", "error"):
            for f in s.get("files") or []:
                print(f"  {f}")
            return


def c_media_cutout(a):
    print(f"вырезаю фон: {os.path.basename(a.file)}… (видеокарта, если свободна, иначе процессор — до пары минут)")
    r = j(f"/api/media/cutout?name={urllib.parse.quote(os.path.basename(a.file))}", "POST", raw=open(a.file, "rb").read(), ctype="application/octet-stream")
    print(f"готово за {r['sec']} с · {r['file'].split('/')[-1]}" if r and r.get("ok") else err(r))


def c_media_gallery(a):
    g = j("/api/media/gallery") or []
    out(g, lambda g: print("\n".join(f"{f['name']} · {ago(f['ts'])}  {f['path']}" for f in g) or "Пока ничего не создано."))


def c_media_delete(a):
    if not a.yes:
        return toast('Перемещение в Корзину Windows: добавь --yes после проверки путей')
    out(post('/api/media/delete', {'paths': a.paths}), lambda d: print(json.dumps(d, ensure_ascii=False, indent=2)))


def c_media_trash(a):
    out(j('/api/media/trash'), lambda d: print(json.dumps(d, ensure_ascii=False, indent=2)))


def c_media_restore(a):
    out(post('/api/media/restore/' + a.id, {}), lambda d: print(json.dumps(d, ensure_ascii=False, indent=2)))


# ================================================================ УПРАВЛЕНИЕ
MODE_TXT = {"auto": "Ступень поднимает Диспетчер: застревание, просьба модели (escalate), твоя оценка шага «Плохо» и ниже.",
            "manual": "Ступень меняешь только ты — списком на карточке сессии (или фиксацией)."}
PERMS_TXT = {"normal": "Каждая команда Windows ждёт «Разрешить».", "light": "Лайт-контроль: обычные команды сразу; удаление/установка спросят; реестр и система — запрещено.",
             "bypass": "ПОЛНЫЙ ДОСТУП К ПК: мост выполняет любые команды агентов без проверок."}


def c_manage_show(a):
    S, st, L, b, m = j("/api/d/settings"), j("/api/d/state"), j("/api/d/ladder"), j("/api/bridge"), j("/api/models")

    def show(_):
        if S and not S.get("error"):
            print(f"Эскалация: {'Авто' if S['mode'] == 'auto' else 'Вручную'} — {MODE_TXT[S['mode']]}")
            print(f"Разрешения: {PERM_NAME.get(S['perms'], 'обычные')} — {PERMS_TXT.get(S['perms'], '')}")
        print("\nЯзыковые модели:")
        for x in m or []:
            print(f"  {x['id']:<11} {'[загружена]' if x.get('loaded') else '[загружается…]' if x.get('loading') else '[ ]'} {x['name']}")
        gp = (L or {}).get("global_pin")
        print(f"\nФиксация для всех сессий: {'сейчас: ' + pin_txt(gp) if gp else 'сейчас нет — у каждой сессии своя лестница'}")
        if st and not st.get("error"):
            print(f"\nДиспетчер: политика {st['policy']} · загружена: {st.get('running') or '—'} · сессий {len(st.get('sessions') or {})} · "
                  f"{'УСТУПИЛ WINDOWS' if st.get('yielding_to_windows') else 'Windows хватает памяти'} · консультант: {'работает' if st.get('consult_running') else 'ждёт ночи'}")
        so = (b or {}).get("session_ok") or []
        print(f"\nМост: {'без вопроса (на сессию): ' + ', '.join(x['agent'] + ' · ' + x['session'] for x in so) if so else 'разрешений «на сессию» нет'}")
        for h in ((b or {}).get("history") or [])[:a.history]:
            print(f"  {time.strftime('%H:%M:%S', time.localtime(h['ts']))} {h['agent']}: {h['command'][:90]} → {h['decision']} {h.get('code') if h.get('code') is not None else ''}")
    out({"settings": S, "state": st, "ladder": L, "bridge": b, "models": m}, show)


def c_manage_mode(a):
    r = post("/api/d/settings", {"mode": a.mode}); toast(f"Эскалация: {'Авто' if a.mode == 'auto' else 'Вручную'}" if r and r.get("ok") else err(r))


def c_manage_perms(a):
    if a.perms == "bypass" and not a.yes:
        return toast("Полный доступ к ПК — точно? Добавь --yes (на странице — второе нажатие)")
    r = post("/api/d/settings", {"perms": a.perms})
    toast({"normal": "Обычные разрешения", "light": "Лайт-контроль включён", "bypass": "Bypass: полный доступ включён"}[r["perms"]] if r and r.get("ok") else err(r))


def c_manage_load(a):
    if a.model == "monster" and not a.yes:
        return toast("Точно? Windows останется ~4 ГБ — добавь --yes")
    toast(f"Загружаю {a.model} — до 4 минут")
    r = post("/api/load", {"model": a.model})
    toast(f"{r['model']} загружена за {r['sec']} с" if r and r.get("ok") else f"Не вышло загрузить{': ' + r['error'] if r and r.get('error') else ''}")


def c_manage_unload(a):
    post("/api/unload"); toast("Модели выгружены")


def c_manage_pin(a):
    r = post("/api/d/pin", {"model": a.model, "think": a.think, "agent": a.form, "skills": a.skill})
    toast("Зафиксировано для всех сессий — лестница выключена" if r and r.get("ok") else err(r))


def c_manage_unpin(a):
    post("/api/d/pin", {"clear": True}); toast("Фиксация снята")


def c_agents_skills(a):
    def show(data):
        for s in data.get("skills", []):
            print(f"{s['id']} · ~{s['tokens']} токенов · {s['name']}")
    out(j("/api/d/skills"), show)


def c_manage_pair(a):
    r = post("/api/d/settings", {"pair_x2": a.action == "on"})
    toast("Настройка двух слотов сохранена" if r and r.get("ok") else err(r))


def c_manage_sok_clear(a):
    r = post("/api/bridge/clear"); toast(f"Отозвано разрешений: {r['cleared']} — каждая команда снова спросит" if r and r.get("ok") else err(r))


def c_steps_list(a):
    L = j(f"/api/d/steps?n={a.n}") or []

    def show(L):
        for s in L:
            print(f"{s['id']:>5} {time.strftime('%d.%m %H:%M', time.localtime(s['ts_start'])) if s.get('ts_start') else '':<11} "
                  f"{('консультант' if s['kind'] == 'consult' else s.get('agent') or ''):<10} {(s.get('session') or '').split(':')[-1][:12]:<12} ход {s.get('turn')} "
                  f"· оценка {s.get('user_score') or '—'} · сложн. {s.get('user_complexity') if s.get('user_complexity') is not None else '—'} · {(s.get('user_preview') or '')[:70]}")
        if not L:
            print("Шагов пока нет.")
    out(L, show)


def c_steps_save(a):
    f = {}
    if a.score is not None:
        f["user_score"] = None if a.score == 0 else a.score
    if a.cx is not None:
        f["user_complexity"] = None if a.cx < 0 else a.cx
    if a.note is not None:
        f["user_note"] = a.note or None
    if a.text:                                      # 07.10: поле «текст задачи» в строке таблицы
        f["user_preview"] = a.text
    r = post("/api/d/steps/edit", {"id": a.id, "fields": f}); toast(f"Шаг {a.id} сохранён" if r and r.get("ok") else err(r))


def c_steps_delete(a):
    if not a.yes:
        return toast("точно? добавь --yes (шаг уйдёт в корзину, вернуть — cupctl steps restore)")
    r = post("/api/d/steps/delete", {"id": a.id}); toast("Шаг в корзине" if r and r.get("ok") else err(r))


def c_steps_merge(a):
    ids = sorted(a.ids)
    if len(ids) < 2:
        return toast("Отметь хотя бы два шага")
    r = post("/api/d/steps/merge", {"into": ids[0], "ids": ids[1:]})
    toast(f"Слито в шаг {ids[0]}: {', '.join(map(str, ids[1:]))} → корзина" if r and r.get("ok") else err(r))


def c_steps_move(a):
    r = post("/api/d/steps/move_rating", {"from": a.src, "to": a.dst}); toast(f"Оценка перенесена: {a.src} → {a.dst}" if r and r.get("ok") else err(r))


def c_steps_trash(a):
    T = j("/api/d/steps/trash?n=30") or []
    out(T, lambda T: print("\n".join(f"шаг {t['step_id']} · {t['why']} · {ago(t['ts'])} · {(t['row'].get('user_preview') or '')[:80]}" for t in T) or "пусто"))


def c_steps_restore(a):
    r = post("/api/d/steps/restore", {"id": a.id}); toast("Шаг возвращён" if r and r.get("ok") else err(r))


def c_steps_csv(a):
    with urllib.request.urlopen(URL + "/api/steps.csv", timeout=60) as r:
        open(a.out, "wb").write(r.read())
    print(f"→ {a.out}")


def c_cleanup_scan(a):
    s = j("/api/cleanup/scan")
    if not s or s.get("error"):
        return print(err(s))

    def show(s):
        fb = lambda b: "" if b is None else f"{b / 1073741824:.1f} ГБ" if b >= 1073741824 else f"{round(b / 1048576)} МБ" if b >= 1048576 else f"{round(b / 1024)} КБ"
        g = None
        for c in s["cats"]:
            if c["group"] != g:
                g = c["group"]; print(f"\n{g}")
            print(f"  {c['id']:<22} {c['title']}{' [ценное]' if c.get('risk') == 'valuable' else ''}  {fb(c.get('bytes'))}{' · ' + str(c['count']) if c.get('count') is not None else ''}"
                  f"{'  [' + c['blocked'] + ']' if c.get('blocked') else ''}")
    out(s, show)


def c_cleanup_run(a):
    """«Очистить выбранное» (ids) или «Снести всё…» (--all + --phrase снести [+ --valuable])"""
    s = j("/api/cleanup/scan") or {"cats": []}
    cats = {c["id"]: c for c in s["cats"]}
    if a.all:
        what = [c for c in cats if not cats[c].get("blocked") and (a.valuable or cats[c].get("risk") != "valuable")]
    else:
        what = a.ids
    if not what:
        return toast("ничего не выбрано")
    if not a.yes:
        return toast(("Вы понимаете, что сейчас снесёте всё к чертям?" if a.all else "Вы понимаете, что выбранное будет стёрто насовсем?") + " — добавь --yes")
    r = post("/api/cleanup/run", {"what": what, "ack": True, "valuable": any(cats.get(i, {}).get("risk") == "valuable" for i in what), "phrase": a.phrase if a.all else None})
    if not r or not r.get("ok"):
        return toast(err(r))
    while True:
        time.sleep(1)
        jb = j(f"/api/cleanup/job/{r['job']}")
        if not jb or jb.get("error"):
            return print("задача потеряна — пересчитай")
        if jb["state"] == "running":
            print(f"чищу: {jb.get('cur') or '…'} · готово {len(jb.get('done') or {})} из {len(jb['ids'])}")
            continue
        print(f"{'Готово' if jb['state'] == 'done' else 'Ошибка: ' + (jb.get('error') or '')}")
        for k, v in (jb.get("done") or {}).items():
            print(f"  {k}: {v}")
        return


# ================================================================ привязка «кнопка ЦУП → команда» (источник правды для `cupctl buttons`)
BUTTONS = [
    ("Состояние (левая панель)", "status"),
    ("Подтверждения Windows — список", "bridge"),
    ("Подтверждения Windows — «Разрешить» / «На эту сессию» / «Запретить»", "bridge-decide <id> allow|allow_session|deny [--note почему]"),
    ("Чат — «Разговоры» (список)", "chat list"), ("Чат — клик по разговору", "chat open <id>"), ("Чат — «Новый»", "chat new"),
    ("Чат — ✎ переименовать", "chat rename <id> \"название\""), ("Чат — × удалить (второе нажатие)", "chat delete <id> --yes"),
    ("Чат — поле ввода: строка оценки (c-est)", "chat estimate \"текст\" [--chat id] [--preload]"),
    ("Чат — «Отправить» (+ модель, «думает», «файлы Offline», «интернет»)", "chat send \"текст\" [--chat id] [--model auto] [--think] [--no-files] [--web]"),
    ("Чат — «Сжать»", "chat compact <id> [--model auto]"), ("Чат — оценка ответа «Не справилась / Нормально / Справилась»", "chat rate <id> bad|ok|good"),
    ("Чат — список моделей", "chat models"), ("Чат — перетащить файл в Offline", "chat upload <файл>"), ("Чат — что в Offline", "chat offline"),
    ("Чат — «Голос» (распознавание)", "chat stt <wav>"), ("Чат — ▶ озвучить", "chat tts \"текст\" --voice irina --out a.wav"),
    ("Агенты — карточки запусков", "agents list"),
    ("Агенты — «Запустить в окне терминала» + «Параметры запуска»", "agents start --agent opencode --project X [--profile auto|core|slim|stock] [--pin gen[:think]] [--form core|slim|full] [--once]"),
    ("Агенты — «Выбрать…» (дерево F:\\Documents) / «Создать и выбрать»", "agents dirs [путь] · agents mkdir <путь> <имя>"),
    ("Агенты — «Продолжить»", "agents resume <rid>"), ("Агенты — «Транскрипт»", "agents transcript <rid> [--last N]"),
    ("Окно агента — печатать с клавиатуры + Enter", "agents say <rid> \"текст\" [--file f] [--no-enter]"),
    ("Окно агента — клавиши (Esc, Ctrl+C, стрелки)", "agents key <rid> Escape|C-c|Up …"),
    ("Агенты — «Все шаги»", "agents steps <rid>"), ("Агенты — ползунок оценки шага (1–7)", "step rate <step_id> <1..7>"),
    ("Агенты — ползунок «твоя сложность» (0–10)", "step cx <step_id> <0..10>"),
    ("Агенты — «Ещё» → «Зафиксировать» / «Изменить фиксацию»", "agents pin <rid> [--model gen] [--think] [--form core] [--once]"),
    ("Агенты — «Ещё» → «Снять»", "agents unpin <rid>"), ("Агенты — «Ещё» → «Скрыть»", "agents hide <rid>"),
    ("Агенты — список «ступень (вручную)»", "agents rung <session> <n>"),
    ("Агенты — «Ещё» → «Консультанту» (досье)", "agents ask <rid> [--no-dossier]"), ("Агенты — досье → «В очередь»", "agents ask-send <rid> --question-file f [--no-transcript] [--no-dossier]"),
    ("Агенты — «Не отправлять» (ответ консультанта)", "consult skip <id>"),
    ("Консультант — очередь и окно", "consult list"), ("Консультант — начало/конец окна, «до часа / до победного»", "consult window --start 01:00 --end 08:00|done"),
    ("Консультант — «Выполнить очередь сейчас» / «Остановить после текущего»", "consult drain on|off"),
    ("Консультант — «В очередь на ночь»", "consult add --project P \"вопрос\""), ("Консультант — «Отчёт» / «Показать»", "consult show <id>"),
    ("Консультант — «Сейчас» (второе нажатие)", "consult run <id> --yes"), ("Консультант — «Убрать»", "consult cancel <id>"),
    ("Консультант — «Остановить» идущую (второе нажатие)", "consult stop <id> --yes"),
    ("Консультант — «Изменить» → «Сохранить»", "consult edit <id> --question-file f"),
    ("Медиа — состояние и виды", "media state"), ("Медиа — «Запустить ComfyUI» / «Выключить»", "media toggle [start|stop]"),
    ("Медиа — «Создать» (+ «Выбрать картинку — первый кадр»)", "media gen --kind K \"описание\" [--image файл]"),
    ("Медиа — «Вырезать фон» → «Выбрать картинку»", "media cutout <файл>"), ("Медиа — «Готовое»", "media gallery"),
    ('Медиа — в Корзину выбранное', 'media delete <path> [path ...] --yes'),
    ('Медиа — Корзина и восстановление', 'media trash / media restore <id>'),
    ("Управление — вся вкладка (режимы, модели, фиксация, Диспетчер, мост)", "manage show"),
    ("Управление — «Эскалация: Авто / Вручную»", "manage mode auto|manual"),
    ("Управление — «Разрешения: Обычные / Лайт-контроль / Bypass»", "manage perms normal|light|bypass [--yes]"),
    ("Управление — «Загрузить» (модель)", "manage load <model> [--yes для monster]"), ("Управление — «Выгрузить всё»", "manage unload"),
    ("Управление — «Зафиксировать для всех»", "manage pin [--model m] [--think] [--form f]"), ("Управление — «Снять» (глобальная фиксация)", "manage unpin"),
    ("Управление — «Сбросить „на эту сессию“»", "manage sok-clear"),
    ("Управление — таблица шагов «скачать CSV»", "steps csv --out f.csv"),
    ("Шаги — ручная правка: таблица / «Обновить»", "steps list [--n 80]"), ("Шаги — «Сохранить» в строке", "steps save <id> [--score 1..7|0] [--cx 0..10|-1] [--note t] [--text задача]"),
    ("Шаги — «Удалить» (второе нажатие)", "steps delete <id> --yes"), ("Шаги — «Слить отмеченные в самый ранний»", "steps merge <id> <id> …"),
    ("Шаги — «Перенести» оценку", "steps move <from> <to>"), ("Шаги — «Корзина шагов»", "steps trash"), ("Шаги — «Вернуть»", "steps restore <id>"),
    ("Уборка — «Посчитать заново»", "cleanup scan"), ("Уборка — «Очистить выбранное» → «Да, понимаю»", "cleanup run <id> … --yes"),
    ("Уборка — «Снести всё…» → «снести»", "cleanup run --all --phrase снести [--valuable] --yes"),
]


# поля ВЫВОДА страницы (что человек видит) → чем это же увидеть в консоли. Кнопки печатают свой результат сами (toast «» + обновлённое поле),
# поля состояния — командами-«просмотрами»; живые обновления (как страница: поток событий) — `cupctl events`
FIELDS = [
    ("lamps + overall — «Состояние» и пилюля «всё в порядке / внимание»", "status"),
    ("bridge — плашка подтверждений Windows (на всех вкладках) + число в заголовке окна", "bridge"),
    ("c-list — список разговоров", "chat list"), ("c-msgs — переписка (ответы, рассуждение, инструменты, meta, сводка сжатия)", "chat open <id>"),
    ("c-est — строка под полем ввода (оценка, «сжимаю…», «история сжата»)", "chat estimate … / печатается в chat send и chat compact"),
    ("поток ответа модели (печатается по мере генерации)", "chat send … [--show-reasoning]"),
    ("a-list — карточки запусков (ступень, фиксация, шаг, оценки, консультант)", "agents list"),
    ("drawer «Транскрипт»", "agents transcript <rid>"), ("drawer «Шаги сессии»", "agents steps <rid>"),
    ("окно терминала агента (что видит человек)", "agents screen <rid> [--history N]"),
    ("drawer «Вопрос ночному консультанту» (досье)", "agents ask <rid>"), ("drawer «Консультация №» (отчёт)", "consult show <id>"),
    ("q-night + q-list — окно и очередь консультанта", "consult list"),
    ("m-state, m-kind, m-eta — состояние ComfyUI и виды", "media state"), ("m-status — ход генерации", "печатается в media gen"),
    ("m-cutstatus — вырезание фона", "печатается в media cutout"), ("m-gallery — «Готовое»", "media gallery"),
    ("g-mode-txt, g-perms-txt, g-models, g-pinstate, g-disp, g-sok, g-bridge — вкладка «Управление»", "manage show [--history N]"),
    ("sx-table, sx-trash — «Шаги — ручная правка» и корзина", "steps list / steps trash"),
    ("cl-list, cl-sum, cl-result — «Уборка»", "cleanup scan / печатается в cleanup run"),
    ("всплывающие сообщения (toast)", "строка «» … » после каждой команды-кнопки"),
    ("живые обновления страницы (события Диспетчера: шаги, оценки, фиксации, ступени, консультант)", "events [--for 60]"),
    ("любой вывод «как есть» (JSON ответа пульта)", "--json перед группой: cupctl --json agents list"),
]


def c_buttons(a):
    w = max(len(b) for b, _ in BUTTONS)
    for b, c in BUTTONS:
        print(f"{b:<{w}}  →  cupctl {c}")


def c_fields(a):
    w = max(len(b) for b, _ in FIELDS)
    for b, c in FIELDS:
        print(f"{b:<{w}}  →  cupctl {c}")


def c_events(a):
    """поток событий, по которому страница обновляется сама (/api/events, SSE): печатает их по мере прихода"""
    end = time.time() + a.for_s if a.for_s else None
    try:
        with urllib.request.urlopen(URL + "/api/events", timeout=a.for_s + 5 if a.for_s else 3600) as r:
            ev = None
            for line in r:
                line = line.decode("utf-8", "replace").rstrip("\n")
                if line.startswith("event:"):
                    ev = line[6:].strip()
                elif line.startswith("data:"):
                    print(f"{time.strftime('%H:%M:%S')} {ev or 'event'} {line[5:].strip()}", flush=True)
                if end and time.time() > end:
                    return
    except Exception as e:
        if not (end and time.time() > end):
            print(f"[поток прервался: {e}]")


# ================================================================ разбор аргументов
def main():
    global JSON
    P = argparse.ArgumentParser(prog="cupctl", description="консольный дублёр ЦУП: каждая кнопка — команда (cupctl buttons)")
    P.add_argument("--json", action="store_true", help="сырой ответ пульта")
    sp = P.add_subparsers(dest="grp", required=True)
    add = lambda sub, name, fn, **kw: (lambda p: (p.set_defaults(fn=fn), p)[1])(sub.add_parser(name, **kw))

    add(sp, "buttons", c_buttons, help="таблица «кнопка ЦУП → команда»")
    add(sp, "fields", c_fields, help="таблица «поле вывода ЦУП → команда»")
    p = add(sp, "events", c_events, help="живые события (как страница обновляется)"); p.add_argument("--for", dest="for_s", type=int, default=0, help="секунд (0 — пока не прервёшь)")
    add(sp, "status", c_status, help="левая панель «Состояние»")
    add(sp, "bridge", c_bridge, help="подтверждения Windows (ожидают)")
    p = add(sp, "bridge-decide", c_bridge_decide, help="«Разрешить» / «На эту сессию» / «Запретить»"); p.add_argument("id"); p.add_argument("decision", choices=["allow", "allow_session", "deny"]); p.add_argument("--note", help="почему (агенту)")

    g = sp.add_parser("chat", help="вкладка «Чат»").add_subparsers(dest="act", required=True)
    add(g, "list", c_chat_list); add(g, "new", c_chat_new); add(g, "models", c_chat_models); add(g, "offline", c_chat_offline)
    p = add(g, "open", c_chat_open); p.add_argument("id")
    p = add(g, "rename", c_chat_rename); p.add_argument("id"); p.add_argument("title")
    p = add(g, "delete", c_chat_delete); p.add_argument("id"); p.add_argument("--yes", action="store_true")
    p = add(g, "estimate", c_chat_estimate); p.add_argument("text"); p.add_argument("--chat"); p.add_argument("--preload", action="store_true")
    p = add(g, "send", c_chat_send); p.add_argument("text"); p.add_argument("--chat"); p.add_argument("--model", default="auto")
    p.add_argument("--think", action="store_true"); p.add_argument("--no-files", action="store_true"); p.add_argument("--show-reasoning", action="store_true")
    p.add_argument('--web', action='store_true', help='поиск и чтение страниц; недоступно моделям без сети')
    p = add(g, "compact", c_chat_compact); p.add_argument("id"); p.add_argument("--model", default="auto")
    p = add(g, "rate", c_chat_rate); p.add_argument("id"); p.add_argument("verdict", choices=["bad", "ok", "good"])
    p = add(g, "upload", c_chat_upload); p.add_argument("file")
    p = add(g, "stt", c_chat_stt); p.add_argument("wav")
    p = add(g, "tts", c_chat_tts); p.add_argument("text"); p.add_argument("--voice", default="irina"); p.add_argument("--out", default="tts.wav")

    g = sp.add_parser("agents", help="вкладка «Агенты»").add_subparsers(dest="act", required=True)
    add(g, "list", c_agents_list)
    p = add(g, "dirs", c_agents_dirs); p.add_argument("path", nargs="?", default="")
    p = add(g, "mkdir", c_agents_mkdir); p.add_argument("path"); p.add_argument("name")
    p = add(g, "start", c_agents_start); p.add_argument("--agent", required=True, choices=["claude", "opencode", "hermes", "kimi", "prime"])
    p.add_argument("--project"); p.add_argument("--profile", default="auto", choices=["auto", "core", "slim", "stock"]); p.add_argument("--pin", help="модель[:think]")
    p.add_argument("--form", choices=["core", "slim", "full"]); p.add_argument("--once", action="store_true", help="выбор только на первый шаг")
    p.add_argument("--skill", action="append", default=[], help="skill ID; repeat to select multiple skills")
    add(g, "skills", c_agents_skills)
    for n, fn in (("resume", c_agents_resume), ("steps", c_agents_steps), ("unpin", c_agents_unpin), ("hide", c_agents_hide)):
        add(g, n, fn).add_argument("rid")
    p = add(g, "transcript", c_agents_transcript); p.add_argument("rid"); p.add_argument("--last", type=int, default=0)
    p = add(g, "say", c_agents_say, help="напечатать в окно агента + Enter"); p.add_argument("rid"); p.add_argument("text", nargs="?")
    p.add_argument("--file"); p.add_argument("--no-enter", action="store_true")
    p = add(g, "key", c_agents_key, help="клавиши в окно агента (Escape, C-c, Up…)"); p.add_argument("rid"); p.add_argument("keys", nargs="+")
    p = add(g, "screen", c_agents_screen, help="экран окна агента текстом"); p.add_argument("rid"); p.add_argument("--history", type=int, default=0)
    p = add(g, "pin", c_agents_pin); p.add_argument("rid"); p.add_argument("--model"); p.add_argument("--think", action="store_true")
    p.add_argument("--form", choices=["core", "slim", "full"]); p.add_argument("--once", action="store_true")
    p.add_argument("--skill", action="append", default=[])
    p = add(g, "rung", c_agents_rung); p.add_argument("session"); p.add_argument("rung", type=int)
    p = add(g, "ask", c_agents_ask); p.add_argument("rid"); p.add_argument("--no-dossier", action="store_true")
    p = add(g, "ask-send", c_agents_ask_send); p.add_argument("rid"); p.add_argument("--question"); p.add_argument("--question-file")
    p.add_argument("--no-transcript", action="store_true"); p.add_argument("--no-dossier", action="store_true")

    g = sp.add_parser("step", help="ползунки оценки шага").add_subparsers(dest="act", required=True)
    p = add(g, "rate", c_step_rate); p.add_argument("id", type=int); p.add_argument("score", type=int, choices=range(1, 8))
    p = add(g, "cx", c_step_cx); p.add_argument("id", type=int); p.add_argument("value", type=int, choices=range(0, 11))

    g = sp.add_parser("consult", help="ночной консультант").add_subparsers(dest="act", required=True)
    add(g, "list", c_consult_list)
    p = add(g, "window", c_consult_window); p.add_argument("--start", default="01:00"); p.add_argument("--end", default="08:00")
    p = add(g, "drain", c_consult_drain); p.add_argument("state", choices=["on", "off"])
    p = add(g, "add", c_consult_add); p.add_argument("question"); p.add_argument("--project", required=True)
    for n, fn in (("show", c_consult_show), ("cancel", c_consult_cancel), ("skip", c_consult_skip)):
        add(g, n, fn).add_argument("id", type=int)
    p = add(g, "run", c_consult_run); p.add_argument("id", type=int); p.add_argument("--yes", action="store_true")
    p = add(g, "stop", c_consult_stop); p.add_argument("id", type=int); p.add_argument("--yes", action="store_true")
    p = add(g, "edit", c_consult_edit); p.add_argument("id", type=int); p.add_argument("--question"); p.add_argument("--question-file")

    g = sp.add_parser("media", help="вкладка «Медиа»").add_subparsers(dest="act", required=True)
    add(g, "state", c_media_state); add(g, "gallery", c_media_gallery)
    p = add(g, "toggle", c_media_toggle); p.add_argument("action", nargs="?", choices=["start", "stop"])
    p = add(g, "gen", c_media_gen); p.add_argument("prompt"); p.add_argument("--kind", required=True); p.add_argument("--image")
    p = add(g, "cutout", c_media_cutout); p.add_argument("file")
    p = add(g, 'delete', c_media_delete); p.add_argument('paths', nargs='+'); p.add_argument('--yes', action='store_true')
    add(g, 'trash', c_media_trash)
    p = add(g, 'restore', c_media_restore); p.add_argument('id')

    g = sp.add_parser("manage", help="вкладка «Управление»").add_subparsers(dest="act", required=True)
    p = add(g, "show", c_manage_show); p.add_argument("--history", type=int, default=10)
    p = add(g, "mode", c_manage_mode); p.add_argument("mode", choices=["auto", "manual"])
    p = add(g, "perms", c_manage_perms); p.add_argument("perms", choices=["normal", "light", "bypass"]); p.add_argument("--yes", action="store_true")
    p = add(g, "load", c_manage_load); p.add_argument("model"); p.add_argument("--yes", action="store_true")
    add(g, "unload", c_manage_unload); add(g, "unpin", c_manage_unpin); add(g, "sok-clear", c_manage_sok_clear)
    p = add(g, "pin", c_manage_pin); p.add_argument("--model"); p.add_argument("--think", action="store_true"); p.add_argument("--form", choices=["core", "slim", "full"])
    p.add_argument("--skill", action="append", default=[])
    p = add(g, "pair", c_manage_pair); p.add_argument("action", choices=["on", "off"])

    g = sp.add_parser("steps", help="«Шаги — ручная правка» и CSV").add_subparsers(dest="act", required=True)
    p = add(g, "list", c_steps_list); p.add_argument("--n", type=int, default=80)
    p = add(g, "save", c_steps_save); p.add_argument("id", type=int); p.add_argument("--score", type=int, help="1..7, 0 — снять")
    p.add_argument("--cx", type=int, help="0..10, -1 — снять"); p.add_argument("--note"); p.add_argument("--text", help="текст задачи шага")
    p = add(g, "delete", c_steps_delete); p.add_argument("id", type=int); p.add_argument("--yes", action="store_true")
    p = add(g, "merge", c_steps_merge); p.add_argument("ids", type=int, nargs="+")
    p = add(g, "move", c_steps_move); p.add_argument("src", type=int); p.add_argument("dst", type=int)
    add(g, "trash", c_steps_trash)
    p = add(g, "restore", c_steps_restore); p.add_argument("id", type=int)
    p = add(g, "csv", c_steps_csv); p.add_argument("--out", default="agent_steps.csv")

    g = sp.add_parser("cleanup", help="«Уборка за собой»").add_subparsers(dest="act", required=True)
    add(g, "scan", c_cleanup_scan)
    p = add(g, "run", c_cleanup_run); p.add_argument("ids", nargs="*"); p.add_argument("--all", action="store_true"); p.add_argument("--phrase")
    p.add_argument("--valuable", action="store_true"); p.add_argument("--yes", action="store_true")

    a = P.parse_args()
    JSON = a.json
    a.fn(a)


if __name__ == "__main__":
    main()
