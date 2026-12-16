"""Рабочая система 01.10: форма агента (core/slim/full), лестница из трёх осей + фильтр контекста, фиксация, оценка до
загрузки, ночной консультант (только чтение), консоль ЦУП с эскалацией по кнопке."""
import json, os, tempfile, threading, time, unittest

import httpx

import tests.test_b1 as T1
import escalation as E
import shape as SH
from consult import Jail

TOOLS_OC = [{"type": "function", "function": {"name": n, "parameters": {"type": "object"}}} for n in ("bash", "read", "edit", "task", "todowrite", "skill")]
LADDER = {"omni-q6": [{"model": "omni-q6", "think": True, "agent": "core"}, {"model": "omni-q6", "think": False, "agent": "slim"},
                      {"model": "omni-q6", "think": True, "agent": "slim"}, {"model": "omni-q6", "think": True, "agent": "full"},
                      {"model": "gen", "think": False, "agent": "full"}, {"model": "gen", "think": True, "agent": "full"}]}
LADDER["omni-q6x2"] = [dict(x, model="omni-q6x2" if x["model"] == "omni-q6" else x["model"]) for x in LADDER["omni-q6"]]


class Shape(unittest.TestCase):
    BODY = {"model": "omni-q6", "tools": TOOLS_OC, "messages": [{"role": "system", "content": "You are opencode… <env>\n  Working directory: /p/x\n</env>"},
                                                               {"role": "user", "content": "go"}]}

    def names(self, b):
        return [t["function"]["name"] for t in b["tools"]]

    def test_cwd_with_spaces(self):
        """12.11: a working folder with spaces (F:\\Documents\\Programming\\Agent Tests\\X) must reach the core prompt whole"""
        for s, want in (("<env>\n  Working directory: /mnt/f/Documents/Programming/Agent Tests/Stage0\n  Is directory a git repo: no\n</env>",
                         "/mnt/f/Documents/Programming/Agent Tests/Stage0"),
                        ("Primary working directory: /mnt/f/Documents/My Games/x \nPlatform: linux", "/mnt/f/Documents/My Games/x"),
                        ("The current working directory is `/mnt/f/a b/c`.", "/mnt/f/a b/c"), ("<cwd>/mnt/f/a b</cwd>", "/mnt/f/a b"),
                        ("Working directory: /p/x\n</env>", "/p/x")):
            self.assertEqual(SH.find_cwd(s), want)

    def test_core(self):
        b = SH.shape(self.BODY, "opencode", False, "core", keep=("escalate",))
        self.assertEqual(self.names(b), ["bash", "read", "edit"])
        s = b["messages"][0]["content"]
        self.assertIn("Work loop", s); self.assertNotIn("You are opencode", s); self.assertIn("Working directory: /p/x", s)
        self.assertNotIn("Available skills:", s)
        self.assertNotIn("## Skill:", s)

    def test_slim_keeps_native_prompt(self):
        b = SH.shape(self.BODY, "opencode", False, "slim")
        self.assertEqual(self.names(b), ["bash", "read", "edit"])
        self.assertTrue(b["messages"][0]["content"].startswith("You are opencode"))
        self.assertNotIn("Available skills:", b["messages"][0]["content"])
        self.assertNotIn("## Skill:", b["messages"][0]["content"])

    BRIDGE = [{"type": "function", "function": {"name": "bridge_win_cmd", "parameters": {}}}]

    def test_full_and_unknown_agent_untouched(self):
        """07.10: full — родной промпт и все инструменты + в конце заметка про Windows/conda; чужой агент — как есть"""
        body = dict(self.BODY, tools=self.BODY["tools"] + self.BRIDGE)
        b = SH.shape(body, "opencode", False, "full")
        self.assertEqual(b["tools"], body["tools"])
        s = b["messages"][0]["content"]
        self.assertTrue(s.startswith("You are opencode")); self.assertIn("CONDA ON WINDOWS", s)
        self.assertEqual(SH.shape(body, "opencode", False, "full"), b)                 # стабильно — кэш цел
        self.assertIs(SH.shape(self.BODY, "cup", False, "core"), self.BODY)
        a = SH.shape({"system": "You are Claude Code", "tools": [{"name": "Agent"}, {"name": "mcp__bridge__win_cmd"}], "messages": []}, "claude", True, "full")
        self.assertIn("CONDA ON WINDOWS", a["system"])

    def test_no_bridge_tools_gets_honest_windows_note(self):
        """08.10 (живой прогон prime): без инструментов моста — «Windows отсюда недоступна, так и скажи», а не «работай через мост»
        (prime 12 раз искал win_cmd в shell). Во всех формах и когда заметка попала в промпт при запуске"""
        for level in ("core", "slim", "full"):
            s = SH.shape(self.BODY, "opencode", False, level)["messages"][0]["content"]
            self.assertIn("NO access to Windows", s, level); self.assertNotIn("Prefer running builds", s, level)
            s = SH.shape(dict(self.BODY, tools=self.BODY["tools"] + self.BRIDGE), "opencode", False, level)["messages"][0]["content"]
            self.assertIn("CONDA ON WINDOWS", s, level); self.assertNotIn("NO access to Windows", s, level)
        w = SH.windows_note(True)
        b = {"model": "auto", "messages": [{"role": "system", "content": "You are some agent.\n\n" + w}, {"role": "user", "content": "ver"}]}
        s = SH.shape(b, "cup", False, "stock")["messages"][0]["content"]
        self.assertIn("NO access to Windows", s); self.assertTrue(s.startswith("You are some agent."))
        # prime: MCP — не инструменты, а Python-модуль mcp; заметка — как звать мост из Python (во всех формах, один раз)
        bp = {"model": "auto", "tools": [{"type": "function", "function": {"name": "ipython"}}],
              "messages": [{"role": "system", "content": "You are prime.\n\n" + w}, {"role": "user", "content": "ver"}]}
        for level in ("core", "slim", "full", "stock"):
            s = SH.shape(bp, "prime", False, level)["messages"][0]["content"]
            self.assertEqual(s.count("# Windows bridge in THIS agent"), 1, level); self.assertNotIn("NO access to Windows", s, level)

    def test_anthropic(self):
        b = {"system": "You are Claude Code… Primary working directory: /w", "tools": [{"name": "Bash"}, {"name": "Agent"}, {"name": "escalate"}], "messages": []}
        s = SH.shape(b, "claude", True, "core", keep=("escalate",))
        self.assertEqual([t["name"] for t in s["tools"]], ["Bash", "escalate"])
        self.assertIn("Working directory: /w", s["system"])

    def test_stable_within_rung(self):   # кэш: одинаковый вход -> одинаковое начало промпта
        a = SH.shape(self.BODY, "opencode", False, "core")["messages"][0]
        b = SH.shape(self.BODY, "opencode", False, "core")["messages"][0]
        self.assertEqual(a, b)


class ConsultRestart(unittest.TestCase):
    def test_running_consult_requeued_after_restart(self):
        """08.10 (живой прогон): перезапуск Диспетчера посреди консультации — «думает» навсегда; при старте — обратно в очередь"""
        from consult import Consults
        d = tempfile.mkdtemp(); db = os.path.join(d, "j.db")
        c = Consults(db, {"dir": d})
        cid = c.add("s", d, "вопрос"); c.set(cid, status="running")
        c2 = Consults(db, {"dir": d})                                       # «перезапуск»
        self.assertEqual(c2.get(cid)["status"], "queued"); self.assertIn("перезапуском", c2.get(cid)["note"])
        self.assertEqual(c2.next_queued(), cid)


class LadderSystem(unittest.TestCase):
    def esc(self, **kw):
        return E.Escalation(dict(ladder=LADDER, ladder_kind="full+agent", ctx={"omni-q6": 131072, "omni-q6x2": 65536, "omni-q4": 163840, "gen": 65536},
                                 wider={"omni-q6x2": ["omni-q6", "omni-q4"], "omni-q6": ["omni-q4"]}, reserve=8192, **kw))

    def test_order_aware(self):
        lad = self.esc().ladder("omni-q6", aware=True)
        self.assertEqual([(x["model"], x["think"], x["agent"]) for x in lad],
                         [("omni-q6", False, "core"), ("omni-q6", True, "core"), ("omni-q6", False, "slim"), ("omni-q6", True, "slim"),
                          ("omni-q6", True, "full"), ("gen", False, "full"), ("gen", True, "full")])

    def test_not_aware_collapses(self):   # консоль / агент без формы — только новые пары (модель, рассуждение)
        lad = self.esc().ladder("omni-q6", aware=False)
        self.assertEqual([(x["model"], x["think"]) for x in lad], [("omni-q6", False), ("omni-q6", True), ("gen", False), ("gen", True)])

    def test_context_skips_gen_and_goes_lateral(self):
        es = self.esc()
        es.step("s", "t", True, "omni-q6x2", 0, 0, None)
        es.state("s")["aware"] = True
        spec, _ = es.rung_spec("s", 90000)               # 90K не влезает в слот 64K → вбок на omni-q6
        self.assertEqual(spec["model"], "omni-q6"); self.assertIn("lateral", spec)
        es.state("s")["rung"] = 5                         # ступень генералиста (64K) — 90K не влезает: пропуск
        spec, _ = es.rung_spec("s", 90000)
        self.assertIsNone(spec)                           # и gen-думает тоже → вершина
        self.assertTrue(any("пропущена" in x for x in es.state("s")["tried"]))


MIRROR = tempfile.mkdtemp(prefix="mirror_")        # тесты не пишут в настоящую F:\Documents\Agents_Utilities\Monster


def start(policy="fujion", **env):
    os.environ["DISPATCHER_POLICY"] = policy
    os.environ["DISPATCHER_MIRROR_DIR"] = MIRROR
    T1.B1.start()


def stop():
    for p in T1.B1.procs:
        p.terminate(); p.wait()
    T1.B1.procs = []
    os.environ["DISPATCHER_POLICY"] = "legacy"


def events_since(n0):
    return [e for e in httpx.get(f"http://127.0.0.1:{T1.FP}/_events").json()[n0:] if e[0] == "start"]


def n_events():
    return len(httpx.get(f"http://127.0.0.1:{T1.FP}/_events").json())


