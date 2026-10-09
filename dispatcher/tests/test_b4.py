"""Тесты B4 (страховка): авария сторожа, приоритет Windows, «влезет ли», очередь. Фальшивый upstream, подмена памяти.
Запуск: .venv/bin/python -m unittest tests.test_b4 -v (из папки dispatcher)."""
import os, tempfile, threading, time, unittest

import httpx

import tests.test_b1 as T1
FP, U = T1.FP, T1.U


class B4(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        T1.B1.relief = tempfile.mktemp(suffix=".flag")
        T1.B1.start()

    @classmethod
    def tearDownClass(cls):
        for p in T1.B1.procs:
            p.terminate(); p.wait()
        T1.B1.procs = []
        if os.path.exists(T1.B1.relief):
            os.unlink(T1.B1.relief)

    def setUp(self):
        self.mem(win_free_gb=16, vram_used_mib=500)
        httpx.get(f"http://127.0.0.1:{FP}/unload")

    def mem(self, **m):
        return httpx.post(U + "/admin/_fake_mem", json=m).json()

    def ask(self, model="omni-q6", delay=0, out=None):
        r = httpx.post(U + "/a/opencode/q/v1/chat/completions", json={"model": model, "messages": [{"role": "user", "content": f"x{time.time()}"}]},
                       headers={"x-fake-delay": str(delay)}, timeout=60)
        if out is not None:
            out.append(r)
        return r

    def content(self, r):
        return r.json()["choices"][0]["message"]["content"]

    def test_relief_fresh_stops(self):
        open(T1.B1.relief, "w").close()
        try:
            r = self.ask()
            self.assertIn("аварийная разгрузка", self.content(r))
            os.utime(T1.B1.relief, (time.time() - 400, time.time() - 400))     # старый флаг — игнор
            self.assertEqual(self.content(self.ask()), "ok")
        finally:
            os.unlink(T1.B1.relief)

    def test_yield_to_windows(self):
        httpx.post(U + "/a/opencode/q/v1/chat/completions", json={"model": "omni-q6", "messages": [{"role": "user", "content": "load"}]}, timeout=30)
        # пороги 01.10: уступать < 2 ГБ, вернуться ≥ 3 ГБ (было 4/6 — мёртвая петля при полной WSL)
        self.assertFalse(self.mem(win_free_gb=4.5, vram_used_mib=500)["yielding"])  # полная WSL, у Windows ~4.5 — норма
        st = self.mem(win_free_gb=1.5, vram_used_mib=11200)
        self.assertTrue(st["yielding"])
        ev = httpx.get(f"http://127.0.0.1:{FP}/_events").json()
        self.assertEqual(ev[-1][0], "unload")                                # модель выгружена
        self.assertIn("уступил Windows", self.content(self.ask()))
        # 08.10: служебный запрос (название сессии hermes, сжатие истории) — ошибкой 503, а не текстом «СТОП…» вместо ответа модели
        r = httpx.post(U + "/a/hermes/qh/v1/chat/completions", timeout=30, json={"model": "auto", "max_tokens": 64, "messages": [
            {"role": "system", "content": "You name chat sessions. Given the user's opening message, write a title"}, {"role": "user", "content": "x"}]})
        self.assertEqual(r.status_code, 503); self.assertIn("уступил Windows", r.json()["error"]["message"])
        self.assertTrue(self.mem(win_free_gb=2.5, vram_used_mib=500)["yielding"])   # гистерезис: 2.5 < 3 — ещё уступаем
        self.assertFalse(self.mem(win_free_gb=3.5, vram_used_mib=500)["yielding"])
        self.assertEqual(self.content(self.ask()), "ok")

    def test_yield_during_answer_unloads_after_it(self):
        """08.10: памяти мало посреди ответа агента — не рвём ответ, но выгружаем сразу после него (раньше не выгружали вовсе)"""
        self.mem(win_free_gb=8, vram_used_mib=500)
        th = threading.Thread(target=lambda: httpx.post(U + "/a/opencode/q2/v1/chat/completions", headers={"x-fake-delay": "2"}, timeout=30,
                                                        json={"model": "omni-q6", "messages": [{"role": "user", "content": "долгий ответ"}]}))
        th.start(); time.sleep(0.7)
        n0 = len(httpx.get(f"http://127.0.0.1:{FP}/_events").json())
        self.assertTrue(self.mem(win_free_gb=1.5, vram_used_mib=11200)["yielding"])
        self.assertNotIn("unload", [e[0] for e in httpx.get(f"http://127.0.0.1:{FP}/_events").json()[n0:]])   # посреди ответа — нет
        th.join(10)
        self.mem(win_free_gb=1.5, vram_used_mib=11200)                                                         # следующий опрос
        self.assertIn("unload", [e[0] for e in httpx.get(f"http://127.0.0.1:{FP}/_events").json()[n0:]])      # ответ кончился — выгружена
        self.mem(win_free_gb=8, vram_used_mib=500)

    def test_critical_shortage_unloads_mid_answer_and_queue_gets_stop(self):
        """08.10 (живой прогон): у Windows 0.5 ГБ, gen читает экспертов с диска и ответ не кончается — ждать нельзя: выгрузка посреди
        ответа. А запрос, ждавший очередь, после этого к модели не идёт (раньше — шёл и грузил модель обратно)"""
        ev = lambda: [(e[0], e[1]) for e in httpx.get(f"http://127.0.0.1:{FP}/_events").json()]
        self.mem(win_free_gb=8, vram_used_mib=500)
        res = {}
        t1 = threading.Thread(target=lambda: res.update(a=httpx.post(U + "/a/opencode/c1/v1/chat/completions", headers={"x-fake-delay": "4"}, timeout=30,
                                                                    json={"model": "omni-q6", "messages": [{"role": "user", "content": "долгий"}]})))
        t1.start(); time.sleep(0.7)
        t2 = threading.Thread(target=lambda: res.update(b=httpx.post(U + "/a/kimi/c2/v1/chat/completions", timeout=30,
                                                                    json={"model": "omni-q4", "messages": [{"role": "user", "content": "в очереди"}]})))
        t2.start(); time.sleep(0.5)                                     # ждёт очередь: занята omni-q6
        n0 = len(ev())
        self.assertTrue(self.mem(win_free_gb=0.6, vram_used_mib=11200, crit_s=0)["yielding"])     # первый опрос: отсчёт пошёл
        self.mem(win_free_gb=0.6, vram_used_mib=11200, crit_s=0)                                   # второй: критично — не ждём
        self.assertIn("unload", [k for k, _ in ev()[n0:]])                                         # выгружена посреди ответа
        t1.join(15); t2.join(15)
        self.assertNotIn(("start", "omni-q4"), ev()[n0:])                                          # ждавший к модели не пошёл
        self.assertIn("уступил Windows", res["b"].json()["choices"][0]["message"]["content"])
        self.mem(win_free_gb=8, vram_used_mib=500, crit_s=45)

    def test_forced_unload_mid_stream_is_an_error_not_silence(self):
        """09.10 (живой тест gen): выгрузка посреди потока — раньше поток просто кончался (обрывок = «готовый ответ»), а запрос, ждавший
        в очереди llama-server, получал пустую 502. Теперь: обрывок -> ошибка, ждавший -> «уступил Windows»; таймер «критично мало»
        не обнуляется одним замером чуть выше 1 ГБ"""
        httpx.get(f"http://127.0.0.1:{FP}/_drip", params={"model": "omni-q6", "sec": 0.3, "n": 30})
        try:
            self.mem(win_free_gb=8, vram_used_mib=500)
            res = {}

            def stream():
                with httpx.stream("POST", U + "/a/opencode/d1/v1/chat/completions", timeout=30,
                                  json={"model": "omni-q6", "stream": True, "messages": [{"role": "user", "content": "длинный рассказ"}]}) as r:
                    res["a"] = b"".join(r.iter_raw()).decode()
            t1 = threading.Thread(target=stream); t1.start(); time.sleep(1.5)
            t2 = threading.Thread(target=lambda: res.update(b=httpx.post(U + "/a/kimi/d2/v1/chat/completions", headers={"x-fake-delay": "6"},
                                  timeout=30, json={"model": "omni-q6", "messages": [{"role": "user", "content": "в очереди"}]})))
            t2.start(); time.sleep(0.5)
            self.assertTrue(self.mem(win_free_gb=0.6, vram_used_mib=11200, crit_s=0.5)["yielding"])   # отсчёт пошёл
            self.mem(win_free_gb=1.3, vram_used_mib=11200, crit_s=0.5)                                # чуть выше 1 ГБ — отсчёт НЕ обнуляется
            time.sleep(0.6)
            self.mem(win_free_gb=0.9, vram_used_mib=11200, crit_s=0.5)                                # 0.5 с прошло — выгрузка
            t1.join(15); t2.join(15)
            self.assertIn("слово0", res["a"]); self.assertNotIn("[DONE]", res["a"])
            self.assertIn("ответ оборван", res["a"])
            self.assertIn("уступил Windows", res["b"].json()["choices"][0]["message"]["content"])
        finally:
            httpx.get(f"http://127.0.0.1:{FP}/_drip", params={"model": "omni-q6", "sec": 0})
            self.mem(win_free_gb=8, vram_used_mib=500, crit_s=45)

    def test_monster_consult_owns_the_system(self):
        """08.10 (решение Алексея): пока идёт консультация монстра, система — его: даже критичная нехватка у Windows не выгружает его;
        выгрузка (если всё ещё мало) — после конца консультации"""
        ev = lambda: [e[0] for e in httpx.get(f"http://127.0.0.1:{FP}/_events").json()]
        d = tempfile.mkdtemp(); open(os.path.join(d, "a.py"), "w").write("x = 1\n")
        httpx.get(f"http://127.0.0.1:{FP}/_slow", params={"model": "monster", "sec": 2})
        try:
            self.mem(win_free_gb=8, vram_used_mib=500)
            cid = httpx.post(U + "/admin/consult", json={"project": d, "question": "вопрос"}).json()["id"]
            th = threading.Thread(target=lambda: httpx.post(U + "/admin/consult/run", json={"id": cid, "wait": True}, timeout=60))
            th.start(); time.sleep(1.0)
            n0 = len(ev())
            self.assertTrue(self.mem(win_free_gb=0.5, vram_used_mib=11200, crit_s=0)["yielding"])
            self.mem(win_free_gb=0.5, vram_used_mib=11200, crit_s=0)
            self.assertNotIn("unload", ev()[n0:])                                     # монстр работает — не трогаем
            th.join(30)
            self.assertEqual(httpx.get(f"{U}/admin/consult/{cid}").json()["status"], "done")
            self.mem(win_free_gb=0.5, vram_used_mib=11200, crit_s=0)                  # консультация кончилась
            self.assertIn("unload", ev()[n0:])
            # окончательное удушье (< 0.3 ГБ дольше 3 мин) — гасим и монстра, консультация не теряется: обратно в очередь
            self.mem(win_free_gb=8, vram_used_mib=500)
            cid2 = httpx.post(U + "/admin/consult", json={"project": d, "question": "второй"}).json()["id"]
            th = threading.Thread(target=lambda: httpx.post(U + "/admin/consult/run", json={"id": cid2, "wait": True}, timeout=60))
            th.start(); time.sleep(1.0)
            n1 = len(ev())
            self.mem(win_free_gb=0.2, vram_used_mib=11200, extreme_s=0)
            self.mem(win_free_gb=0.2, vram_used_mib=11200, extreme_s=0)
            th.join(30)
            c = httpx.get(f"{U}/admin/consult/{cid2}").json()
            self.assertEqual(c["status"], "queued"); self.assertIn("задыхается", c["note"])
            self.assertIn("unload", ev()[n1:])
            httpx.post(U + "/admin/consult/cancel", json={"id": cid2})
            time.sleep(2.5)                     # оборванный запрос к фальшивому монстру догорает — его «end» не должен попасть в чужой тест
        finally:
            httpx.get(f"http://127.0.0.1:{FP}/_slow", params={"model": "monster", "sec": 0})
            self.mem(win_free_gb=8, vram_used_mib=500, crit_s=45, extreme_s=180)

    def test_fits_fallback_and_refuse(self):
        self.mem(win_free_gb=16, vram_used_mib=1700)                        # чужие 1.7 ГБ: q6 (10700) нет, q4 (10450) да
        self.ask("omni-q6")
        self.assertEqual(httpx.get(f"http://127.0.0.1:{FP}/_last").json()["model"], "omni-q4")
        httpx.get(f"http://127.0.0.1:{FP}/unload")
        self.mem(win_free_gb=16, vram_used_mib=3000)                        # чужие 3 ГБ: не влезает ничего
        self.assertIn("не влезает", self.content(self.ask("omni-q6")))

    def test_queue_other_model_waits(self):
        out = []
        a = threading.Thread(target=self.ask, args=("omni-q6", 2.0, out)); a.start()
        time.sleep(0.4)
        b = threading.Thread(target=self.ask, args=("omni-q4", 0, out)); b.start()
        a.join(); b.join()
        ev = [e for e in httpx.get(f"http://127.0.0.1:{FP}/_events").json() if e[0] in ("start", "end")][-4:]
        order = [(e[0], e[1]) for e in ev]
        self.assertEqual(order, [("start", "omni-q6"), ("end", "omni-q6"), ("start", "omni-q4"), ("end", "omni-q4")])

    def test_vram_check_waits_for_model_swap_09_10(self):
        """09.10 (живой прогон kimi + claude): в момент смены omni-q4 → omni-q4x2 выгружаемая модель («stopping») ещё держит VRAM — её
        считали ЧУЖОЙ, и агент получал «не влезает в видеопамять, держит Windows». Теперь проверка ждёт конца смены и меряет заново"""
        self.mem(win_free_gb=16, vram_used_mib=10700)                       # наша omni-q4 ещё в памяти, а llama-swap её выгружает
        httpx.get(f"http://127.0.0.1:{FP}/_transient", params={"model": "omni-q4", "state": "stopping", "sec": 2})
        threading.Timer(1.5, lambda: self.mem(win_free_gb=16, vram_used_mib=500)).start()   # выгрузилась — VRAM освободилась
        r = self.ask("omni-q4x2")
        self.assertEqual(self.content(r), "ok", r.text)
        # а настоящая чужая VRAM (игра) — по-прежнему отказ, без ожидания смены
        self.mem(win_free_gb=16, vram_used_mib=4000)
        httpx.get(f"http://127.0.0.1:{FP}/unload")
        self.assertIn("не влезает", self.content(self.ask("omni-q4x2")))
        self.mem(win_free_gb=16, vram_used_mib=500)

    def test_same_model_parallel(self):
        out = []
        ts = [threading.Thread(target=self.ask, args=("omni-q6x2", 1.0, out)) for _ in range(2)]
        t0 = time.time(); [t.start() for t in ts]; [t.join() for t in ts]
        self.assertLess(time.time() - t0, 1.9)                               # два запроса к одной модели — не ждут друг друга


if __name__ == "__main__":
    unittest.main()
