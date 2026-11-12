"""Тесты моста (фальшивый исполнитель, ничего в Windows не запускается). Запуск: ../dispatcher/.venv/bin/python -m unittest test_bridge -v"""
import json, os, subprocess, sys, tempfile, threading, time, unittest

import httpx

H = os.path.dirname(os.path.abspath(__file__))
PY = os.path.join(H, "..", "dispatcher", ".venv", "bin", "python")
P = 17010
U = f"http://127.0.0.1:{P}"


class Bridge(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp()
        cls.settings = os.path.join(cls.tmp, "settings.json")
        json.dump({"perms": "normal"}, open(cls.settings, "w"))
        cls.env = dict(os.environ, BRIDGE_FAKE_EXEC="1", BRIDGE_PORT=str(P), BRIDGE_DB=os.path.join(cls.tmp, "b.db"), BRIDGE_SETTINGS=cls.settings)
        cls.start()

    @classmethod
    def start(cls):
        cls.p = subprocess.Popen([PY, os.path.join(H, "server.py")], env=cls.env)
        for _ in range(100):
            try:
                httpx.get(U + "/pending", timeout=1); break
            except Exception:
                time.sleep(0.1)

    def test_jobs_survive_bridge_restart(self):
        """07.10: реестр задач переживает перезапуск моста (иначе агент терял свой сервер: «нет задачи», процесс — сирота)"""
        r = self.req("job_start", "serve.bat"); self.decide_soon("allow")
        job = httpx.get(U + f"/wait/{r['id']}?timeout=10", timeout=20).json()["job"]
        self.p.terminate(); self.p.wait(); self.start()
        self.assertTrue(httpx.get(U + f"/job/{job}").json()["running"])

    @classmethod
    def tearDownClass(cls):
        cls.p.terminate(); cls.p.wait()

    def req(self, kind, command, session="s1"):
        return httpx.post(U + "/request", json={"kind": kind, "command": command, "cwd": self.tmp, "agent": "opencode", "session": session}).json()

    def decide_soon(self, d, delay=0.3):
        def f():
            time.sleep(delay)
            for it in httpx.get(U + "/pending").json():
                httpx.post(U + f"/decide/{it['id']}", json={"decision": d})
        threading.Thread(target=f).start()

    def test_allow(self):
        r = self.req("win_cmd", "dir C:\\"); self.decide_soon("allow")
        w = httpx.get(U + f"/wait/{r['id']}?timeout=10", timeout=20).json()
        self.assertEqual((w["state"], w["code"]), ("done", 0)); self.assertIn("dir C:", w["output"])

    def test_deny(self):
        r = self.req("win_cmd", "del /q *"); self.decide_soon("deny")
        w = httpx.get(U + f"/wait/{r['id']}?timeout=10", timeout=20).json()
        self.assertEqual(w["state"], "denied")

    def test_deny_with_reason(self):
        """07.10: причина отказа доходит до агента"""
        r = self.req("win_cmd", "copy a a /y")
        threading.Thread(target=lambda: (time.sleep(0.3), [httpx.post(U + f"/decide/{it['id']}", json={"decision": "deny", "note": "это тот же файл"})
                                                            for it in httpx.get(U + "/pending").json()])).start()
        w = httpx.get(U + f"/wait/{r['id']}?timeout=10", timeout=20).json()
        self.assertEqual(w["state"], "denied"); self.assertIn("это тот же файл", w["output"])

    def test_timeout_is_refusal(self):
        r = self.req("win_cmd", "echo nobody")
        w = httpx.get(U + f"/wait/{r['id']}?timeout=0.5", timeout=10).json()
        self.assertEqual((w["state"], w["decision"]), ("denied", "timeout"))

    def test_allow_session(self):
        r = self.req("win_cmd", "echo 1", session="ss"); self.decide_soon("allow_session")
        httpx.get(U + f"/wait/{r['id']}?timeout=10", timeout=20)
        r2 = self.req("win_cmd", "echo 2", session="ss")
        self.assertEqual(r2["state"], "running")               # вторая — без человека (с 12.11 ответ мгновенный: исполнение фоном)
        self.assertEqual(httpx.get(U + f"/wait/{r2['id']}?timeout=10", timeout=20).json()["state"], "done")
        r3 = self.req("win_cmd", "echo 3", session="other")
        self.assertEqual(r3["state"], "pending")               # другая сессия — снова спрашивать
        self.decide_soon("deny", 0.1); httpx.get(U + f"/wait/{r3['id']}?timeout=10", timeout=20)

    def test_job_lifecycle(self):
        r = self.req("job_start", "run_sim.bat"); self.decide_soon("allow")
        w = httpx.get(U + f"/wait/{r['id']}?timeout=10", timeout=20).json()
        job = w["job"]
        s = httpx.get(U + f"/job/{job}").json(); self.assertTrue(s["running"]); self.assertIn("run_sim.bat", s["log_tail"])
        r = self.req("job_stop", job); self.decide_soon("allow")
        httpx.get(U + f"/wait/{r['id']}?timeout=10", timeout=20)
        self.assertFalse(httpx.get(U + f"/job/{job}").json()["running"])

    def test_full_bypass(self):
        """07.10: bypass = полный доступ — всё сразу, даже то, что правила запретили бы (решение в журнале)"""
        json.dump({"perms": "bypass", "v": 2}, open(self.settings, "w"))
        try:
            for c in ("reg add HKCU\\Software\\X /v a /d 1", "del /q old.txt", "dir"):
                r = self.req("win_cmd", c, session="fb")
                self.assertEqual(httpx.get(U + f"/wait/{r['id']}?timeout=10", timeout=20).json()["state"], "done", c)
            self.assertIn("полный доступ", httpx.get(U + "/history?n=1").json()[0]["decided_by"])
        finally:
            json.dump({"perms": "normal"}, open(self.settings, "w"))

    def test_light_control(self):
        json.dump({"perms": "light", "v": 2}, open(self.settings, "w"))
        try:
            r = self.req("win_cmd", "where python", session="bp")
            self.assertEqual(r["state"], "running")                                  # обычное — без человека, исполнение фоном
            self.assertEqual(httpx.get(U + f"/wait/{r['id']}?timeout=10", timeout=20).json()["state"], "done")
            r = self.req("win_cmd", "reg add HKCU\\Software\\X /v a /d 1", session="bp")
            w = httpx.get(U + f"/wait/{r['id']}?timeout=5", timeout=10).json()
            self.assertEqual(w["state"], "denied"); self.assertIn("реестр", w["output"])  # реестр — отказ сразу
            r = self.req("win_cmd", "del /q old.txt", session="bp")
            self.assertEqual(r["state"], "pending")                                  # удаление — ждёт человека
            p = [x for x in httpx.get(U + "/pending").json() if x["id"] == r["id"]][0]
            self.assertEqual((p["risk"], p["risk_why"]), ("ask", "удаление"))
            self.decide_soon("deny", 0.1); httpx.get(U + f"/wait/{r['id']}?timeout=10", timeout=20)
        finally:
            json.dump({"perms": "normal"}, open(self.settings, "w"))
        r = self.req("win_cmd", "where python", session="bp")
        self.assertEqual(r["state"], "pending")                                      # обычный режим — снова спрашивает
        self.decide_soon("deny", 0.1); httpx.get(U + f"/wait/{r['id']}?timeout=10", timeout=20)

    def test_policy_table(self):
        import policy
        cases = {"dir": "allow", "python build.py": "allow", "git status": "allow", "echo hi > out.txt": "allow",
                 "reg query HKCU\\Environment": "allow","reg delete HKLM\\X": "deny", "Set-ItemProperty -Path HKCU:\\X": "deny",
                 "copy a.dll C:\\Windows\\System32\\": "deny", "sc stop WinDefend": "deny", "netsh advfirewall set allprofiles state off": "deny",
                 "Set-MpPreference -DisableRealtimeMonitoring $true": "deny", "powershell -enc SQBFAFgAIAAoAE4AZQB3AC0ATwBi": "deny",
                 "shutdown /r /t 0": "deny", "wsl --shutdown": "deny", "Clear-RecycleBin -Force": "deny",
                 "del /q *.tmp": "ask", "Remove-Item -Recurse build": "ask", "robocopy a b /MIR": "ask", "winget install x": "ask",
                 "taskkill /im Ableton.exe": "ask", "git push": "ask", "echo x > D:\\other\\f.txt": "ask"}
        got = {c: policy.classify(c, "win_cmd", "E:\\Documents\\Agents\\p")[0] for c in cases}
        self.assertEqual(got, cases)

    def test_history_logged(self):
        h = httpx.get(U + "/history").json()
        self.assertTrue(len(h) >= 1)

    def test_mcp_stdio(self):
        env = dict(os.environ, FUJION_BRIDGE=U, FUJION_AGENT="claude", FUJION_SESSION="mcp1", FUJION_BRIDGE_WAIT="10")
        p = subprocess.Popen([sys.executable, os.path.join(H, "mcp_bridge.py")], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, env=env)
        send = lambda o: (p.stdin.write(json.dumps(o) + "\n"), p.stdin.flush())
        send({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-06-18"}})
        self.assertEqual(json.loads(p.stdout.readline())["result"]["serverInfo"]["name"], "fujion-bridge")
        send({"jsonrpc": "2.0", "method": "notifications/initialized"})
        send({"jsonrpc": "2.0", "id": 2, "method": "tools/list"})
        self.assertEqual([t["name"] for t in json.loads(p.stdout.readline())["result"]["tools"]], ["win_cmd", "job_start", "wait_decision", "job_status", "job_stop"])
        self.assertIn("claude:mcp1", httpx.get(U + "/hello").json())        # 07.10: отметка «мост подключён» для ЦУП
        self.decide_soon("allow", 0.5)
        send({"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {"name": "win_cmd", "arguments": {"command": "ver"}}})
        res = json.loads(p.stdout.readline())["result"]
        self.assertFalse(res["isError"]); self.assertIn("ver", res["content"][0]["text"])
        p.stdin.close(); p.wait()

    def test_old_bypass_setting_means_light(self):
        """settings.json без v=2 с perms=bypass — это старый «bypass» = нынешний лайт-контроль (реестр — отказ)"""
        json.dump({"perms": "bypass"}, open(self.settings, "w"))
        try:
            r = self.req("win_cmd", "reg add HKCU\\Software\\X /v a /d 1", session="ob")
            w = httpx.get(U + f"/wait/{r['id']}?timeout=5", timeout=10).json()
            self.assertEqual(w["state"], "denied")
        finally:
            json.dump({"perms": "normal"}, open(self.settings, "w"))

    def test_mcp_waiting_does_not_look_like_failure(self):
        """07.10: человек думает дольше одного вызова — агенту «ждёт решения» (не ошибка), потом wait_decision отдаёт результат"""
        env = dict(os.environ, FUJION_BRIDGE=U, FUJION_AGENT="opencode", FUJION_SESSION="mcp2", FUJION_BRIDGE_STEP="1")
        p = subprocess.Popen([sys.executable, os.path.join(H, "mcp_bridge.py")], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, env=env)
        send = lambda o: (p.stdin.write(json.dumps(o, ensure_ascii=False) + "\n"), p.stdin.flush())
        send({"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "win_cmd", "arguments": {"command": "echo later"}}})
        res = json.loads(p.stdout.readline())["result"]
        self.assertFalse(res["isError"]); self.assertIn("ЖДЁТ", res["content"][0]["text"])
        rid = res["content"][0]["text"].split('request_id="')[1].split('"')[0]
        self.decide_soon("allow", 0.2)
        send({"jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": {"name": "wait_decision", "arguments": {"request_id": rid}}})
        res = json.loads(p.stdout.readline())["result"]
        self.assertFalse(res["isError"]); self.assertIn("echo later", res["content"][0]["text"])
        p.stdin.close(); p.wait()


if __name__ == "__main__":
    unittest.main()
