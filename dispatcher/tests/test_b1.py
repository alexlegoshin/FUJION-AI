"""Тесты B1 на фальшивом upstream (без моделей и GPU). Запуск: .venv/bin/python -m unittest tests.test_b1 -v (из папки dispatcher)."""
import json, os, sqlite3, subprocess, sys, tempfile, time, unittest

import httpx
import yaml

D = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PY = os.path.join(D, ".venv", "bin", "python")
FP, DP = 18080, 18090
U = f"http://127.0.0.1:{DP}"


def up(port, timeout=20):
    t = time.time()
    while time.time() - t < timeout:
        try:
            httpx.get(f"http://127.0.0.1:{port}/v1/models", timeout=1); return
        except Exception:
            time.sleep(0.2)
    raise RuntimeError(f"порт {port} не поднялся")


class B1(unittest.TestCase):
    procs = []

    @classmethod
    def start(cls, running="", config=None):
        for p in cls.procs:
            p.terminate(); p.wait()
        cls.procs = []
        cls.jdb = os.path.join(tempfile.mkdtemp(prefix="dispatcher-test-"), "journal.db")
        with open(config or os.path.join(D, "dispatcher.yaml"), encoding="utf-8") as file:
            cfg = yaml.safe_load(file)
        if os.environ.get("DISPATCHER_POLICY") != "manual":
            with open(os.path.join(D, "tests", "legacy_profiles.yaml"), encoding="utf-8") as file:
                legacy = yaml.safe_load(file)
            cfg["profiles"].update(legacy["profiles"])
            cfg["guard"]["vram_mib"].update(legacy["vram_mib"])
            cfg["guard"]["vram_fallback"] = legacy["vram_fallback"]
            cfg["route"]["wider"].update(legacy["wider"])
            cfg["escalation"]["spans"].update(legacy["spans"])
        config_path = os.path.join(os.path.dirname(cls.jdb), "dispatcher.yaml")
        with open(config_path, "w", encoding="utf-8") as file:
            yaml.safe_dump(cfg, file, allow_unicode=True)
        env = dict(os.environ, FAKE_PORT=str(FP), FAKE_RUNNING=running, DISPATCHER_UPSTREAM=f"http://127.0.0.1:{FP}",
                   DISPATCHER_PORT=str(DP), DISPATCHER_JOURNAL=cls.jdb, DISPATCHER_KEEPALIVE="0.5", DISPATCHER_TEST="1",
                   DISPATCHER_RELIEF_FLAG=cls.relief if hasattr(cls, "relief") else "/nonexistent/flag",
                   DISPATCHER_CONFIG=config_path, FAKE_MODELS=json.dumps(list(cfg["profiles"])))
        # 08.10: копии ответов консультанта — во временную папку для ЛЮБОГО запуска тестов (раньше только test_system; тест
        # монстра в test_b4 насорил 14 файлов в настоящую F:\Documents\Agents_Utilities\Monster)
        env.setdefault("DISPATCHER_MIRROR_DIR", tempfile.mkdtemp(prefix="mirror_"))
        cls.procs.append(subprocess.Popen([PY, os.path.join(D, "tests", "fake_upstream.py")], env=env))
        cls.procs.append(subprocess.Popen([PY, os.path.join(D, "app.py")], env=env, cwd=D))
        up(FP); up(DP)

    @classmethod
    def setUpClass(cls):
        cls.start()

    @classmethod
    def tearDownClass(cls):
        for p in cls.procs:
            p.terminate(); p.wait()

    def chat(self, path="/a/opencode/r1/v1/chat/completions", **body):
        body.setdefault("messages", [{"role": "user", "content": "привет"}])
        return httpx.post(U + path, json=body, headers=body.pop("_h", {}), timeout=30)

    def last(self):
        return httpx.get(f"http://127.0.0.1:{FP}/_last").json()

    def journal(self):
        db = sqlite3.connect(self.jdb)
        cols = [c[1] for c in db.execute("PRAGMA table_info(requests)")]
        return [dict(zip(cols, r)) for r in db.execute("SELECT * FROM requests ORDER BY id")]

    # ---- пропуск и журнал
    def test_nonstream_and_journal(self):
        r = self.chat(model="omni-q6")
        self.assertEqual(r.json()["choices"][0]["message"]["content"], "ok")
        j = self.journal()[-1]
        self.assertEqual((j["client"], j["agent"], j["sid"], j["model"], j["status"], j["prompt_n"], j["cache_n"]), ("agent", "opencode", "r1", "omni-q6", 200, 120, 900))
        self.assertEqual(j["user_preview"], "привет")

    def test_stream_passthrough(self):
        with httpx.stream("POST", U + "/a/hermes/r2/v1/chat/completions", json={"model": "omni-q6", "stream": True, "messages": [{"role": "user", "content": "x"}]}, timeout=30) as r:
            txt = b"".join(r.iter_raw()).decode()
        self.assertEqual([w for w in ("раз", "два", "три") if w in txt], ["раз", "два", "три"])
        self.assertTrue(txt.rstrip().endswith("data: [DONE]"))
        self.assertEqual(self.journal()[-1]["gen_n"], 3)

    def test_disconnect_before_and_after_final_event(self):
        for marker, delay, status in (("раз", "x-fake-final-delay", 499),
                                      ('"finish_reason": "stop"', "x-fake-tail-delay", 200)):
            with self.subTest(status=status):
                sid = f"stream-close-{status}"
                with httpx.stream("POST", f"{U}/a/hermes/{sid}/v1/chat/completions", timeout=10,
                                  headers={delay: "5"}, json={"model": "omni-q4", "stream": True,
                                                              "messages": [{"role": "user", "content": "fixture"}]}) as r:
                    lines = r.iter_lines()
                    self.assertTrue(any(marker in line for line in lines))
                    self.assertEqual(next(lines), "")
                deadline = time.monotonic() + 3
                row = None
                while time.monotonic() < deadline:
                    row = next((entry for entry in self.journal() if entry["sid"] == sid), None)
                    if row:
                        break
                    time.sleep(0.05)
                self.assertIsNotNone(row)
                self.assertEqual(row["status"], status, row)
                if status == 200:
                    self.assertEqual(row["gen_n"], 3)

    def test_keepalive_while_upstream_silent(self):
        with httpx.stream("POST", U + "/a/kimi/r3/v1/chat/completions", json={"model": "omni-q6", "stream": True, "messages": [{"role": "user", "content": "x"}]},
                          headers={"x-fake-delay": "2.2"}, timeout=30) as r:
            txt = b"".join(r.iter_raw()).decode()
        self.assertGreaterEqual(txt.count(": keep-alive"), 3)
        self.assertIn("три", txt)
        self.assertGreaterEqual(self.journal()[-1]["keepalives"], 3)

    # ---- маршрут auto (B1: правила)
    def test_auto_default(self):
        self.chat(model="auto"); self.assertEqual(self.last()["model"], "omni-q4")     # 01.10 вечер: старт — Q4

    def test_auto_long_context(self):
        self.chat(model="auto", messages=[{"role": "user", "content": "я" * 420000}])
        self.assertEqual(self.last()["model"], "omni-q4")

    def test_auto_refuse(self):
        # агенту — стандартная ошибка переполнения (сожмёт историю сам), не «СТОП» (01.10 вечер)
        r = self.chat(model="auto", messages=[{"role": "user", "content": "я" * 900000}])
        self.assertEqual(r.status_code, 400)
        self.assertEqual(r.json()["error"]["code"], "context_length_exceeded")

    # ---- изоляция моделей без цензуры (§12)
    def test_free_forbidden_for_agents(self):
        self.assertEqual(self.chat(model="free-qwen").status_code, 403)
        self.assertEqual(self.chat(path="/v1/chat/completions", model="free-gemma").status_code, 403)

    def test_offline_only_free(self):
        self.assertEqual(self.chat(path="/offline/v1/chat/completions", model="free-qwen").status_code, 200)
        self.assertEqual(self.chat(path="/offline/v1/chat/completions", model="omni-q6").status_code, 403)

    def test_offline_rejects_network_and_execution_tools(self):
        for name in ('web_search', 'read_page', 'bash', 'write_file'):
            r = self.chat(path='/offline/v1/chat/completions', model='free-qwen',
                          tools=[{'type': 'function', 'function': {'name': name, 'parameters': {'type': 'object'}}}])
            self.assertEqual(r.status_code, 403, name)

    def test_models_filtered(self):
        a = [m["id"] for m in httpx.get(U + "/a/opencode/r1/v1/models").json()["data"]]
        o = [m["id"] for m in httpx.get(U + "/offline/v1/models").json()["data"]]
        self.assertNotIn("free-qwen", a); self.assertIn("omni-q6", a)
        self.assertEqual(sorted(o), ["free-gemma", "free-qwen"])

    # ---- совместимость claude-code и ограничение вывода
    def test_claude_system_compat(self):
        body = {"model": "omni-q6", "max_tokens": 50, "system": [{"type": "text", "text": "A"}, {"type": "text", "text": "B"}],
                "messages": [{"role": "user", "content": "hi"}, {"role": "system", "content": [{"type": "text", "text": "ENV"}]}]}
        r = httpx.post(U + "/a/claude/r9/v1/messages?beta=true", json=body, timeout=30)
        self.assertEqual(r.status_code, 200, r.text)
        last = self.last()
        self.assertEqual(last["system"], "A\n\nB")                          # system посреди переписки наверх не переносится (кэш)
        self.assertFalse(any(m["role"] == "system" for m in last["messages"]))
        self.assertIn("<system-reminder>\nENV", last["messages"][1]["content"][0]["text"])   # стал текстом пользователя на своём месте

    def test_claude_leading_system_merged(self):
        body = {"model": "omni-q6", "max_tokens": 50, "system": "S", "messages": [{"role": "system", "content": "LEAD"}, {"role": "user", "content": "hi"}]}
        self.assertEqual(httpx.post(U + "/a/claude/r10/v1/messages", json=body, timeout=30).status_code, 200)
        last = self.last()
        self.assertEqual((last["system"], last["messages"][0]["role"]), ("S\n\nLEAD", "user"))
        self.assertEqual(self.journal()[-1]["prompt_n"], 77)

    def test_max_tokens_clamp(self):
        self.chat(model="omni-q6", max_tokens=50000); self.assertEqual(self.last()["max_tokens"], 8192)
        self.chat(model="omni-q6", max_tokens=50000, chat_template_kwargs={"enable_thinking": True}); self.assertEqual(self.last()["max_tokens"], 12288)

    # ---- ошибки upstream
    def test_upstream_error_stream(self):
        with httpx.stream("POST", U + "/v1/chat/completions", json={"model": "boom", "stream": True, "messages": [{"role": "user", "content": "x"}]}, timeout=30) as r:
            txt = b"".join(r.iter_raw()).decode()
        self.assertIn("fake upstream failure", txt)
        self.assertEqual(self.journal()[-1]["status"], 500)


class B1Inertia(unittest.TestCase):
    """инерция: уже загружена omni-q4 и запрос влезает — идём в неё, не перегружая модель"""

    @classmethod
    def setUpClass(cls):
        B1.start(running="omni-q4")

    @classmethod
    def tearDownClass(cls):
        for p in B1.procs:
            p.terminate(); p.wait()
        B1.procs = []

    def test_inertia(self):
        httpx.post(U + "/a/opencode/r1/v1/chat/completions", json={"model": "auto", "messages": [{"role": "user", "content": "x"}]}, timeout=30)
        self.assertEqual(httpx.get(f"http://127.0.0.1:{FP}/_last").json()["model"], "omni-q4")


if __name__ == "__main__":
    unittest.main()