class Live(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        start("fujion")

    @classmethod
    def tearDownClass(cls):
        stop()

    def test_agent_core_at_rung0(self):
        n0 = n_events()
        httpx.post(f"{T1.U}/a/opencode/sh1/v1/chat/completions", timeout=30,
                   json={"model": "omni-q6", "tools": TOOLS_OC, "messages": [{"role": "system", "content": "You are opencode"}, {"role": "user", "content": "x"}]})
        st = events_since(n0)
        self.assertEqual(st[0][3]["tools"], ["bash", "read", "edit"])     # core: базовые (09.10: escalate в fujion выключен)

    def test_console_escalates_by_button(self):
        sid = "cup:c1"
        httpx.post(f"{T1.U}/a/cup/c1/v1/chat/completions", json={"model": "auto", "messages": [{"role": "user", "content": "вопрос 1"}]}, timeout=30)
        self.assertEqual(httpx.post(f"{T1.U}/admin/rate", json={"session": sid, "verdict": "bad"}).json()["effect"], "ступень 1")
        n0 = n_events()
        httpx.post(f"{T1.U}/a/cup/c1/v1/chat/completions", timeout=30,
                   json={"model": "auto", "messages": [{"role": "user", "content": "вопрос 1"}, {"role": "assistant", "content": "ok"}, {"role": "user", "content": "не то"}]})
        ev = events_since(n0)[0]
        self.assertIn(ev[1], ("omni-q6", "omni-q6x2")); self.assertFalse(ev[3]["think"])  # консоль (без форм): ступень 1 = Q6 быстро

    def test_pin(self):
        r = httpx.post(f"{T1.U}/admin/pin", json={"session": "opencode:pn1", "model": "gen", "think": True}).json()
        self.assertEqual(r["pin"]["model"], "gen")
        n0 = n_events()
        httpx.post(f"{T1.U}/a/opencode/pn1/v1/chat/completions", json={"model": "omni-q6", "tools": TOOLS_OC, "messages": [{"role": "user", "content": "x"}]}, timeout=30)
        st = events_since(n0)
        self.assertEqual((st[0][1], st[0][3]["think"]), ("gen", True))
        self.assertNotIn("escalate", st[0][3]["tools"])                                   # фиксация выключает лестницу
        self.assertEqual(httpx.post(f"{T1.U}/admin/pin", json={"session": "opencode:pn1", "clear": True}).json()["cleared"], "opencode:pn1")
        self.assertEqual(httpx.post(f"{T1.U}/admin/pin", json={"model": "free-qwen"}).status_code, 400)

    def test_pin_once_returns_to_ladder_and_prior_pin(self):
        """02.10: фиксация «на один шаг»: действует на ход, чей запрос пришёл первым, потом сама снимается; ступень лестницы
        и прежняя постоянная фиксация возвращаются"""
        U, addr = f"{T1.U}/a/opencode/on1/v1/chat/completions", "opencode:on1"
        ask = lambda msgs: httpx.post(U, json={"model": "auto", "tools": TOOLS_OC, "messages": msgs}, timeout=30)
        m1 = [{"role": "user", "content": "первый"}]
        m2 = m1 + [{"role": "assistant", "content": "ok"}, {"role": "user", "content": "второй"}]
        m3 = m2 + [{"role": "assistant", "content": "ok"}, {"role": "user", "content": "третий"}]
        m4 = m3 + [{"role": "assistant", "content": "ok"}, {"role": "user", "content": "четвёртый"}]
        model_of = lambda msgs: (lambda n0: (ask(msgs), events_since(n0)[0])[1])(n_events())
        sess = lambda: next(s for s, x in httpx.get(f"{T1.U}/admin/ladder").json()["sessions"].items() if x.get("addr") == addr)
        model_of(m1)                                                                       # сессия создана, ход 1 на лестнице
        s_ = sess()
        self.assertEqual(httpx.post(f"{T1.U}/admin/rate", json={"session": s_, "verdict": "bad"}).json()["effect"], "ступень 1")
        rung = lambda: httpx.get(f"{T1.U}/admin/ladder").json()["sessions"][s_]["rung"]
        self.assertEqual(rung(), 1)
        # постоянная фиксация + поверх неё разовая gen
        httpx.post(f"{T1.U}/admin/pin", json={"session": addr, "model": "omni-q6"})
        r = httpx.post(f"{T1.U}/admin/pin", json={"session": addr, "model": "gen", "once": True}).json()
        self.assertTrue(r["pin"]["once"]); self.assertEqual(r["pin"]["prev"]["model"], "omni-q6")
        self.assertEqual(model_of(m2)[1], "gen")                                           # ход 2 — генералист
        self.assertEqual(model_of(m2 + [{"role": "assistant", "content": "x"}, {"role": "tool", "tool_call_id": "t", "content": "r"}])[1], "gen")   # тот же ход — он же
        self.assertEqual(model_of(m3)[1], "omni-q6")                                       # ход 3 — вернулась прежняя постоянная фиксация
        self.assertEqual(rung(), 1)                                                        # ступень лестницы не потеряна
        httpx.post(f"{T1.U}/admin/pin", json={"session": addr, "clear": True})
        # разовая без прежней: после хода — обратно на лестницу (ступень 1 сохранилась)
        httpx.post(f"{T1.U}/admin/pin", json={"session": addr, "model": "gen", "think": True, "once": True})
        ev = model_of(m4)
        self.assertEqual((ev[1], ev[3]["think"]), ("gen", True))
        m5 = m4 + [{"role": "assistant", "content": "ok"}, {"role": "user", "content": "пятый"}]
        ev = model_of(m5)
        self.assertNotEqual((ev[1], ev[3]["think"]), ("gen", True)); self.assertEqual(rung(), 1)
        self.assertNotIn("escalate", ev[3]["tools"])     # 09.10: в fujion инструмента нет (give_up none); лестница — rung() выше

    def test_consult_answer_returns_to_session_and_mirror(self):
        """02.10: ответ консультанта (привязанный к сессии) уходит в Windows-папку и возвращается агенту со следующим ходом человека"""
        d = tempfile.mkdtemp(); open(os.path.join(d, "main.py"), "w").write("print(1)\n")
        U, addr = f"{T1.U}/a/claude/dv1/v1/chat/completions", "claude:dv1"
        ask = lambda msgs: httpx.post(U, json={"model": "auto", "tools": TOOLS_OC, "messages": msgs}, timeout=30)
        tr = lambda: httpx.get(f"{T1.U}/admin/transcript", params={"addr": addr}).json()["messages"][0]["content"]
        m1 = [{"role": "system", "content": "sys"}, {"role": "user", "content": "почини сборку"}]
        ask(m1)
        b = httpx.post(f"{T1.U}/admin/consult/brief", json={"addrs": [addr]}, timeout=60).json()        # досье загруженной моделью (или справка)
        self.assertIn("dossier", b); self.assertTrue(b["has_transcript"])
        cid = httpx.post(f"{T1.U}/admin/consult", json={"project": d, "question": b["question"], "addrs": [addr], "dossier": b["dossier"]}).json()["id"]
        httpx.post(f"{T1.U}/admin/consult/run", json={"id": cid, "wait": True}, timeout=60)
        c = httpx.get(f"{T1.U}/admin/consult/{cid}").json()
        self.assertEqual((c["status"], c["delivery"]), ("done", "pending"))
        self.assertTrue(c["mirror"] and c["mirror"].startswith(MIRROR) and os.path.exists(c["mirror"]))   # копия в Windows-папку
        self.assertNotIn("консультант", tr())                                                             # пока не доставлено
        # то же сообщение (тот же ход, мид-ход) — не доставляем; новое сообщение человека — доставляем на весь ход
        ask(m1 + [{"role": "assistant", "content": "ok"}, {"role": "tool", "tool_call_id": "t", "content": "r"}])
        self.assertNotIn("консультант", tr())
        m2 = m1 + [{"role": "assistant", "content": "ok"}, {"role": "user", "content": "что дальше?"}]
        ask(m2)
        self.assertIn(f"консультация №{cid}", tr())
        self.assertEqual(httpx.get(f"{T1.U}/admin/consult/{cid}").json()["delivery"], "delivered")
        ask(m2 + [{"role": "assistant", "content": "x"}, {"role": "tool", "tool_call_id": "t2", "content": "r"}])
        self.assertIn(f"консультация №{cid}", tr())                                                       # заметка держится весь ход
        ask(m2 + [{"role": "assistant", "content": "ok"}, {"role": "user", "content": "ещё"}])
        self.assertNotIn(f"консультация №{cid}", tr())                                                    # следующий ход — уже нет
        # «Не отправлять»
        cid2 = httpx.post(f"{T1.U}/admin/consult", json={"project": d, "question": "ещё вопрос", "addrs": [addr]}).json()["id"]
        httpx.post(f"{T1.U}/admin/consult/run", json={"id": cid2, "wait": True}, timeout=60)
        self.assertTrue(httpx.post(f"{T1.U}/admin/consult/skip", json={"id": cid2}).json()["ok"])
        self.assertEqual(httpx.post(f"{T1.U}/admin/consult/skip", json={"id": cid2}).status_code, 400)
        # без привязки к сессии — доставлять некуда
        cid3 = httpx.post(f"{T1.U}/admin/consult", json={"project": d, "question": "общий вопрос"}).json()["id"]
        httpx.post(f"{T1.U}/admin/consult/run", json={"id": cid3, "wait": True}, timeout=60)
        self.assertFalse(httpx.get(f"{T1.U}/admin/consult/{cid3}").json().get("delivery"))

    def test_consult_now_stop_queue_keepalive_triage_09_10(self):
        """09.10 (заглушка монстра, живьём): (1) новый ход агента во время «Сейчас» — оценка задачи НЕ выгоняет монстра (ходила мимо
        очереди); (2) запрос ждёт очередь с keep-alive (раньше молчал — kimi рвал на 300 с); (3) «Остановить» идущую консультацию —
        обратно в очередь, агент дождался; (4) клиент ушёл, пока ждал очередь — место в очереди не утекает"""
        d = tempfile.mkdtemp(); open(os.path.join(d, "a.py"), "w").write("x = 1\n")
        FU = f"http://127.0.0.1:{T1.FP}"
        httpx.get(f"{FU}/_slow", params={"model": "monster", "sec": 3})
        try:
            cid = httpx.post(f"{T1.U}/admin/consult", json={"project": d, "question": "вопрос"}).json()["id"]
            httpx.post(f"{T1.U}/admin/consult/run", json={"id": cid})                       # «Сейчас»
            time.sleep(1.0)
            n0 = len(httpx.get(f"{FU}/_events").json())
            res = {}

            def stream():
                with httpx.stream("POST", f"{T1.U}/a/kimi/qk1/v1/chat/completions", timeout=60,
                                  json={"model": "auto", "stream": True, "tools": TOOLS_OC, "messages": [{"role": "user", "content": "новая задача"}]}) as r:
                    res["a"] = b"".join(r.iter_raw()).decode()
            th = threading.Thread(target=stream); th.start()
            time.sleep(2.5)
            ev = httpx.get(f"{FU}/_events").json()[n0:]
            self.assertFalse([e for e in ev if e[0] in ("triage", "start") and e[1] != "monster"], ev)   # монстра никто не выгнал
            r = httpx.post(f"{T1.U}/admin/consult/stop", json={}).json()
            self.assertEqual(r["status"], "queued")
            self.assertIn("остановлено человеком", httpx.get(f"{T1.U}/admin/consult/{cid}").json()["note"])
            th.join(30)
            self.assertIn("FUJION: queue", res["a"]); self.assertIn("[DONE]", res["a"])
            self.assertEqual(httpx.post(f"{T1.U}/admin/consult/stop", json={}).status_code, 400)      # уже не идёт
            # клиент ушёл из очереди — место не утекает
            httpx.post(f"{T1.U}/admin/consult/run", json={"id": cid}); time.sleep(1.0)
            with httpx.stream("POST", f"{T1.U}/a/kimi/qk2/v1/chat/completions", timeout=60,
                              json={"model": "auto", "stream": True, "messages": [{"role": "user", "content": "уйду"}]}) as r:
                next(r.iter_raw())                                                             # первый keep-alive — и закрыли
            httpx.post(f"{T1.U}/admin/consult/stop", json={}); time.sleep(1.0)
            self.assertEqual(sum(httpx.get(f"{T1.U}/admin/state").json()["active"].values()), 0)
        finally:
            httpx.get(f"{FU}/_slow", params={"model": "monster", "sec": 0})
            httpx.post(f"{T1.U}/admin/consult/cancel", json={"id": cid})

    def test_pin_once_set_mid_turn_waits_for_next_step(self):
        """02.10: фиксация «на один шаг», поставленная посреди хода, доигрывает ход как был и начинается со следующего"""
        U, addr = f"{T1.U}/a/opencode/mt1/v1/chat/completions", "opencode:mt1"
        ask = lambda msgs: (lambda n0: (httpx.post(U, json={"model": "auto", "tools": TOOLS_OC, "messages": msgs}, timeout=30), events_since(n0)[0])[1])(n_events())
        m1 = [{"role": "user", "content": "первый"}]
        self.assertNotEqual(ask(m1)[1], "gen")
        httpx.post(f"{T1.U}/admin/pin", json={"session": addr, "model": "gen", "once": True})            # ход 1 ещё идёт
        self.assertNotEqual(ask(m1 + [{"role": "assistant", "content": "x"}, {"role": "tool", "tool_call_id": "t", "content": "r"}])[1], "gen")
        m2 = m1 + [{"role": "assistant", "content": "ok"}, {"role": "user", "content": "второй"}]
        self.assertEqual(ask(m2)[1], "gen")                                                                # следующий шаг — генералист
        m3 = m2 + [{"role": "assistant", "content": "ok"}, {"role": "user", "content": "третий"}]
        self.assertNotEqual(ask(m3)[1], "gen")

    def test_pin_once_scenarios_07_10(self):
        """07.10: разовая фиксация — (1) стоявшая под двумя ключами (адрес и сессия) действует ОДИН шаг; (2) подагент (сессия с parent)
        живёт в шаге родителя: фиксацию видит, не снимает её и не «запускает» раньше времени; (3) постоянная на адресе + разовая на
        сессии → после шага снова постоянная"""
        U, addr = f"{T1.U}/a/opencode/po1/v1/chat/completions", "opencode:po1"
        main, child = {"x-session-affinity": "ses_m1"}, {"x-session-affinity": "ses_k1", "x-parent-session-id": "ses_m1"}
        S = "opencode:ses_m1"

        def ask(msgs, h=main):
            n0 = n_events()
            httpx.post(U, headers=h, json={"model": "auto", "tools": TOOLS_OC, "messages": msgs}, timeout=30)
            return [e for e in events_since(n0) if e[0] == "start"][-1][1]
        turn = lambda i: [{"role": "user", "content": "шаг %d" % j} if k == 0 else {"role": "assistant", "content": "ok"}
                          for j in range(1, i + 1) for k in (0, 1)][:-1]
        tool = lambda msgs: msgs + [{"role": "assistant", "content": "", "tool_calls": [{"id": "t", "type": "function", "function": {"name": "bash", "arguments": "{}"}}]},
                                    {"role": "tool", "tool_call_id": "t", "content": "r"}]
        sub = lambda n: [{"role": "user", "content": "задание подагенту %d" % n}]
        self.assertNotEqual(ask(turn(1)), "gen")                                                     # шаг 1 — лестница
        # (1) старый ЦУП: одна разовая фиксация под двумя ключами — только один шаг
        for k in (addr, S):
            httpx.post(f"{T1.U}/admin/pin", json={"session": k, "model": "gen", "once": True})
        self.assertNotEqual(ask(tool(turn(1))), "gen")                                               # шаг 1 доигрывается как был
        self.assertEqual(ask(turn(2)), "gen")                                                        # шаг 2 — gen
        # (2) подагент посреди шага 2: свой счёт ходов (1), но фиксация родителя действует, и он её не снимает
        self.assertEqual(ask(sub(1), child), "gen")
        self.assertEqual(ask(tool(sub(1)), child), "gen")
        self.assertEqual(ask(tool(turn(2))), "gen")                                                  # родитель всё ещё в шаге 2 на gen
        self.assertNotEqual(ask(turn(3)), "gen")                                                     # шаг 3 — обе копии сняты
        self.assertNotEqual(ask(turn(4)), "gen")
        self.assertEqual({k: v for k, v in httpx.get(f"{T1.U}/admin/ladder").json()["sessions"].items() if k == S}[S]["pin"], None)
        # подагент шага 4 видит разовую, поставленную на сессию РОДИТЕЛЯ посреди шага 4, и не запускает её раньше времени
        httpx.post(f"{T1.U}/admin/pin", json={"session": S, "model": "gen", "once": True})
        self.assertNotEqual(ask(sub(2), {"x-session-affinity": "ses_k2", "x-parent-session-id": "ses_m1"}), "gen")
        self.assertEqual(ask(turn(5)), "gen")
        self.assertEqual(ask(sub(3), {"x-session-affinity": "ses_k3", "x-parent-session-id": "ses_m1"}), "gen")
        self.assertNotEqual(ask(turn(6)), "gen")
        # (3) постоянная на адресе + разовая на сессии
        httpx.post(f"{T1.U}/admin/pin", json={"session": addr, "model": "omni-q4"})
        httpx.post(f"{T1.U}/admin/pin", json={"session": S, "model": "gen", "once": True})
        self.assertEqual(ask(tool(turn(6))), "omni-q4")                                              # шаг 6 доигрывается на постоянной
        self.assertEqual(ask(turn(7)), "gen")
        self.assertEqual(ask(turn(8)), "omni-q4")                                                    # после — снова постоянная
        httpx.post(f"{T1.U}/admin/pin", json={"session": addr, "clear": True})

    def test_rating_a_once_pinned_step_counts(self):
        """07.10 (живой прогон): оценка шага, сделанного под разовой фиксацией, действует на лестницу ПОСЛЕ шага.
        Раньше: «Очень плохо» → ступень 6 → разовая gen → «Хорошо» («память провала сброшена») → следующий шаг снова со ступени 6"""
        U, S = f"{T1.U}/a/opencode/rp1/v1/chat/completions", "opencode:ses_rp1"
        h = {"x-session-affinity": "ses_rp1"}
        turn = lambda i: [{"role": "user", "content": "шаг %d" % j} if k == 0 else {"role": "assistant", "content": "ok"}
                          for j in range(1, i + 1) for k in (0, 1)][:-1]
        ask = lambda i: httpx.post(U, headers=h, json={"model": "auto", "tools": TOOLS_OC, "messages": turn(i)}, timeout=30)
        rung = lambda: httpx.get(f"{T1.U}/admin/ladder").json()["sessions"][S]["rung"]
        rate = lambda sc: httpx.post(f"{T1.U}/admin/step/rate", json={"session": S, "score": sc}).json()
        ask(1); rate(2)
        high = rung(); self.assertGreater(high, 0)
        httpx.post(f"{T1.U}/admin/pin", json={"session": S, "model": "gen", "once": True})
        ask(2)                                                       # шаг 2 — gen
        self.assertIn("сброшена", rate(5)["effect"])
        ask(3)
        self.assertEqual(rung(), 0)                                  # «Хорошо» на шаге gen — лестница с базы
        rate(2); high = rung()
        httpx.post(f"{T1.U}/admin/pin", json={"session": S, "model": "gen", "once": True})
        ask(4); rate(3)                                              # «Плохо» на шаге gen — ступень вверх от снимка
        ask(5)
        self.assertEqual(rung(), high + 1)

    def test_x2_siblings_and_parallel(self):
        """07.10: одинарная ↔ двойная одной модели — без перезагрузки туда-обратно; подагент того же запуска — не «параллельно»"""
        load = lambda m: httpx.post(f"{T1.U}/v1/chat/completions", json={"model": m, "messages": [{"role": "user", "content": "x"}]}, timeout=30)
        ask = lambda addr, msgs, h=None: (lambda n0: (httpx.post(f"{T1.U}/a/opencode/{addr}/v1/chat/completions", headers=h or {}, timeout=30,
                                                             json={"model": "auto", "tools": TOOLS_OC, "messages": msgs}),
                                                     [e for e in events_since(n0) if e[0] == "start"][-1][1])[1])(n_events())
        m = [{"role": "user", "content": "задача"}]
        # загружена двойная, сессия просит одинарную (база omni-q4) — остаётся на двойной, контекст влезает
        load("omni-q4x2")
        self.assertEqual(ask("xa1", m, {"x-session-affinity": "sxa1"}), "omni-q4x2")
        # загружена одинарная, параллельной работы другого запуска нет (только подагент того же адреса) — одинарная, не x2
        load("omni-q4")
        httpx.post(f"{T1.U}/admin/_forget_seen")
        ask("xa1", m, {"x-session-affinity": "sxa1"})
        self.assertEqual(ask("xa1", [{"role": "user", "content": "подзадача"}], {"x-session-affinity": "sxa1c", "x-parent-session-id": "sxa1"}), "omni-q4")
        log = httpx.get(f"{T1.U}/admin/log?n=1").json()[0]
        self.assertNotIn("x2", log["model"])
        # 07.10: а другой ЗАПУСК работает параллельно на той же одинарной — переходим на двойную (у каждого свой слот и кэш)
        self.assertEqual(ask("xb1", [{"role": "user", "content": "другой агент"}], {"x-session-affinity": "sxb1"}), "omni-q4x2")

    def test_manual_step_editing(self):
        """07.10: ручная правка шагов — правка оценки, перенос оценки, слияние (телеметрия суммируется), удаление в корзину и возврат"""
        U = f"{T1.U}/a/opencode/sx1/v1/chat/completions"
        m = [{"role": "user", "content": "шаг один"}]
        httpx.post(U, json={"model": "auto", "tools": TOOLS_OC, "messages": m}, timeout=30)
        m2 = m + [{"role": "assistant", "content": "ok"}, {"role": "user", "content": "шаг два"}]
        httpx.post(U, json={"model": "auto", "tools": TOOLS_OC, "messages": m2}, timeout=30)
        S = httpx.get(f"{T1.U}/admin/steps", params={"addr": "opencode:sx1"}).json()
        b, a = S[0], S[1]                                                     # новые сверху
        P = lambda p, j: httpx.post(f"{T1.U}/admin/steps/{p}", json=j).json()
        self.assertEqual(P("edit", {"id": a["id"], "fields": {"user_score": 6, "user_complexity": 3, "user_note": "норм"}})["step"]["user_label"], "Отлично")
        self.assertEqual(httpx.post(f"{T1.U}/admin/steps/edit", json={"id": a["id"], "fields": {"user_score": 9}}).status_code, 400)
        P("move_rating", {"from": a["id"], "to": b["id"]})
        g = {x["id"]: x for x in httpx.get(f"{T1.U}/admin/steps", params={"addr": "opencode:sx1"}).json()}
        self.assertEqual((g[b["id"]]["user_score"], g[a["id"]]["user_score"]), (6, None))
        r = P("merge", {"into": a["id"], "ids": [b["id"]]})["step"]
        self.assertEqual(r["requests"], (a["requests"] or 0) + (b["requests"] or 0)); self.assertEqual(r["user_score"], 6)   # оценка пришла со слитого
        self.assertEqual(len(httpx.get(f"{T1.U}/admin/steps", params={"addr": "opencode:sx1"}).json()), 1)
        self.assertTrue(any(t["step_id"] == b["id"] and "слит" in t["why"] for t in httpx.get(f"{T1.U}/admin/steps/trash").json()))
        self.assertTrue(P("delete", {"id": a["id"]})["ok"])
        self.assertEqual(httpx.get(f"{T1.U}/admin/steps", params={"addr": "opencode:sx1"}).json(), [])
        self.assertTrue(P("restore", {"id": a["id"]})["ok"])
        self.assertEqual([x["id"] for x in httpx.get(f"{T1.U}/admin/steps", params={"addr": "opencode:sx1"}).json()], [a["id"]])
        # 07.10 (живой прогон claude): слитый шаг берёт последний ход — продолжение хода не открывает пустой шаг;
        # номер нового шага не повторяет номер из корзины (слитый b)
        m3 = m2 + [{"role": "assistant", "content": "", "tool_calls": [{"id": "c1", "type": "function", "function": {"name": "bash", "arguments": "{}"}}]},
                   {"role": "tool", "tool_call_id": "c1", "content": "ok"}]
        httpx.post(U, json={"model": "auto", "tools": TOOLS_OC, "messages": m3}, timeout=30)
        self.assertEqual([x["id"] for x in httpx.get(f"{T1.U}/admin/steps", params={"addr": "opencode:sx1"}).json()], [a["id"]])
        httpx.post(U, json={"model": "auto", "tools": TOOLS_OC, "messages": m3 + [{"role": "assistant", "content": "готово"},
                                                                                     {"role": "user", "content": "шаг три"}]}, timeout=30)
        S = httpx.get(f"{T1.U}/admin/steps", params={"addr": "opencode:sx1"}).json()
        self.assertEqual(len(S), 2); self.assertGreater(S[0]["id"], b["id"])

    def test_opencode_attached_media_message_is_not_a_turn(self):
        """02.10: «Attached media from tool result…» (opencode кладёт от имени пользователя после чтения картинки) — не ход человека"""
        U = f"{T1.U}/a/opencode/am1/v1/chat/completions"
        ask = lambda msgs: httpx.post(U, json={"model": "auto", "tools": TOOLS_OC, "messages": msgs}, timeout=30)
        m1 = [{"role": "system", "content": "sys"}, {"role": "user", "content": "задача"}]
        ask(m1)
        m2 = m1 + [{"role": "assistant", "content": "", "tool_calls": [{"id": "c1", "type": "function", "function": {"name": "read", "arguments": "{}"}}]},
                   {"role": "tool", "tool_call_id": "c1", "content": "Image read successfully"},
                   {"role": "user", "content": "Attached media from tool result: ERROR: Cannot read image (this model does not support image input). Inform the user."}]
        ask(m2)
        log = httpx.get(f"{T1.U}/admin/log?n=2").json()
        self.assertEqual([r["turn_new"] for r in log], [0, 1])              # новые сверху: второй запрос — тот же ход
        self.assertEqual(log[0]["turn"], log[1]["turn"])

    def test_images_go_to_vision_model_and_do_not_inflate_estimate(self):
        """02.10: запрос с картинками — только gen (зрение), а оценка размера не раздувается base64"""
        U = f"{T1.U}/a/opencode/im1/v1/chat/completions"
        big = "A" * 3_000_000
        body = {"model": "auto", "tools": TOOLS_OC, "messages": [{"role": "user", "content": [{"type": "text", "text": "что на фото?"},
                {"type": "image_url", "image_url": {"url": "data:image/png;base64," + big}}]}]}
        n0 = n_events()
        r = httpx.post(U, json=body, timeout=60)
        self.assertEqual(r.status_code, 200, r.text[:200])
        self.assertEqual(events_since(n0)[0][1], "gen")
        log = httpx.get(f"{T1.U}/admin/log?n=1").json()[0]
        self.assertLess(log["est_tokens"], 20000)
        self.assertIn("картинки", log.get("rule") or "")

    def test_old_images_are_dropped_and_turn_returns_to_text_model(self):
        """07.10 (зависание 03.10): картинки прошлых шагов не едут дальше — следующий шаг не прилипает к gen и не перекодирует их;
        в одном шаге — не больше 6 картинок"""
        U = f"{T1.U}/a/opencode/imo1/v1/chat/completions"
        img = lambda: {"type": "image_url", "image_url": {"url": "data:image/png;base64," + "B" * 2000}}
        m1 = [{"role": "system", "content": "sys"}, {"role": "user", "content": [{"type": "text", "text": "посмотри скриншоты"}] + [img() for _ in range(8)]}]
        n0 = n_events()
        httpx.post(U, json={"model": "auto", "tools": TOOLS_OC, "messages": m1}, timeout=60)
        self.assertEqual(events_since(n0)[0][1], "gen")
        self.assertIn("сверх 6 в шаге 2", httpx.get(f"{T1.U}/admin/log?n=1").json()[0].get("note") or "")
        m2 = m1 + [{"role": "assistant", "content": "на скриншотах сайт"}, {"role": "user", "content": "теперь поправь заголовок"}]
        n0 = n_events()
        httpx.post(U, json={"model": "auto", "tools": TOOLS_OC, "messages": m2}, timeout=60)
        starts = [e for e in events_since(n0) if e[0] == "start"]
        self.assertNotEqual(starts[-1][1], "gen", starts)                         # новый шаг — без картинок, не прилипает к gen
        self.assertIn("прошлых шагов 8", httpx.get(f"{T1.U}/admin/log?n=1").json()[0].get("note") or "")

    def test_service_message_after_tool_results_is_not_a_turn_for_any_agent(self):
        """02.10 → 07.10: служебная вставка агента сразу после результатов инструментов — не ход (по маркеру); а сообщение человека
        сразу после tool (вклинился: Esc посреди инструмента / набрал, пока агент работал) — ход. Для всех агентов"""
        service = {"hermes": "[System: Continue now. Execute the required tool calls and only send your final answer after completing the task.]",
                   "kimi": '<notification type="task.done">фон завершён</notification>',
                   "prime": "Continue from the saved transcript and restored tool/kernel state.",
                   "opencode": "Attached media from tool result: shot.png"}
        for agent, sid in (("hermes", "hm1"), ("kimi", "km1"), ("prime", "pr1"), ("opencode", "oc9")):
            U = f"{T1.U}/a/{agent}/{sid}/v1/chat/completions"
            ask = lambda msgs: httpx.post(U, json={"model": "auto", "tools": TOOLS_OC, "messages": msgs}, timeout=30)
            m1 = [{"role": "system", "content": "sys"}, {"role": "user", "content": "сделай сайт"}]
            ask(m1)
            m2 = m1 + [{"role": "assistant", "content": "", "tool_calls": [{"id": "c1", "type": "function", "function": {"name": "read", "arguments": "{}"}}]},
                       {"role": "tool", "tool_call_id": "c1", "content": "ok"}, {"role": "user", "content": service[agent]}]
            ask(m2)
            log = httpx.get(f"{T1.U}/admin/log?n=2").json()
            self.assertEqual([r["turn_new"] for r in log], [0, 1], agent)
            self.assertEqual(log[0]["user_preview"][:10], "сделай сай", agent)           # в шаг/журнал попадают слова человека, не вставка
            # человек вклинился сразу после результата инструмента — новый ход, подпись — его слова
            m3 = m2 + [{"role": "assistant", "content": "", "tool_calls": [{"id": "c2", "type": "function", "function": {"name": "bash", "arguments": "{}"}}]},
                       {"role": "tool", "tool_call_id": "c2", "content": "Traceback …"}, {"role": "user", "content": "стоп, ставь в conda"}]
            ask(m3)
            r = httpx.get(f"{T1.U}/admin/log?n=1").json()[0]
            self.assertEqual((r["turn_new"], r["user_preview"]), (1, "стоп, ставь в conda"), agent)

    def test_step_row_opens_before_the_model_is_ready(self):
        """02.10: строка шага появляется сразу, а не после ожидания/загрузки модели (раньше — через 10–55 с, без события для ЦУП)"""
        import threading, time
        slow = threading.Thread(target=lambda: httpx.post(f"{T1.U}/v1/chat/completions", headers={"x-fake-delay": "4"},
                                json={"model": "omni-q6", "messages": [{"role": "user", "content": "медленный"}]}, timeout=30))
        slow.start(); time.sleep(0.8)                                  # omni-q6 занята 4 с — запрос на gen ждёт в очереди
        httpx.post(f"{T1.U}/admin/pin", json={"session": "opencode:so2", "model": "gen"})
        w = threading.Thread(target=lambda: httpx.post(f"{T1.U}/a/opencode/so2/v1/chat/completions", timeout=30,
                             json={"model": "auto", "tools": TOOLS_OC, "messages": [{"role": "user", "content": "второй ход"}]}))
        w.start(); time.sleep(1.0)
        S = httpx.get(f"{T1.U}/admin/steps", params={"addr": "opencode:so2"}).json()
        self.assertEqual(len(S), 1, S)                                  # шаг уже есть, хотя ответа ещё нет (модель занята)
        w.join(); slow.join()
        httpx.post(f"{T1.U}/admin/pin", json={"session": "opencode:so2", "clear": True})

    def test_upgrade_to_double_waits_not_takes_busy_single(self):
        """07.10 (живой прогон claude + kimi): маршрут решил «параллельно → двойная», а очередь вставала на занятую одинарную —
        переход не случался никогда. Теперь запрос ждёт освобождения одинарной и уходит на двойную"""
        import threading, time
        httpx.post(f"{T1.U}/admin/_forget_seen")
        httpx.post(f"{T1.U}/v1/chat/completions", json={"model": "omni-q4", "messages": [{"role": "user", "content": "x"}]}, timeout=30)
        ask = lambda sid, h=None: httpx.post(f"{T1.U}/a/opencode/{sid}/v1/chat/completions", headers=h or {}, timeout=30,
                                             json={"model": "auto", "tools": TOOLS_OC, "messages": [{"role": "user", "content": "ход " + sid}]})
        ask("ug1")                                                        # первый агент — на одинарной, его оценка известна
        slow = threading.Thread(target=lambda: ask("ug1", {"x-fake-delay": "3"}))
        slow.start(); time.sleep(0.8)
        n0 = n_events()
        ask("ug2")                                                        # второй агент параллельно — переход на двойную
        slow.join()
        self.assertEqual([e for e in events_since(n0) if e[0] == "start"][0][1], "omni-q4x2")

    def test_queue_takes_busy_sibling(self):
        """07.10 (живой прогон kimi + opencode): запрос, выбравший omni-q4x2, пока ждал очередь, а модель уже переключили на omni-q4
        для другого агента, — встаёт на omni-q4 (контекст влезает), а не гоняет перезагрузку туда-обратно"""
        import threading, time
        httpx.post(f"{T1.U}/v1/chat/completions", json={"model": "omni-q4", "messages": [{"role": "user", "content": "x"}]}, timeout=30)
        slow = threading.Thread(target=lambda: httpx.post(f"{T1.U}/a/opencode/qs1/v1/chat/completions", headers={"x-fake-delay": "3"}, timeout=30,
                                json={"model": "omni-q4", "tools": TOOLS_OC, "messages": [{"role": "user", "content": "долго"}]}))
        slow.start(); time.sleep(0.8)
        httpx.post(f"{T1.U}/admin/estimate", json={"agent": "kimi", "rid": "qs2", "message": "x", "parallel": True})
        n0 = n_events()
        httpx.post(f"{T1.U}/a/kimi/qs2/v1/chat/completions", timeout=30, json={"model": "auto", "tools": TOOLS_OC, "messages": [{"role": "user", "content": "мой ход"}]})
        slow.join()
        self.assertEqual([e for e in events_since(n0) if e[0] == "start"][0][1], "omni-q4")

    def test_service_goes_to_model_being_loaded(self):
        """07.10: служебный запрос (заголовок), пришедший, пока модель грузится / занята Диспетчером, идёт в неё, а не рвёт загрузку"""
        import threading, time
        httpx.post(f"{T1.U}/v1/chat/completions", json={"model": "omni-q4", "messages": [{"role": "user", "content": "x"}]}, timeout=30)
        httpx.post(f"{T1.U}/admin/pin", json={"session": "opencode:sv1", "model": "gen"})
        w = threading.Thread(target=lambda: httpx.post(f"{T1.U}/a/opencode/sv1/v1/chat/completions", headers={"x-fake-delay": "2"}, timeout=30,
                             json={"model": "auto", "tools": TOOLS_OC, "messages": [{"role": "user", "content": "делай"}]}))
        w.start(); time.sleep(0.8)                                     # gen «грузится/работает» — Диспетчер держит его (GUARD.current)
        n0 = n_events()
        httpx.post(f"{T1.U}/a/opencode/sv1/v1/chat/completions", timeout=30,
                   json={"model": "auto", "messages": [{"role": "system", "content": "You are a title generator. You output ONLY a thread title."},
                                                        {"role": "user", "content": "делай"}]})
        w.join()
        self.assertEqual([e for e in events_since(n0) if e[0] == "start"][0][1], "gen")
        httpx.post(f"{T1.U}/admin/pin", json={"session": "opencode:sv1", "clear": True})

    def test_chat_does_not_evict_agent_model(self):
        """07.10: чат ЦУП на «авто», пока агент работает на gen, отвечает gen — не выгоняет модель из-под агента"""
        import threading, time
        httpx.post(f"{T1.U}/admin/pin", json={"session": "opencode:ck1", "model": "gen"})
        w = threading.Thread(target=lambda: httpx.post(f"{T1.U}/a/opencode/ck1/v1/chat/completions", headers={"x-fake-delay": "3"}, timeout=30,
                             json={"model": "auto", "tools": TOOLS_OC, "messages": [{"role": "user", "content": "работаю на gen"}]}))
        w.start(); time.sleep(1.0)
        n0 = n_events()
        httpx.post(f"{T1.U}/a/cup/ck2/v1/chat/completions", timeout=30, json={"model": "auto", "messages": [{"role": "user", "content": "вопрос в чат"}]})
        w.join()
        self.assertEqual([e for e in events_since(n0) if e[0] == "start"][0][1], "gen")
        httpx.post(f"{T1.U}/admin/pin", json={"session": "opencode:ck1", "clear": True})

    def test_preload_does_not_evict_working_model(self):
        """07.10 (живой прогон opencode + hermes): запуск второго агента не предзагружает свою модель поверх той, на которой другой
        агент только что работал (раньше omni-q4x2 выгнала omni-q4 между запросами opencode — кэш потерян, лишние перезагрузки)"""
        httpx.post(f"{T1.U}/a/opencode/pe1/v1/chat/completions", timeout=30,
                   json={"model": "omni-q4", "tools": TOOLS_OC, "messages": [{"role": "user", "content": "работаю"}]})
        e = httpx.post(f"{T1.U}/admin/estimate", json={"agent": "hermes", "rid": "pe2", "message": "x", "parallel": True, "preload": True}).json()
        self.assertEqual(e["model"], "omni-q4x2")
        self.assertFalse(e["preloading"], e)
        self.assertEqual(httpx.get(f"{T1.U}/admin/state").json()["running"], "omni-q4")

    def test_resume_alias_keeps_session(self):
        """07.10: hermes и др. без заголовка сессии — «Продолжить» (новый адрес) продолжает ту же сессию: ход и шаг не начинаются заново"""
        U = lambda r: f"{T1.U}/a/hermes/{r}/v1/chat/completions"
        m = [{"role": "user", "content": "задача"}]
        httpx.post(U("ha1"), json={"model": "auto", "tools": TOOLS_OC, "messages": m}, timeout=30)
        self.assertTrue(httpx.post(f"{T1.U}/admin/alias", json={"addr": "hermes:ha2", "session": "hermes:ha1"}).json()["ok"])
        m2 = m + [{"role": "assistant", "content": "ok"}, {"role": "user", "content": "продолжаем"}]
        httpx.post(U("ha2"), json={"model": "auto", "tools": TOOLS_OC, "messages": m2}, timeout=30)
        log = httpx.get(f"{T1.U}/admin/log?n=1").json()[0]
        self.assertEqual((log["session"], log["turn"]), ("hermes:ha1", 2))
        lad = httpx.get(f"{T1.U}/admin/ladder").json()["sessions"]["hermes:ha1"]
        self.assertEqual(lad["addr"], "hermes:ha2")                          # карточка ЦУП найдёт сессию по новому адресу

    def test_resume_after_fail_preloads_ladder_model_09_10(self):
        """09.10 (живой прогон claude/TutorScope): «Провал» → «Продолжить» — предзагрузка брала базу (omni-q4), а первый ход шёл на gen"""
        U = f"{T1.U}/a/claude/pf1/v1/chat/completions"
        httpx.post(U, json={"model": "auto", "tools": TOOLS_OC, "messages": [{"role": "user", "content": "перепиши раздел"}]}, timeout=30)
        r = httpx.post(f"{T1.U}/admin/step/rate", json={"addr": "claude:pf1", "score": 1}).json()
        self.assertIn("gen", r.get("effect", ""), r)
        sess = httpx.get(f"{T1.U}/admin/log?n=1").json()[0]["session"]
        httpx.post(f"{T1.U}/admin/alias", json={"addr": "claude:pf2", "session": sess})
        e = httpx.post(f"{T1.U}/admin/estimate", json={"agent": "claude", "rid": "pf2", "message": ""}).json()
        self.assertEqual(e["model"], "gen", e); self.assertIn("память провала", e["why"])
        e0 = httpx.post(f"{T1.U}/admin/estimate", json={"agent": "claude", "rid": "pf9", "message": ""}).json()   # новый запуск — база
        self.assertNotEqual(e0["model"], "gen")

    def test_transcript_has_final_reply(self):
        """07.10: в транскрипте есть и последний ОТВЕТ модели (раньше — только тело запроса: итог шага в ЦУП не был виден)"""
        for stream in (False, True):
            httpx.post(f"{T1.U}/a/opencode/tr{int(stream)}/v1/chat/completions", timeout=30,
                       json={"model": "auto", "stream": stream, "tools": TOOLS_OC, "messages": [{"role": "user", "content": "итог?"}]}).read()
            t = httpx.get(f"{T1.U}/admin/transcript", params={"addr": f"opencode:tr{int(stream)}"}).json()
            self.assertEqual(t["reply"]["role"], "assistant", (stream, t.get("reply")))
            self.assertTrue(t["reply"]["content"], stream)

    def test_ladder_shows_request_in_flight(self):
        """07.10: пока запрос агента идёт, /admin/ladder отдаёт «сейчас» (модель, фаза, сколько длится); закончился — пропадает"""
        import threading, time
        w = threading.Thread(target=lambda: httpx.post(f"{T1.U}/a/opencode/nw1/v1/chat/completions", headers={"x-fake-delay": "3"}, timeout=30,
                             json={"model": "auto", "tools": TOOLS_OC, "messages": [{"role": "user", "content": "долгий ход"}]}))
        w.start(); time.sleep(1.5)
        lad = httpx.get(f"{T1.U}/admin/ladder").json()["sessions"]
        x = next(v for v in lad.values() if v.get("addr") == "opencode:nw1")
        self.assertIn(x["now"]["phase"], ("запрос", "оценка задачи", "загрузка модели"), x.get("now"))
        self.assertTrue(x["now"]["model"]); self.assertGreaterEqual(x["now"]["age_s"], 1)
        w.join(); time.sleep(0.3)
        lad = httpx.get(f"{T1.U}/admin/ladder").json()["sessions"]
        self.assertNotIn("now", next(v for v in lad.values() if v.get("addr") == "opencode:nw1"))

    def test_estimate_and_hint(self):
        d = tempfile.mkdtemp()
        open(os.path.join(d, "a.py"), "w").write("x = 1\n" * 50000)                       # ~300 КБ текста ≈ 90K токенов
        open(os.path.join(d, "pic.png"), "wb").write(b"\0" * 5_000_000)                   # медиа не считается
        os.makedirs(os.path.join(d, ".git")); open(os.path.join(d, ".git", "big"), "w").write("y" * 5_000_000)
        e = httpx.post(f"{T1.U}/admin/estimate", json={"agent": "opencode", "rid": "es1", "project": d, "message": "сделай"}).json()
        self.assertEqual(e["project"]["files"], 1)
        self.assertEqual(e["model"], "omni-q4")                                            # 01.10 вечер: старт всегда Q4 (Q6 — эскалация)
        self.assertTrue(e["gen_reachable"])
        n0 = n_events()
        httpx.post(f"{T1.U}/a/opencode/es1/v1/chat/completions", json={"model": "auto", "tools": TOOLS_OC, "messages": [{"role": "user", "content": "x"}]}, timeout=30)
        self.assertEqual(events_since(n0)[0][1], "omni-q4")
        e = httpx.post(f"{T1.U}/admin/estimate", json={"agent": "kimi", "message": "коротко", "parallel": True}).json()
        self.assertEqual(e["model"], "omni-q4x2")                                          # параллельно и влезает в слот 80K

    def test_overflow_is_standard_error_and_compaction_is_service(self):
        big = "слово " * int(260000 * 3.3 / 6)
        r = httpx.post(f"{T1.U}/a/opencode/ov1/v1/chat/completions", timeout=30,
                       json={"model": "auto", "tools": TOOLS_OC, "messages": [{"role": "user", "content": big}]})
        self.assertEqual(r.status_code, 400); self.assertEqual(r.json()["error"]["code"], "context_length_exceeded")   # opencode сожмёт
        r = httpx.post(f"{T1.U}/a/claude/ov2/v1/messages", timeout=30,
                       json={"model": "auto", "max_tokens": 4000, "tools": [{"name": "Bash"}], "messages": [{"role": "user", "content": big}]})
        self.assertEqual(r.status_code, 400); self.assertIn("prompt is too long", r.json()["error"]["message"])       # claude сожмёт
        # запрос сжатия (kimi): вся история — служебный, в модель, которая её вмещает (Q4), без шага и без «переполнения»
        hist = "строка " * int(125000 * 3.3 / 7)
        n0 = n_events()
        r = httpx.post(f"{T1.U}/a/kimi/cp1/v1/chat/completions", timeout=30, json={"model": "auto", "messages": [
            {"role": "user", "content": hist}, {"role": "user", "content": "You are about to run out of context. Create a handoff summary for the next session."}]})
        self.assertEqual(r.status_code, 200, r.text[:300])
        self.assertEqual(events_since(n0)[0][1], "omni-q4")
        self.assertEqual(httpx.get(f"{T1.U}/admin/steps", params={"addr": "kimi:cp1"}).json(), [])

    def test_consult_readonly(self):
        d = tempfile.mkdtemp(); open(os.path.join(d, "main.py"), "w").write("print(1)\n")
        self.assertEqual(httpx.post(f"{T1.U}/admin/consult", json={"project": "/nonexistent"}).status_code, 400)
        cid = httpx.post(f"{T1.U}/admin/consult", json={"project": d, "question": "почему не работает?"}).json()["id"]
        httpx.post(f"{T1.U}/admin/consult/run", json={"id": cid, "wait": True}, timeout=60)
        c = httpx.get(f"{T1.U}/admin/consult/{cid}").json()
        self.assertEqual(c["status"], "done"); self.assertEqual(c["steps"], 1)
        self.assertIn("main.py", c["text"])                                               # монстр посмотрел папку
        self.assertEqual(os.listdir(d), ["main.py"])                                      # и ничего не изменил

    def test_night_consult_yields_to_agent_request(self):
        """08.10: ночная консультация (монстр ~0.15 ток/с) не держит видеокарту, когда пришёл агент: прерывается и встаёт обратно
        в очередь; запрос агента идёт сразу, а не стоит 600 с. Запущенная кнопкой «Сейчас» — не прерывается."""
        import threading, time
        d = tempfile.mkdtemp(); open(os.path.join(d, "main.py"), "w").write("print(1)\n")
        F = f"http://127.0.0.1:{T1.FP}"
        httpx.get(f"{F}/_slow", params={"model": "monster", "sec": 6})
        try:
            cid = httpx.post(f"{T1.U}/admin/consult", json={"project": d, "question": "ночной вопрос"}).json()["id"]
            th = threading.Thread(target=lambda: httpx.post(f"{T1.U}/admin/consult/run", json={"id": cid, "wait": True, "as_night": True}, timeout=60))
            th.start(); time.sleep(1.5)
            self.assertEqual(httpx.get(f"{T1.U}/admin/consult/{cid}").json()["status"], "running")
            t0 = time.time()
            r = httpx.post(f"{T1.U}/a/opencode/nc1/v1/chat/completions", timeout=30,
                           json={"model": "auto", "tools": TOOLS_OC, "messages": [{"role": "user", "content": "почини тест"}]})
            self.assertEqual(r.status_code, 200); self.assertLess(time.time() - t0, 5)            # не ждал конца ответа монстра
            th.join(30)
            c = httpx.get(f"{T1.U}/admin/consult/{cid}").json()
            self.assertEqual(c["status"], "queued"); self.assertIn("прервано: запрос opencode", c["note"])
            # кнопка «Сейчас»: агент ждёт, консультация доходит до конца
            th = threading.Thread(target=lambda: httpx.post(f"{T1.U}/admin/consult/run", json={"id": cid, "wait": True}, timeout=60))
            th.start(); time.sleep(1.5)
            httpx.post(f"{T1.U}/a/opencode/nc1/v1/chat/completions", timeout=60,
                       json={"model": "auto", "tools": TOOLS_OC, "messages": [{"role": "user", "content": "почини тест"}, {"role": "assistant", "content": "ok"},
                                                                             {"role": "user", "content": "ещё"}]})
            th.join(60)
            self.assertEqual(httpx.get(f"{T1.U}/admin/consult/{cid}").json()["status"], "done")
        finally:
            httpx.get(f"{F}/_slow", params={"model": "monster", "sec": 0})

    def test_consult_queue_and_transcript(self):
        d = tempfile.mkdtemp(); open(os.path.join(d, "main.py"), "w").write("print(1)\n")
        httpx.post(f"{T1.U}/a/claude/cq1/v1/chat/completions", timeout=30,
                   json={"model": "omni-q6", "tools": TOOLS_OC, "messages": [{"role": "user", "content": "почини сборку"}]})
        r = httpx.post(f"{T1.U}/admin/consult", json={"project": d, "question": "почему?", "addrs": ["claude:cq1"]}).json()
        self.assertTrue(r["transcript"], r)                                               # переписка приложена
        c = httpx.get(f"{T1.U}/admin/consult/{r['id']}").json()
        self.assertIn("почини сборку", c["question"])
        self.assertTrue(httpx.post(f"{T1.U}/admin/consult/edit", json={"id": r["id"], "question": "новый вопрос"}).json()["ok"])
        self.assertEqual(httpx.get(f"{T1.U}/admin/consult/{r['id']}").json()["question"], "новый вопрос")
        self.assertTrue(httpx.post(f"{T1.U}/admin/consult/cancel", json={"id": r["id"]}).json()["ok"])
        self.assertEqual(httpx.get(f"{T1.U}/admin/consult/{r['id']}").json()["status"], "cancelled")  # запись осталась
        self.assertEqual(httpx.post(f"{T1.U}/admin/consult/cancel", json={"id": r["id"]}).status_code, 400)
        self.assertEqual(httpx.post(f"{T1.U}/admin/consult/run", json={"id": r["id"], "wait": True}, timeout=30).json().get("ok"), True)
        self.assertEqual(httpx.get(f"{T1.U}/admin/consult/{r['id']}").json()["status"], "cancelled")  # убранный не запускается
        s = httpx.post(f"{T1.U}/admin/consult/settings", json={"start": "23:00", "end": "done"}).json()
        self.assertIn("до победного", s["night"])
        self.assertEqual(httpx.post(f"{T1.U}/admin/consult/settings", json={"start": "25:00", "end": "08:00"}).status_code, 400)
        httpx.post(f"{T1.U}/admin/consult/settings", json={"start": "01:00", "end": "08:00"})

    def test_steps_triage_telemetry_rating_manual(self):
        u = f"{T1.U}/a/opencode/st1/v1/chat/completions"
        m1 = [{"role": "system", "content": "You are opencode"}, {"role": "user", "content": "почини падающий тест"}]
        n0 = n_events()
        httpx.post(u, json={"model": "omni-q6", "tools": TOOLS_OC, "messages": m1}, timeout=30)
        ev = httpx.get(f"http://127.0.0.1:{T1.FP}/_events").json()[n0:]
        kinds = [e[0] for e in ev]
        self.assertEqual(kinds[:2], ["triage", "start"])                                  # оценка — ДО запроса агента
        self.assertIn("почини падающий тест", ev[0][3]["text"])
        m2 = m1 + [{"role": "assistant", "content": "", "tool_calls": [{"id": "1", "type": "function", "function": {"name": "bash", "arguments": "{}"}}]},
                   {"role": "tool", "tool_call_id": "1", "content": "ok"}]
        httpx.post(u, json={"model": "omni-q6", "tools": TOOLS_OC, "messages": m2}, timeout=30)          # тот же шаг
        S = httpx.get(f"{T1.U}/admin/steps", params={"addr": "opencode:st1"}).json()
        self.assertEqual(len(S), 1, S)
        s = S[0]
        self.assertEqual((s["types"], s["complexity"], s["ax_verify"], s["requests"], s["mode"], s["kind"]), ("bugfix,tests", 4, 2, 2, "auto", "agent"))
        self.assertEqual((s["model_start"], s["rung_start"], s["tokens_in"], s["tokens_cached"]), ("omni-q6", 0, 240, 1800))
        self.assertIsNone(s["user_score"])                                                # нет оценки — NULL (NaN)
        r = httpx.post(f"{T1.U}/admin/step/rate", json={"addr": "opencode:st1", "score": 2, "complexity": 6}).json()
        self.assertEqual((r["label"], r["effect"]), ("Очень плохо", "ступень 3: omni-q4 · думает · core"))   # база Q6: следующий пролёт — Q4 думает
        self.assertEqual(httpx.post(f"{T1.U}/admin/step/rate", json={"addr": "opencode:st1", "score": 9}).status_code, 400)
        # новый ход человека = новый шаг
        m3 = m2 + [{"role": "assistant", "content": "готово"}, {"role": "user", "content": "теперь напиши README"}]
        httpx.post(u, json={"model": "omni-q6", "tools": TOOLS_OC, "messages": m3}, timeout=30)
        S = httpx.get(f"{T1.U}/admin/steps", params={"addr": "opencode:st1"}).json()
        self.assertEqual(len(S), 2); self.assertEqual(S[1]["user_score"], 2); self.assertEqual(S[1]["user_complexity"], 6)
        self.assertEqual(httpx.post(f"{T1.U}/admin/step/rate", json={"step_id": S[1]["id"], "score": 7}).status_code, 409)   # шаг закрыт
        self.assertEqual((S[0]["open"], S[1]["open"]), (True, False))
        # режим «вручную»: нет escalate, оценка не двигает ступень, ступень выбирает человек
        try:
            self.assertEqual(httpx.post(f"{T1.U}/admin/settings", json={"mode": "manual"}).json()["mode"], "manual")
            n0 = n_events()
            m4 = m3 + [{"role": "assistant", "content": "ок"}, {"role": "user", "content": "и ещё тесты"}]
            httpx.post(u, json={"model": "omni-q6", "tools": TOOLS_OC, "messages": m4}, timeout=30)
            st = events_since(n0)
            self.assertNotIn("escalate", st[0][3]["tools"])
            r = httpx.post(f"{T1.U}/admin/step/rate", json={"addr": "opencode:st1", "score": 1}).json()
            self.assertEqual(r["effect"], "записано")
            r = httpx.post(f"{T1.U}/admin/rung", json={"addr": "opencode:st1", "rung": 7}).json()
            self.assertEqual(r["rung"], 7)
            n0 = n_events()
            httpx.post(u, json={"model": "omni-q6", "tools": TOOLS_OC, "messages": m4 + [{"role": "assistant", "content": "x"}, {"role": "user", "content": "дальше"}]}, timeout=30)
            self.assertTrue(events_since(n0)[0][3]["think"])                              # ступень 7 = Q4 · думает · slim
            self.assertEqual(httpx.get(f"{T1.U}/admin/steps", params={"addr": "opencode:st1"}).json()[0]["mode"], "manual")
        finally:
            httpx.post(f"{T1.U}/admin/settings", json={"mode": "auto"})
        # консультант — строка kind=consult со ссылкой на шаг сессии
        d = tempfile.mkdtemp(); open(os.path.join(d, "main.py"), "w").write("print(1)\n")
        c = httpx.post(f"{T1.U}/admin/consult", json={"project": d, "question": "почему?", "addrs": ["opencode:st1"]}).json()
        httpx.post(f"{T1.U}/admin/consult/run", json={"id": c["id"], "wait": True}, timeout=60)
        g = httpx.get(f"{T1.U}/admin/consult/{c['id']}").json()
        self.assertEqual((g["step"]["kind"], g["step"]["agent"], g["step"]["types"]), ("consult", "consultant", "bugfix,tests"))
        self.assertIsNotNone(g["step"]["parent_step"])
        self.assertGreaterEqual(g["step"]["requests"], 2)
        self.assertIn("NaN", httpx.get(f"{T1.U}/admin/steps.csv").text)

    def test_rerating_a_step_replaces_the_effect(self):
        """02.10: оценку шага можно менять — действует последняя (раньше эффект копился: 3 → 2 поднимало дважды, 3 → 6 ступень не
        возвращало, а на модель влияла только первая оценка)"""
        u = f"{T1.U}/a/opencode/rr1/v1/chat/completions"
        m1 = [{"role": "system", "content": "You are opencode"}, {"role": "user", "content": "сделай сайт"}]
        httpx.post(u, json={"model": "omni-q6", "tools": TOOLS_OC, "messages": m1}, timeout=30)

        def next_req(k):              # следующий запрос ТОГО ЖЕ хода (результат инструмента); -> (модель, думает)
            msgs = m1 + sum(([{"role": "assistant", "content": "", "tool_calls": [{"id": f"t{i}", "type": "function", "function": {"name": "bash", "arguments": "{}"}}]},
                              {"role": "tool", "tool_call_id": f"t{i}", "content": "ok"}] for i in range(k)), [])
            n0 = n_events()
            httpx.post(u, json={"model": "omni-q6", "tools": TOOLS_OC, "messages": msgs}, timeout=30)
            e = [x for x in events_since(n0) if x[0] == "start"][0]
            return e[1], e[3]["think"], e[3]["note"]

        rate = lambda sc: httpx.post(f"{T1.U}/admin/step/rate", json={"addr": "opencode:rr1", "score": sc}).json()
        self.assertEqual(next_req(1), ("omni-q6", False, False))
        self.assertIn("ступень 1", rate(3)["effect"])                    # «Плохо»: ступень вверх (та же Q6, другая форма агента, модель получает заметку «не удалось»)
        self.assertEqual(next_req(2), ("omni-q6", False, True))
        r = rate(2)                                                      # передумал: «Очень плохо» — от ИСХОДНОГО состояния, а не поверх «Плохо»
        self.assertIn("ступень 3", r["effect"]); self.assertIn("заменён", r["effect"])
        self.assertEqual(next_req(3), ("omni-q4", True, True))
        r = rate(2)                                                      # та же оценка ещё раз — не поднимает второй раз
        self.assertIn("ступень 3", r["effect"])
        self.assertEqual(next_req(4), ("omni-q4", True, True))
        r = rate(6)                                                      # передумал в другую сторону: «Отлично» — подъём откатан
        self.assertIn("память провала сброшена", r["effect"])
        self.assertEqual(next_req(5), ("omni-q6", False, False))
        self.assertIn("ступень 1", rate(3)["effect"])                    # и снова вниз — работает
        self.assertEqual(next_req(6), ("omni-q6", False, True))

    def test_subagent_session_joins_parent_step_and_pinned_session_is_listed(self):
        """03.10: (1) подагент opencode (отдельная сессия с x-parent-session-id) не открывает свой «шаг» — идёт в шаг родителя;
        (2) сессия с фиксацией модели попадает в /admin/ladder (раньше её там не было — карточка запуска в ЦУП не показывала шаг)"""
        u = f"{T1.U}/a/opencode/sub1/v1/chat/completions"
        main = {"x-session-affinity": "ses_p1"}
        child = {"x-session-affinity": "ses_c1", "x-parent-session-id": "ses_p1"}
        m1 = [{"role": "system", "content": "You are opencode"}, {"role": "user", "content": "проанализируй папку и сделай план"}]
        httpx.post(f"{T1.U}/admin/pin", json={"session": "opencode:sub1", "model": "omni-q6"})
        try:
            httpx.post(u, headers=main, json={"model": "auto", "tools": TOOLS_OC, "messages": m1}, timeout=30)
            mc = [{"role": "system", "content": "You are a subagent"}, {"role": "user", "content": "I need you to thoroughly analyze all files"}]
            httpx.post(u, headers=child, json={"model": "auto", "tools": TOOLS_OC, "messages": mc}, timeout=30)
            httpx.post(u, headers=child, json={"model": "auto", "tools": TOOLS_OC, "messages": mc + [
                {"role": "assistant", "content": "", "tool_calls": [{"id": "1", "type": "function", "function": {"name": "bash", "arguments": "{}"}}]},
                {"role": "tool", "tool_call_id": "1", "content": "ok"}]}, timeout=30)
            S = httpx.get(f"{T1.U}/admin/steps", params={"addr": "opencode:sub1"}).json()
            self.assertEqual(len(S), 1, [(x["id"], x["session"], x["user_preview"][:30]) for x in S])      # один шаг, а не два
            self.assertIn("проанализируй", S[0]["user_preview"])                                             # промпт человека, не задание подагенту
            self.assertEqual(S[0]["requests"], 3)                                                            # запросы подагента — в шаге родителя
            lad = httpx.get(f"{T1.U}/admin/ladder").json()["sessions"]
            self.assertIn("opencode:ses_p1", lad)                                                            # сессия с фиксацией видна
            self.assertEqual(lad["opencode:ses_p1"]["step"]["n"], 1)
            self.assertIsNone(lad["opencode:ses_p1"]["parent"])
            self.assertNotIn("opencode:ses_c1", lad)                                                         # у подагента отдельной «живой» записи нет
        finally:
            httpx.post(f"{T1.U}/admin/pin", json={"session": "opencode:sub1", "clear": True})

    def test_forget_chat_completely(self):
        httpx.post(f"{T1.U}/a/cup/fg1/v1/chat/completions", json={"model": "auto", "messages": [{"role": "user", "content": "секрет фг1"}]}, timeout=30)
        httpx.post(f"{T1.U}/v1/chat/completions", headers={"X-Fujion-Session": "cup:fg1"}, timeout=30,
                   json={"model": "omni-q4", "messages": [{"role": "user", "content": "секрет фг1 напрямую"}]})
        httpx.post(f"{T1.U}/admin/rate", json={"session": "cup:fg1", "verdict": "good"})
        log = lambda: [r for r in httpx.get(f"{T1.U}/admin/log?n=500").json() if (r.get("session") or "").endswith("cup:fg1")]
        self.assertGreaterEqual(len(log()), 2)
        r = httpx.post(f"{T1.U}/admin/forget", json={"chat": "fg1"}).json()
        self.assertTrue(r["ok"]); self.assertGreaterEqual(r["requests"], 2)
        self.assertEqual(log(), [])
        self.assertEqual(httpx.get(f"{T1.U}/admin/transcript", params={"session": "cup:fg1"}).status_code, 404)
        rt = [x for x in httpx.get(f"{T1.U}/admin/ratings").json() if x["session"] == "cup:fg1"]
        self.assertTrue(rt and all(x["user_preview"] is None for x in rt))          # оценка осталась, текста нет
        self.assertNotIn("cup:fg1", httpx.get(f"{T1.U}/admin/ladder").json()["sessions"])

    def test_rating_saved_with_context_and_summary(self):
        httpx.post(f"{T1.U}/a/opencode/rs1/v1/chat/completions", timeout=30,
                   json={"model": "omni-q6", "tools": TOOLS_OC, "messages": [{"role": "user", "content": "сделай отчёт"}]})
        r = httpx.post(f"{T1.U}/admin/rate", json={"session": "opencode:rs1", "verdict": "good"}).json()
        self.assertEqual(r["model"], "omni-q6")
        row = [x for x in httpx.get(f"{T1.U}/admin/ratings").json() if x["session"] == "opencode:rs1"][0]
        self.assertEqual((row["agent"], row["model"], row["think"], row["form"], row["turn_requests"]), ("opencode", "omni-q6", 0, "core", 1))
        self.assertEqual(row["rung_label"], "omni-q6 · быстро · core")
        self.assertIn("сделай отчёт", row["user_preview"])
        s = httpx.get(f"{T1.U}/admin/ratings/summary?by=agent,model,form").json()
        g = [x for x in s["groups"] if x["agent"] == "opencode" and x["form"] == "core" and x["model"] == "omni-q6"][0]
        self.assertGreaterEqual(g["good"], 1); self.assertEqual(len(g["ci95"]), 2)

    def test_transcript_and_pin_by_address(self):
        # фиксация по адресу запуска (до первого запроса — так ЦУП восстанавливает параметры при «Продолжить»)
        p = httpx.post(f"{T1.U}/admin/pin", json={"session": "claude:rz1", "model": "gen", "agent": "slim"}).json()
        self.assertTrue(p.get("ok"), p)
        n0 = n_events()
        r = httpx.post(f"{T1.U}/a/claude/rz1/v1/chat/completions", timeout=30,
                       json={"model": "omni-q6", "tools": TOOLS_OC, "messages": [{"role": "user", "content": "продолжаем"}]})
        log = httpx.get(f"{T1.U}/admin/log?n=1").json()[0]
        self.assertEqual(events_since(n0)[0][1], "gen", (log, r.text[:200]))
        t = httpx.get(f"{T1.U}/admin/transcript", params={"addr": "claude:rz1"}).json()
        self.assertEqual(t["messages"][-1]["content"], "продолжаем"); self.assertEqual(t["model"], "gen")
        self.assertEqual(httpx.get(f"{T1.U}/admin/transcript", params={"addr": "nobody:x"}).status_code, 404)
        httpx.post(f"{T1.U}/admin/pin", json={"session": "claude:rz1", "clear": True})

    def test_ladder_view(self):
        j = httpx.get(f"{T1.U}/admin/ladder").json()
        self.assertEqual(j["policy"], "fujion")


class CleanupLive(unittest.TestCase):
    """02.10: уборка (ЦУП → Управление): Диспетчер стирает только то, что просили; ценное (шаги, оценки) — отдельно"""
    @classmethod
    def setUpClass(cls):
        start("fujion")

    @classmethod
    def tearDownClass(cls):
        stop()

    def test_cleanup_wipes_only_what_is_asked(self):
        U = f"{T1.U}/a/opencode/cl1/v1/chat/completions"
        httpx.post(U, json={"model": "auto", "tools": TOOLS_OC, "messages": [{"role": "user", "content": "привет"}]}, timeout=30)
        sc = lambda: httpx.get(f"{T1.U}/admin/cleanup").json()
        a = sc()
        self.assertGreaterEqual(a["transcripts"]["count"], 1); self.assertGreaterEqual(a["journal"]["count"], 1)
        self.assertGreaterEqual(a["state"]["count"], 1); self.assertGreaterEqual(a["steps"]["count"], 1)
        self.assertEqual(httpx.post(f"{T1.U}/admin/cleanup", json={"what": ["etc"]}).status_code, 400)
        r = httpx.post(f"{T1.U}/admin/cleanup", json={"what": ["transcripts", "journal", "state"]}).json()
        self.assertTrue(r["ok"]); self.assertGreaterEqual(r["done"]["transcripts"]["count"], 1)
        b = sc()
        self.assertEqual((b["transcripts"]["count"], b["journal"]["count"], b["state"]["count"]), (0, 0, 0))
        self.assertEqual(b["steps"]["count"], a["steps"]["count"])                         # шаги и оценки — не тронуты
        self.assertEqual(httpx.get(f"{T1.U}/admin/ladder").json()["sessions"], {})        # ступени сброшены
        # консультации: настройки окна переживают очистку
        httpx.post(f"{T1.U}/admin/consult/settings", json={"start": "02:00", "end": "06:00"})
        httpx.post(f"{T1.U}/admin/cleanup", json={"what": ["consults"]})
        self.assertEqual(httpx.get(f"{T1.U}/admin/consults").json()["settings"], {"start": "02:00", "end": "06:00"})
        # ценное — только по отдельному запросу
        r = httpx.post(f"{T1.U}/admin/cleanup", json={"what": ["steps"]}).json()
        self.assertGreaterEqual(r["done"]["steps"]["count"], 1); self.assertEqual(sc()["steps"]["count"], 0)
        # после уборки Диспетчер работает как новый
        r = httpx.post(U, json={"model": "auto", "tools": TOOLS_OC, "messages": [{"role": "user", "content": "снова"}]}, timeout=30)
        self.assertEqual(r.status_code, 200)


class Spans(unittest.TestCase):
    """лестница пролётами (01.10 вечер): Q4 быстро → Q6 быстро → Q4 думает → Q6 думает → gen быстро → gen думает, × формы"""
    def esc(self):
        sp = {"omni-q4": [["omni-q4", False], ["omni-q6", False], ["omni-q4", True], ["omni-q6", True], ["gen", False], ["gen", True]]}
        return E.Escalation(dict(spans=sp, forms=["core", "slim", "full"], ladder_kind="full+agent"))

    def test_order_and_jumps(self):
        es = self.esc()
        lad = es.ladder("omni-q4", aware=True)
        self.assertEqual(len(lad), 18)
        self.assertEqual([(x["model"], x["think"], x["agent"]) for x in lad[:4]],
                         [("omni-q4", False, "core"), ("omni-q4", False, "slim"), ("omni-q4", False, "full"), ("omni-q6", False, "core")])
        self.assertEqual((lad[12]["model"], lad[12]["think"]), ("gen", False))
        s = es.state("s"); s.update(base="omni-q4", aware=True, rung=1)
        self.assertEqual(es.jump("s", "span", "x"), 3)      # Очень плохо: Q4 быстро → Q6 быстро
        self.assertEqual(es.jump("s", "span", "x"), 6)      # Q6 быстро → Q4 думает
        self.assertEqual(es.jump("s", "gen", "x"), 12)      # Провал: сразу gen быстрый
        self.assertEqual(es.jump("s", "gen", "x"), 15)      # уже gen быстрый — следующий пролёт
        self.assertEqual(len(es.ladder("omni-q4", aware=False)), 6)   # без форм — 6 ступеней


class ConsultWindow(unittest.TestCase):
    def test_until_done(self):
        import datetime as dt
        from consult import Consults
        c = Consults(os.path.join(tempfile.mkdtemp(), "j.db"), {"night": "01:00-08:00"})
        c.set_window("01:00", "done")
        day = dt.date(2026, 10, 2)
        at = lambda h, m=0: dt.datetime.combine(day, dt.time(h, m))
        self.assertFalse(c.in_night(at(0, 30)))
        self.assertTrue(c.in_night(at(1, 10)))            # взвелось в начале окна
        self.assertTrue(c.in_night(at(14, 0)))            # и держится днём, пока очередь не пуста
        c.queue_empty()
        self.assertFalse(c.in_night(at(14, 0)))
        self.assertFalse(c.in_night(at(1, 20)))           # в те же сутки второй раз не взводится
        self.assertEqual(c.night, "01:00–до победного")

    def test_render_transcript(self):
        from consult import render_transcript, brief
        t = {"session": "s", "model": "omni-q6", "rung": 2, "messages": [
            {"role": "user", "content": [{"type": "text", "text": "почини тест"}, {"type": "text", "text": "<system-reminder>x</system-reminder>"}]},
            {"role": "assistant", "content": [{"type": "text", "text": "смотрю"}, {"type": "tool_use", "name": "Bash", "input": {"command": "pytest"}}]},
            {"role": "user", "content": [{"type": "tool_result", "is_error": True, "content": "FAILED test_a"}]}]}
        r = render_transcript(t)
        self.assertIn("[человек] почини тест", r); self.assertNotIn("system-reminder", r)
        self.assertIn('→ Bash {"command": "pytest"}', r); self.assertIn("(ОШИБКА): FAILED test_a", r)
        self.assertIn("почини тест", brief(t, ["подъём"]))


class TurnsClaude(unittest.TestCase):
    """01.10: claude-code кладёт <system-reminder> и tool_result от имени пользователя — это не новый ход"""
    def test_reminders_and_tool_results_are_not_turns(self):
        from sessions import Sessions
        S = Sessions({})
        u = {"role": "user", "content": [{"type": "text", "text": "почини баг"}, {"type": "text", "text": "<system-reminder>\nдата\n</system-reminder>"}]}
        a1 = {"role": "assistant", "content": [{"type": "tool_use", "id": "t1", "name": "Bash", "input": {"command": "ls"}}]}
        r1 = {"role": "user", "content": [{"type": "tool_result", "tool_use_id": "t1", "content": "a.py"},
                                          {"type": "text", "text": "<system-reminder>\nTodo пуст\n</system-reminder>"}]}
        a2 = {"role": "assistant", "content": [{"type": "tool_use", "id": "t2", "name": "Read", "input": {"file_path": "a.py"}}]}
        r2 = {"role": "user", "content": [{"type": "tool_result", "tool_use_id": "t2", "content": "x=1"},
                                          {"type": "text", "text": "<system-reminder>\nдругое напоминание\n</system-reminder>"}]}
        t = [S.classify({"messages": m, "tools": [1]}, {}, "agent", "claude", "s1")["turn"]
             for m in ([u], [u, a1, r1], [u, a1, r1, a2, r2])]
        self.assertEqual(t, [1, 1, 1])
        t4 = S.classify({"messages": [u, a1, r1, a2, r2, {"role": "assistant", "content": "готово"}, {"role": "user", "content": "теперь тесты"}], "tools": [1]},
                        {}, "agent", "claude", "s1")["turn"]
        self.assertEqual(t4, 2)


class TurnsClaudeSynthetic(unittest.TestCase):
    """02.10: служебные тексты claude-code (прерывание, фоновая задача, вывод локальных команд, сводка сжатия) — не новый ход; конфиг настоящий"""
    def test_synthetic_texts_from_config(self):
        import yaml
        from sessions import Sessions
        cfg = yaml.safe_load(open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "dispatcher.yaml"), encoding="utf-8"))["adapters"]
        S = Sessions(cfg)
        u = {"role": "user", "content": [{"type": "text", "text": "почини баг"}]}
        a = lambda i: {"role": "assistant", "content": [{"type": "tool_use", "id": f"t{i}", "name": "Bash", "input": {"command": "ls"}}]}
        res = lambda i, extra: {"role": "user", "content": [{"type": "tool_result", "tool_use_id": f"t{i}", "content": "ok"}] + [{"type": "text", "text": extra}]}
        synth = ["<task-notification>\n<task-id>b1</task-id>\nBackground command completed\n</task-notification>", "[Request interrupted by user]",
                 "<local-command-stdout>Set model to x</local-command-stdout>", "This session is being continued from a previous conversation that ran out of context.",
                 "Continue from where you left off.", "Stop hook feedback: проверь тесты"]
        msgs, turns = [u], []
        turns.append(S.classify({"messages": list(msgs), "tools": [1]}, {}, "agent", "claude", "cs1")["turn"])
        for i, t in enumerate(synth, 1):
            msgs += [a(i), res(i, t)]
            turns.append(S.classify({"messages": list(msgs), "tools": [1]}, {}, "agent", "claude", "cs1")["turn"])
        self.assertEqual(set(turns), {1}, turns)                                           # ни одна вставка не открыла ход
        msgs += [{"role": "assistant", "content": "готово"}, {"role": "user", "content": "теперь тесты"}]
        self.assertEqual(S.classify({"messages": msgs, "tools": [1]}, {}, "agent", "claude", "cs1")["turn"], 2)     # человек — открыл


