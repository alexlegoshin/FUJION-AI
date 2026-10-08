"""Тесты B5 (эскалация) на фальшивой модели. Конфиг — копия dispatcher.yaml с earn_n=2 < fail_k=3 (проверить оба пути).
Запуск: bash tests/run.sh tests.test_b5"""
import json, os, tempfile, unittest

import httpx, yaml

import tests.test_b1 as T1

D = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FP, U = T1.FP, T1.U
SYS = {"role": "system", "content": "You are a coding agent."}
TOOLS = [{"type": "function", "function": {"name": "bash", "parameters": {"type": "object"}}}]


def call(i, cmd="pytest"):
    return {"role": "assistant", "content": "", "tool_calls": [{"id": f"c{i}", "type": "function", "function": {"name": "bash", "arguments": json.dumps({"cmd": cmd})}}]}


def res(i, out):
    return {"role": "tool", "tool_call_id": f"c{i}", "content": out}


class B5(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        c = yaml.safe_load(open(os.path.join(D, "dispatcher.yaml")))
        c["escalation"]["earn_n"] = 2
        cls.cfg = tempfile.mktemp(suffix=".yaml"); yaml.safe_dump(c, open(cls.cfg, "w"), allow_unicode=True)
        T1.B1.start(config=cls.cfg)

    @classmethod
    def tearDownClass(cls):
        for p in T1.B1.procs:
            p.terminate(); p.wait()
        T1.B1.procs = []
        os.environ.pop("DISPATCHER_CONFIG", None)

    def post(self, sid, msgs, stream=False, tools=TOOLS, model="omni-q6", path="/v1/chat/completions"):
        body = {"model": model, "messages": msgs, "stream": stream}
        if tools:
            body["tools"] = json.loads(json.dumps(tools))
        return httpx.post(f"{U}/a/opencode/{sid}{path}", json=body, timeout=60)

    def events(self):
        return [e for e in httpx.get(f"http://127.0.0.1:{FP}/_events").json() if e[0] == "start"]

    def journal(self):
        import sqlite3
        db = sqlite3.connect(T1.B1.jdb)
        cols = [c[1] for c in db.execute("PRAGMA table_info(requests)")]
        return [dict(zip(cols, r)) for r in db.execute("SELECT * FROM requests ORDER BY id")]

    # ---- escalate всегда в списке
    def test_inject_openai_and_not_without_tools(self):
        self.post("inj", [SYS, {"role": "user", "content": "x"}])
        self.assertIn("escalate", self.events()[-1][3]["tools"])
        self.post("inj2", [SYS, {"role": "user", "content": "x"}], tools=None)
        self.assertEqual(self.events()[-1][3]["tools"], [])

    def test_inject_anthropic(self):
        httpx.post(f"{U}/a/claude/an/v1/messages", json={"model": "omni-q6", "max_tokens": 50, "messages": [{"role": "user", "content": "x"}],
                                                          "tools": [{"name": "Bash", "input_schema": {"type": "object"}}]}, timeout=30)
        last = httpx.get(f"http://127.0.0.1:{FP}/_last").json()
        self.assertEqual([t["name"] for t in last["tools"]], ["Bash", "escalate"])
        self.assertIn("input_schema", last["tools"][1])

    # ---- ранний escalate перехватывается: агент его не видит
    def test_early_escalate_intercepted(self):
        r = self.post("early", [SYS, {"role": "user", "content": "FAKE_ESCALATE почини"}])
        m = r.json()["choices"][0]["message"]
        self.assertEqual(m["content"], "ok после рано"); self.assertFalse(m.get("tool_calls"))
        j = self.journal()[-1]
        self.assertEqual((j["esc_early"], j["hops"]), (1, 1))

    def test_early_escalate_stream(self):
        with httpx.stream("POST", f"{U}/a/opencode/early_s/v1/chat/completions",
                          json={"model": "omni-q6", "stream": True, "tools": TOOLS, "messages": [SYS, {"role": "user", "content": "FAKE_ESCALATE"}]}, timeout=60) as r:
            txt = b"".join(r.iter_raw()).decode()
        self.assertIn("ok после рано", txt); self.assertNotIn("escalate", txt)

    def test_keepalive_while_model_writes_buffered_answer(self):
        """08.10 (живой прогон kimi): с escalate ответ копится целиком; пока модель пишет (токены идут непрерывно), клиент раньше
        не получал ни байта — ответ дольше 300 с рвался таймаутом undici, агент переспрашивал. Теперь keep-alive идёт по часам"""
        import time
        httpx.get(f"http://127.0.0.1:{FP}/_drip", params={"model": "omni-q6", "sec": 0.3, "n": 10})
        try:
            gaps = []
            with httpx.stream("POST", f"{U}/a/opencode/drip/v1/chat/completions",
                              json={"model": "omni-q6", "stream": True, "tools": TOOLS, "messages": [SYS, {"role": "user", "content": "пиши долго"}]},
                              timeout=60) as r:
                last = time.monotonic()
                for _ in r.iter_raw():
                    now = time.monotonic(); gaps.append(now - last); last = now
            self.assertLess(max(gaps), 1.5, gaps)                           # клиент не сидел без байтов дольше ~KA (0.5 с) + запас
            self.assertGreaterEqual(self.journal()[-1]["keepalives"], 3)
        finally:
            httpx.get(f"http://127.0.0.1:{FP}/_drip", params={"model": "omni-q6", "sec": 0})

    # ---- застревание: 3 неудачи из 6 -> ступень 1 (та же модель + рассуждение), ещё 3 -> ступень 2 (генералист)
    def test_stall_ladder(self):
        h = [SYS, {"role": "user", "content": "почини тесты"}]
        self.post("stall", h)
        for i in range(3):
            h += [call(i, f"try{i}"), res(i, "Traceback (most recent call last):\nAssertionError")]
            self.post("stall", h)
        e = self.events()[-1]
        # 01.10 вечер, лестница пролётами (база Q6, без форм): Q6 быстро → Q4 думает → Q6 думает → gen
        self.assertEqual((e[1], e[3]["think"], e[3]["note"]), ("omni-q4", True, True))
        for i in range(3, 6):
            h += [call(i, f"try{i}"), res(i, "FAILED test_x")]
            r = self.post("stall", h)
        self.assertEqual((self.events()[-1][1], self.events()[-1][3]["think"]), ("omni-q6", True))
        self.assertEqual(self.journal()[-1]["rung"], 2)
        for i in range(6, 9):                                 # ещё 3 неудачи — генералист
            h += [call(i, f"try{i}"), res(i, "FAILED test_y")]
            r = self.post("stall", h)
        self.assertEqual(r.json()["choices"][0]["message"]["content"], "ok-gen")
        self.assertEqual(self.journal()[-1]["rung"], 3)

    def test_repeat_same_call(self):
        h = [SYS, {"role": "user", "content": "что-то"}]
        self.post("rep", h)
        for i in range(3):
            h += [call(i, "ls"), res(i, "file.txt")]           # без ошибок, но один и тот же вызов
            self.post("rep", h)
        self.assertTrue(self.events()[-1][3]["think"])
        self.assertIn("подряд", self.journal()[-1]["esc_why"] or "")

    def test_waiting_for_human_is_not_a_repeat(self):
        """08.10 (живой прогон opencode/habits): wait_decision подряд с тем же request_id — ожидание решения человека, не застревание"""
        h = [SYS, {"role": "user", "content": "проверь страницу"}]
        self.post("waitd", h)
        for i in range(4):
            h += [{"role": "assistant", "content": "", "tool_calls": [{"id": f"w{i}", "type": "function", "function": {
                "name": "bridge_wait_decision", "arguments": json.dumps({"request_id": "7525c56e66"})}}]},
                  res(i, "⏳ Команда ЖДЁТ решения человека в пульте FUJION")]
            self.post("waitd", h)
        self.assertFalse(self.events()[-1][3]["think"])
        self.assertNotIn("подряд", self.journal()[-1]["esc_why"] or "")

    # ---- заработанный escalate (неудач ≥ earn_n=2 < fail_k=3) -> ступень вверх без «рано»
    def test_earned_escalate(self):
        h = [SYS, {"role": "user", "content": "FAKE_ESCALATE сложное"}]
        self.post("earn", h)
        for i in range(2):
            h += [call(i, f"t{i}"), res(i, "Error: nope")]
            r = self.post("earn", h[:])
        # после 2 неудач модель зовёт escalate (метка в user) -> принят: ступень 1, запрос повторён с рассуждением
        j = self.journal()[-1]
        self.assertEqual(j["rung"], 1); self.assertIn("заработано", j["esc_why"] or "")

    # ---- вершина лестницы (база gen: одна ступень выше) -> «нужна помощь человека»
    def test_top_of_ladder(self):
        h = [SYS, {"role": "user", "content": "невозможное"}]
        self.post("top", h, model="gen")
        for i in range(6):
            h += [call(i, f"x{i}"), res(i, "Traceback (most recent call last):")]
            r = self.post("top", h, model="gen")
        self.assertIn("помощь человека", r.json()["choices"][0]["message"]["content"])

    # ---- память провала: новый ход в той же сессии не ниже достигнутой ступени
    def test_failure_memory(self):
        h = [SYS, {"role": "user", "content": "задача 1"}]
        self.post("mem", h)
        for i in range(3):
            h += [call(i, f"m{i}"), res(i, "Traceback (most recent call last):")]
            self.post("mem", h)
        h += [{"role": "assistant", "content": "сделал"}, {"role": "user", "content": "задача 2"}]
        self.post("mem", h)
        self.assertTrue(self.events()[-1][3]["think"])


if __name__ == "__main__":
    unittest.main()
