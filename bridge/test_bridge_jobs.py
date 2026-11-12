"""Тесты моста, этап 1 (правки 05.11, пп. 4 и 8): мгновенный ответ с состоянием, долгие команды фоном, job_status «только новое»,
петля, код выхода, аргументы строкой, честные ошибки, чужие каналы conda. Фальшивый исполнитель, Windows не трогается.
Запуск: ../dispatcher/.venv/bin/python -m unittest test_bridge_jobs -v"""
import json, os, subprocess, sys, tempfile, time, unittest

import httpx

H = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, H)
PY = os.path.join(H, "..", "dispatcher", ".venv", "bin", "python")
P = 17011
U = f"http://127.0.0.1:{P}"


class Stage1(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp()
        cls.settings = os.path.join(cls.tmp, "settings.json")
        json.dump({"perms": "light", "v": 2}, open(cls.settings, "w"))
        cls.env = dict(os.environ, BRIDGE_FAKE_EXEC="1", BRIDGE_PORT=str(P), BRIDGE_DB=os.path.join(cls.tmp, "b.db"), BRIDGE_SETTINGS=cls.settings,
                       BRIDGE_FAST_WAIT="2", BRIDGE_LOOP_POLLS="2", BRIDGE_LOOP_IDLE="0")
        cls.p = subprocess.Popen([PY, os.path.join(H, "server.py")], env=cls.env)
        for _ in range(100):
            try:
                httpx.get(U + "/pending", timeout=1); break
            except Exception:
                time.sleep(0.1)

    @classmethod
    def tearDownClass(cls):
        cls.p.terminate(); cls.p.wait()

    def req(self, kind, command, session="s1"):
        return httpx.post(U + "/request", json={"kind": kind, "command": command, "cwd": self.tmp, "agent": "opencode", "session": session}).json()

    def wait(self, r, t=15):
        return httpx.get(U + f"/wait/{r['id']}?timeout={t}", timeout=t + 10).json()

    def test_request_answers_at_once(self):
        """команда, которая идёт дольше FAST_WAIT, не держит ответ на /request: состояние running и номер — сразу"""
        t0 = time.time()
        r = self.req("win_cmd", "pytest slowfake -q")
        self.assertLess(time.time() - t0, 1.0)
        self.assertEqual(r["state"], "running"); self.assertTrue(r["id"])

    def test_long_command_finishes_with_exit_code(self):
        r = self.req("win_cmd", "pytest -q")
        w = self.wait(r)
        self.assertEqual((w["state"], w["code"]), ("done", 0)); self.assertIn("pytest -q", w["output"]); self.assertTrue(w["job"])

    def test_long_command_goes_on_in_background(self):
        r = self.req("win_cmd", "pytest slowfake -q")
        w = self.wait(r)
        self.assertEqual(w["state"], "done"); self.assertIn("НЕ оборвана", w["output"]); self.assertIn(w["job"], w["output"])
        s = httpx.get(U + f"/job/{w['job']}").json()
        self.assertTrue(s["running"]); self.assertIsNone(s["exit_code"])

    def test_plain_command_is_not_a_job(self):
        r = self.req("win_cmd", "dir")
        self.assertFalse(self.wait(r).get("job"))

    def test_job_status_gives_only_news(self):
        w = self.wait(self.req("job_start", "serve.bat"))
        job = w["job"]
        s1 = httpx.get(U + f"/job/{job}").json()
        self.assertIn("serve.bat", s1["log_tail"]); self.assertTrue(s1["new"])
        s2 = httpx.get(U + f"/job/{job}").json()
        self.assertEqual((s2["log_tail"], s2["new"]), ("", False))
        with open(os.path.join(self.tmp, ".jobs", f"{job}.log"), "a") as f:
            f.write("listening on 8100\n")
        s3 = httpx.get(U + f"/job/{job}?wait=3", timeout=10).json()
        self.assertEqual(s3["log_tail"], "listening on 8100")
        s4 = httpx.get(U + f"/job/{job}?full=1").json()
        self.assertIn("serve.bat", s4["log_tail"]); self.assertIn("8100", s4["log_tail"])

    def test_job_status_waits_for_news(self):
        job = self.wait(self.req("job_start", "serve2.bat"))["job"]
        httpx.get(U + f"/job/{job}")                                  # забрали старое
        t0 = time.time()
        s = httpx.get(U + f"/job/{job}?wait=2", timeout=10).json()
        self.assertGreaterEqual(time.time() - t0, 1.8); self.assertFalse(s["new"])

    def test_exit_code_is_reported(self):
        job = self.wait(self.req("job_start", "build.bat"))["job"]
        open(os.path.join(self.tmp, ".jobs", f"{job}.exit"), "w").write("3\r\n")
        s = httpx.get(U + f"/job/{job}").json()
        self.assertEqual((s["running"], s["exit_code"]), (False, 3))

    def test_loop_warning_and_lamp(self):
        """зависшая задача, а агент опрашивает её снова и снова: предупреждение ему и лампа «петля» в ЦУП"""
        job = self.wait(self.req("job_start", "conda create hang"))["job"]
        q = "&agent=opencode&session=loopS"
        httpx.get(U + f"/job/{job}?wait=0{q}")                        # забрали старое
        notes = [httpx.get(U + f"/job/{job}?wait=0{q}").json()["note"] for _ in range(3)]
        self.assertIsNone(notes[0]); self.assertIn("ПЕТЛЯ", notes[1] or notes[2])
        self.assertIn(("opencode", "loopS"), [(x["agent"], x["session"]) for x in httpx.get(U + "/loops").json()])
        with open(os.path.join(self.tmp, ".jobs", f"{job}.log"), "a") as f:
            f.write("fetching metadata\n")
        httpx.get(U + f"/job/{job}?wait=0{q}")
        self.assertNotIn(("opencode", "loopS"), [(x["agent"], x["session"]) for x in httpx.get(U + "/loops").json()])

    def mcp(self, calls, bridge=U):
        env = dict(os.environ, FUJION_BRIDGE=bridge, FUJION_AGENT="prime", FUJION_SESSION="mcp-s1", FUJION_BRIDGE_STEP="5")
        p = subprocess.Popen([sys.executable, os.path.join(H, "mcp_bridge.py")], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, env=env)
        out = []
        for i, (name, args) in enumerate(calls, 1):
            p.stdin.write(json.dumps({"jsonrpc": "2.0", "id": i, "method": "tools/call", "params": {"name": name, "arguments": args}}, ensure_ascii=False) + "\n")
            p.stdin.flush()
            out.append(json.loads(p.stdout.readline())["result"])
        p.stdin.close(); p.wait()
        return out

    def test_mcp_arguments_as_string(self):
        """prime отдаёт аргументы строкой — раньше «string indices must be integers»"""
        r = self.mcp([("win_cmd", json.dumps({"command": "ver"})), ("win_cmd", "echo plain")])
        self.assertFalse(r[0]["isError"]); self.assertIn("ver", r[0]["content"][0]["text"])
        self.assertFalse(r[1]["isError"]); self.assertIn("echo plain", r[1]["content"][0]["text"])

    def test_mcp_job_status_text(self):
        job = self.wait(self.req("job_start", "serve3.bat"))["job"]
        r = self.mcp([("job_status", {"job": job, "wait": 0})])[0]
        txt = r["content"][0]["text"]
        self.assertIn(f"задача {job}: работает", txt); self.assertIn("serve3.bat", txt)
        r = self.mcp([("job_status", {"job": "job_nope", "wait": 0})])[0]
        self.assertTrue(r["isError"]); self.assertIn("мост ответил ошибкой", r["content"][0]["text"]); self.assertNotIn("недоступен", r["content"][0]["text"])

    def test_mcp_unavailable_only_when_service_is_down(self):
        r = self.mcp([("win_cmd", {"command": "ver"})], bridge="http://127.0.0.1:1")[0]
        self.assertTrue(r["isError"]); self.assertIn("мост недоступен", r["content"][0]["text"])

    def test_foreign_conda_channels_ask(self):
        import policy
        ask = ["conda create -p x\\.conda -c conda-forge python=3.12", "conda install numpy --channel bioconda",
               "conda config --add channels conda-forge", "conda create -n t -c https://conda.anaconda.org/foo pkg"]
        ok = ["conda create -y -p x\\.conda --override-channels -c https://repo.anaconda.com/pkgs/main python=3.12",
              "conda run -p x\\.conda python -c \"print(1)\"", "python -c \"print(2)\"", "conda list"]
        for c in ask:
            self.assertEqual(policy.classify(c)[0], "ask", c)
        for c in ok:
            self.assertEqual(policy.classify(c)[0], "allow", c)


if __name__ == "__main__":
    unittest.main()