class TurnsSyntheticAllAgents(unittest.TestCase):
    """02.10: служебные «сообщения пользователя» всех агентов (тексты — из их исходников/бинарников) не открывают ход; настоящий конфиг"""
    def cfg(self):
        import yaml
        from sessions import Sessions
        return Sessions(yaml.safe_load(open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "dispatcher.yaml"), encoding="utf-8"))["adapters"])

    def run_case(self, agent, synth_after_assistant, human_mixed=None):
        S = self.cfg()
        sid = f"x-{agent}"
        base = [{"role": "system", "content": "sys"}, {"role": "user", "content": "сделай сайт"}]
        turns = [S.classify({"messages": list(base), "tools": [1]}, {}, "agent", agent, sid)["turn"]]
        msgs = list(base)
        for t in synth_after_assistant:
            msgs += [{"role": "assistant", "content": "ответ"}, {"role": "user", "content": t}]
            turns.append(S.classify({"messages": list(msgs), "tools": [1]}, {}, "agent", agent, sid)["turn"])
        self.assertEqual(set(turns), {1}, (agent, turns))                               # служебное — тот же ход
        if human_mixed:                                                                  # человек + служебная заметка в одном сообщении — ход
            msgs += [{"role": "assistant", "content": "готово"}, {"role": "user", "content": human_mixed}]
            self.assertEqual(S.classify({"messages": msgs, "tools": [1]}, {}, "agent", agent, sid)["turn"], 2, agent)

    def test_hermes(self):
        self.run_case("hermes", ["[System: The previous response was cut off by a network error mid-stream. Continue.]",
                                 "[System: Your previous response was truncated by the output length limit. Continue exactly.]",
                                 "[System: Continue now. Execute the required tool calls and only send your final answer after completing the task.]",
                                 "You just executed tool calls but returned an empty response. Please process the tool results above.",
                                 "[SYSTEM NOTICE — iteration budget checkpoint] You have used 40 of 90 iterations",
                                 "You've reached the maximum number of tool-calling iterations allowed. Please provide a final response"],
                      human_mixed="[System note: The following is recalled memory context, NOT new user input.]\nтеперь добавь футер")

    def test_kimi_prime_opencode(self):
        self.run_case("kimi", ['<notification type="task.failed">фоновая задача упала</notification>'], human_mixed="добавь футер")
        self.run_case("prime", ["Continue from the saved transcript and restored tool/kernel state."], human_mixed="добавь футер")
        self.run_case("opencode", ["Summarize the task tool output above and continue with your task.",
                                   "Continue if you have next steps, or stop and ask for clarification if you are unsure how to proceed."], human_mixed="добавь футер")

    def test_opencode_user_shell_command(self):
        """07.10 (живой прогон TutorScope): «!команда» человека в opencode — шапка «The following tool was executed by the user»
        не ход, а сообщение человека сразу после результата ЕГО команды — ход (раньше: наоборот, шаг назывался шапкой)"""
        S = self.cfg()
        b = [{"role": "system", "content": "sys"}]
        shell = [{"role": "user", "content": "The following tool was executed by the user"},
                 {"role": "assistant", "content": "", "tool_calls": [{"id": "c1", "type": "function", "function": {"name": "bash", "arguments": "{}"}}]},
                 {"role": "tool", "tool_call_id": "c1", "content": "ls output"}]
        r0 = S.classify({"messages": b + shell[:1], "tools": [1]}, {}, "agent", "opencode", "sh1")
        self.assertEqual(r0["turn"], 0)                                                   # шапка — не ход
        r1 = S.classify({"messages": b + shell + [{"role": "user", "content": "склонируй репо"}], "tools": [1]}, {}, "agent", "opencode", "sh1")
        self.assertEqual(r1["turn"], 1)
        # а результат инструмента МОДЕЛИ + служебная вставка opencode — по-прежнему не ход
        m = b + shell + [{"role": "user", "content": "склонируй репо"},
                         {"role": "assistant", "content": "", "tool_calls": [{"id": "c2", "type": "function", "function": {"name": "read", "arguments": "{}"}}]},
                         {"role": "tool", "tool_call_id": "c2", "content": "img"}, {"role": "user", "content": "Attached media from tool result: x.png"}]
        self.assertEqual(S.classify({"messages": m, "tools": [1]}, {}, "agent", "opencode", "sh1")["turn"], 1)
        # человек вклинился (Esc посреди инструмента / набрал, пока агент работал) — ход, хотя сразу после tool
        m2 = m + [{"role": "assistant", "content": "", "tool_calls": [{"id": "c3", "type": "function", "function": {"name": "bash", "arguments": "{}"}}]},
                  {"role": "tool", "tool_call_id": "c3", "content": "Traceback …"}, {"role": "user", "content": "стоп, окружение — в conda"}]
        r2 = S.classify({"messages": m2, "tools": [1]}, {}, "agent", "opencode", "sh1")
        self.assertEqual((r2["turn"], r2["turn_new"]), (2, 1))

    def test_claude_session_title_is_service(self):
        """07.10: запрос claude-code «назови сессию» (max_tokens 32000, без инструментов) — служебный, не ход человека"""
        S = self.cfg()
        title = {"system": "x-anthropic-billing-header: cc_version=2.1.285.dbb; cc_entrypoint=cli;  You are Claude Code, Anthropic's official CLI for Claude.  "
                           "You are naming a coding session so the user can pick it out of a long list of sessions.",
                 "max_tokens": 32000, "messages": [{"role": "user", "content": "<session> 17*23? </session> Write the title"}]}
        r = S.classify(title, {}, "agent", "claude", "ct1")
        self.assertEqual((r["service"], r["turn"]), ("title", 0))
        r2 = S.classify({"system": "You are Claude Code", "tools": [1], "messages": [{"role": "user", "content": "17*23?"}]}, {}, "agent", "claude", "ct1")
        self.assertEqual(r2["turn"], 1)

    def test_claude_text_block_level(self):
        """служебный блок в одном сообщении с текстом человека: блок отсекается, человек остаётся"""
        S = self.cfg()
        u = {"role": "user", "content": [{"type": "text", "text": "задача"}]}
        m = [u, {"role": "assistant", "content": "ок"},
             {"role": "user", "content": [{"type": "text", "text": "<task-notification>\nфон завершён\n</task-notification>"}, {"type": "text", "text": "а теперь тесты"}]}]
        S.classify({"messages": [u], "tools": [1]}, {}, "agent", "claude", "cb1")
        r = S.classify({"messages": m, "tools": [1]}, {}, "agent", "claude", "cb1")
        self.assertEqual(r["turn"], 2)


class RestartKeepsTurns(unittest.TestCase):
    """07.10 (живой прогон TutorScope): после перезапуска Диспетчера номер хода и отпечаток сообщения человека восстанавливаются из
    state.json — новое сообщение открывает НОВЫЙ ход (раньше снова «ход 1» и работа копилась в старом шаге), старое — не открывает"""
    def test_restart(self):
        d = tempfile.mkdtemp()
        os.environ.update(DISPATCHER_JOURNAL=os.path.join(d, "journal.db"), DISPATCHER_TEST="1")
        import importlib, sys, time
        sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        app = importlib.import_module("app")
        app.STATE_PATH = os.path.join(d, "state.json")
        s, msgs = "opencode:ses_x", [{"role": "system", "content": "sys"}, {"role": "user", "content": "склонируй репо"}]
        r = app.SESS.classify({"messages": msgs, "tools": [1]}, {"x-session-affinity": "ses_x"}, "agent", "opencode", "ses_x")
        sess = r["session"]
        app.SEEN[sess] = time.time(); app.save_state()
        app.SESS.s.clear(); app.load_state()                                   # «перезапуск»
        msgs2 = msgs + [{"role": "assistant", "content": "ok"}]
        self.assertEqual(app.SESS.classify({"messages": msgs2, "tools": [1]}, {}, "agent", "opencode", "ses_x")["turn_new"], 0)
        msgs3 = msgs2 + [{"role": "user", "content": "окружение — в conda"}]
        r3 = app.SESS.classify({"messages": msgs3, "tools": [1]}, {}, "agent", "opencode", "ses_x")
        self.assertEqual((r3["turn"], r3["turn_new"]), (2, 1))


class NoEvictParallel(unittest.TestCase):
    """07.10: два агента на разных моделях OmniCoder не гоняют модель туда-обратно, пока другой работает"""
    def test_choice(self):
        d = tempfile.mkdtemp()
        os.environ.update(DISPATCHER_JOURNAL=os.path.join(d, "journal.db"), DISPATCHER_TEST="1")
        import importlib, sys, time
        sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        app = importlib.import_module("app")
        from unittest.mock import patch
        legacy = patch.object(app, "OMNI", (*app.OMNI, "omni-q6", "omni-q6x2"))
        legacy.start()
        self.addCleanup(legacy.stop)
        A, B = "opencode:sa", "hermes:sb"
        app.ADDR.update({A: "opencode:ra", B: "hermes:rb"})
        app.SEEN.update({A: time.time(), B: time.time()})
        app.LAST_MODEL[A] = "omni-q4x2"
        m, why = app.no_evict_choice("omni-q6x2", "omni-q4x2", 20000, B)
        self.assertEqual(m, "omni-q4x2"); self.assertIn("рассуждением", why)
        self.assertEqual(app.no_evict_choice("gen", "omni-q4x2", 20000, B), ("gen", None))            # gen — как просили
        app.LAST_MODEL[A] = "omni-q4"
        self.assertEqual(app.no_evict_choice("omni-q4x2", "omni-q4", 20000, B), ("omni-q4x2", None))  # брат — решает sibling_choice
        self.assertEqual(app.no_evict_choice("omni-q6", "omni-q4", 20000, B)[0], "omni-q4")           # другая модель — не выгоняем
        app.LAST_MODEL[A] = "omni-q4x2"
        over_slot = app.PROFILES["omni-q4x2"]["ctx"] - app.CFG["max_tokens_cap_think"] + 1
        self.assertEqual(app.no_evict_choice("omni-q6x2", "omni-q4x2", over_slot, B)[0], "omni-q6x2")
        app.SEEN[A] = time.time() - 600
        app.LIVE[A] = {"model": "omni-q4x2", "since": time.time() - 300}
        self.assertEqual(app.no_evict_choice("omni-q6x2", "omni-q4x2", 20000, B)[0], "omni-q4x2")     # долгий запрос идёт — не выгоняем
        app.LIVE.pop(A)
        self.assertEqual(app.no_evict_choice("omni-q6x2", "omni-q4x2", 20000, B), ("omni-q6x2", None))  # другой давно молчит


class LiveSlotAttribution(unittest.TestCase):
    """09.10 (живой прогон): прогресс слота — сессии, только если на модели один запрос ВСЕГО, включая служебные
    (сжатие claude шло в слот, а карточка kimi показывала «читает 54.6K из 89.2K»)"""
    def test_service_request_not_attributed(self):
        d = tempfile.mkdtemp()
        os.environ.update(DISPATCHER_JOURNAL=os.path.join(d, "journal.db"), DISPATCHER_TEST="1")
        import asyncio, importlib, sys, time
        sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        app = importlib.import_module("app")
        slot = [{"is_processing": True, "n_prompt_tokens": 89200, "n_prompt_tokens_processed": 54600, "next_token": [{"n_decoded": 0}]}]

        class R:
            def json(self):
                return slot

        class C:
            async def get(self, *a, **k):
                return R()
        old = app.CLIENT, app.running_model, dict(app.GUARD.active)
        app.CLIENT = C()

        async def run():
            return "omni-q4"
        app.running_model = run
        K = "kimi:live1"
        try:
            app.LIVE[K] = {"rq": 1, "since": time.time() - 10, "model": "omni-q4", "phase": "запрос"}
            app.GUARD.active.clear(); app.GUARD.active["omni-q4"] = 1
            out = {K: {}}
            asyncio.run(app.add_live(out, {}))
            self.assertEqual(out[K]["now"]["phase"], "читает контекст")           # один запрос — его прогресс
            app.GUARD.active["omni-q4"] = 2                                        # + служебный (сжатие другого агента)
            out = {K: {}}
            asyncio.run(app.add_live(out, {}))
            self.assertEqual(out[K]["now"]["phase"], "запрос")
            self.assertNotIn("prompt_total", out[K]["now"])
        finally:
            app.LIVE.pop(K, None)
            app.CLIENT, app.running_model = old[0], old[1]
            app.GUARD.active.clear(); app.GUARD.active.update(old[2])


class ShapedEstimate(unittest.TestCase):
    """07.10: оценка контекста — по тому, что модель увидит в форме ступени (core/slim — только базовые инструменты)"""
    def test_shaped(self):
        d = tempfile.mkdtemp()
        os.environ.update(DISPATCHER_JOURNAL=os.path.join(d, "journal.db"), DISPATCHER_TEST="1")
        import importlib, sys
        sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        app = importlib.import_module("app")
        big = [{"type": "function", "function": {"name": f"tool{i}", "description": "x" * 3000, "parameters": {"type": "object"}}} for i in range(20)]
        base = [{"type": "function", "function": {"name": n, "parameters": {"type": "object"}}} for n in ("bash", "read", "edit", "bridge_win_cmd")]
        body = {"tools": big + base, "messages": [{"role": "user", "content": "задача"}]}
        full = app.est_tokens(body)
        app.ESC.state("opencode:sh1").update(base="omni-q4", aware=True, rung=0)
        old_ladder = app.ESC.ladder                      # в общем прогоне конфиг может быть тестовым (лестница без форм) — задаём явно
        app.ESC.ladder = lambda base, aware=False: [{"model": "omni-q4", "think": False, "agent": "core"}]
        try:
            shaped = app.shaped_est(body, "opencode", "opencode:sh1", full)
        finally:
            app.ESC.ladder = old_ladder
        self.assertLess(shaped, full / 5)
        self.assertEqual(app.shaped_est(body, "opencode", "opencode:нет", full), full)       # форма неизвестна — как было
        self.assertEqual(app._msg_text_len([{"role": "user", "content": 'a\n"b"'}]), 5 + 18)  # текст, не JSON


class JailTest(unittest.TestCase):
    def test_escape_blocked(self):
        d = tempfile.mkdtemp(); os.makedirs(os.path.join(d, "src")); open(os.path.join(d, "src", "a.txt"), "w").write("hello\nworld\n")
        os.symlink("/etc", os.path.join(d, "out"))
        j = Jail(d)
        self.assertIn("a.txt", j.call("list_dir", '{"path": "src"}'))
        self.assertIn("2: world", j.call("read_file", '{"path": "src/a.txt"}'))
        self.assertIn("src/a.txt:2", j.call("grep", '{"pattern": "wor"}'))
        for bad in ('{"path": "../"}', '{"path": "out/passwd"}', '{"path": "/etc/passwd"}'):
            self.assertIn("вне папки", j.call("read_file", bad))
        self.assertIn("нет инструмента", j.call("write_file", "{}"))


if __name__ == "__main__":
    unittest.main()
