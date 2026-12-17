"""Ручной режим (правки 05.11, п. 5; 12.11): лестницы нет, модель / «думает» / форма / skills — выбор человека, иначе «по умолчанию»
из настроек. Фальшивый upstream. Запуск: .venv/bin/python -m unittest tests.test_manual -v (из dispatcher/)"""
import json, os, unittest
from concurrent.futures import ThreadPoolExecutor
import time

import httpx

import tests.test_b1 as T1

TOOLS = [{"type": "function", "function": {"name": "bash", "parameters": {"type": "object"}}}]
U = T1.U
DEF = {"model": "omni-q4", "think": False, "agent": "core", "skills": []}


def post(sid, text="привет", model="auto"):
    return httpx.post(f"{U}/a/opencode/{sid}/v1/chat/completions",
                      json={"model": model, "tools": json.loads(json.dumps(TOOLS)), "messages": [{"role": "user", "content": text}]}, timeout=60)


def last_body():
    return httpx.get(f"http://127.0.0.1:{T1.FP}/_last").json()


def fam(model):
    """одинарный и двойной профиль — одни веса (пара ×2 переключается автоматически, когда рядом работает другой агент)"""
    return model[:-2] if model.endswith("x2") else model


def set_defaults(**kw):
    r = httpx.post(U + "/admin/settings", json={"defaults": dict(DEF, **kw)})
    return r


class Manual(unittest.TestCase):
    def test_pinned_pair_waits_for_a_busy_single(self):
        events_url = f"http://127.0.0.1:{T1.FP}/_events"
        before = len(httpx.get(events_url).json())
        pin_url = U + "/admin/pin"
        sessions = ("opencode:x2-open", "claude:x2-claude")
        with ThreadPoolExecutor(max_workers=3) as pool:
            busy = pool.submit(httpx.post, U + "/v1/chat/completions", timeout=15,
                               headers={"x-fake-delay": "3"},
                               json={"model": "omni-q4", "messages": [{"role": "user", "content": "warm single"}]})
            try:
                deadline = time.monotonic() + 2
                while len(httpx.get(events_url).json()) == before and time.monotonic() < deadline:
                    time.sleep(0.05)
                self.assertGreater(len(httpx.get(events_url).json()), before)
                for session in sessions:
                    reply = httpx.post(pin_url, json={"session": session, "model": "omni-q4x2"})
                    self.assertFalse(reply.json()["preloading"])
                body = {"model": "auto", "tools": TOOLS, "messages": [{"role": "user", "content": "use the pinned profile"}]}
                calls = [pool.submit(httpx.post, f"{U}/a/{scope.replace(':', '/')}/v1/chat/completions", json=body, timeout=15)
                         for scope in sessions]
                self.assertEqual([call.result().json()["model"] for call in calls], ["omni-q4x2", "omni-q4x2"])
                self.assertEqual(busy.result().status_code, 200)
                log = httpx.get(U + "/admin/log?n=10").json()
                rows = [row for row in log if row["sid"] in {"x2-open", "x2-claude"}]
                self.assertEqual(len(rows), 2)
                self.assertTrue(all("фиксация в ЦУП" in row["rule"] for row in rows), rows)
                events = [entry[:2] for entry in httpx.get(events_url).json()[before:] if entry[0] in ("start", "end")]
                self.assertEqual(events[:2], [["start", "omni-q4"], ["end", "omni-q4"]])
            finally:
                for session in sessions:
                    httpx.post(pin_url, json={"session": session, "clear": True})

    def test_wrong_scope_field_cannot_change_global_pin(self):
        before = httpx.get(U + "/admin/state").json()["pins"].get("global")
        r = httpx.post(U + "/admin/pin", json={"scope": "opencode:wrong_field", "model": "omni-q6", "think": True})
        self.assertEqual(r.status_code, 400)
        self.assertEqual(httpx.get(U + "/admin/state").json()["pins"].get("global"), before)

    @classmethod
    def setUpClass(cls):
        os.environ["DISPATCHER_POLICY"] = "manual"
        T1.B1.start()
        set_defaults()

    @classmethod
    def tearDownClass(cls):
        set_defaults()
        httpx.post(U + "/admin/settings", json={"pair_x2": True})
        for p in T1.B1.procs:
            p.terminate(); p.wait()
        T1.B1.procs = []
        os.environ["DISPATCHER_POLICY"] = "legacy"            # как в tests/run.sh: остальные модули — на прежней политике

    def test_default_model_without_ladder_or_false_note(self):
        post("m1")
        b = last_body()
        self.assertEqual(fam(b["model"]), "omni-q4")
        self.assertNotIn("kwargs_think", b)
        self.assertNotIn("Предыдущая попытка", json.dumps(b, ensure_ascii=False))       # выбор человека — не «неудача» (был баг: заметка шла всем с фиксацией)
        self.assertNotIn("escalate", [t["function"]["name"] for t in b["tools"]])        # самоотчёта нет
        self.assertFalse((b.get("chat_template_kwargs") or {}).get("enable_thinking"))

    def test_change_defaults_to_gen_thinking(self):
        self.assertEqual(set_defaults(model="gen", think=True).status_code, 200)
        try:
            post("m2")
            b = last_body()
            self.assertEqual(fam(b["model"]), "gen")
            self.assertTrue(b["chat_template_kwargs"]["enable_thinking"])
        finally:
            set_defaults()

    def test_inkling_always_uses_reasoning(self):
        for enabled in (False, True):
            with self.subTest(enabled=enabled):
                sid = f"inkling-effort-{enabled}"
                url = U + "/admin/pin"
                pin = {"session": f"opencode:{sid}", "model": "inkling-mini", "think": enabled}
                self.assertEqual(httpx.post(url, json=pin).status_code, 200)
                try:
                    events_url = f"http://127.0.0.1:{T1.FP}/_events"
                    before = len(httpx.get(events_url).json())
                    response = post(sid)
                    self.assertEqual(response.status_code, 200, response.text)
                    events = httpx.get(events_url).json()[before:]
                    self.assertIn("start", [event[0] for event in events])
                    self.assertNotIn("triage", [event[0] for event in events])
                    body = last_body()
                    self.assertEqual(body["model"], "inkling-mini")
                    self.assertTrue(body["chat_template_kwargs"]["enable_thinking"])
                    self.assertEqual(body["chat_template_kwargs"]["reasoning_effort"], "medium")
                finally:
                    httpx.post(url, json={"session": pin["session"], "clear": True})

    def test_auto_chat_uses_the_checkbox_and_reports_the_global_model(self):
        url = f"{U}/a/cup/test-default-chat/v1/chat/completions"
        body = {"model": "auto", "messages": [{"role": "user", "content": "проверка чата"}],
                "chat_template_kwargs": {"enable_thinking": True}}
        r = httpx.post(url, json=body)
        self.assertEqual(r.status_code, 200, r.text)
        self.assertTrue(last_body()["chat_template_kwargs"]["enable_thinking"])
        try:
            self.assertEqual(httpx.post(U + "/admin/pin", json={"session": "global", "model": "inkling-mini"}).status_code, 200)
            settings = httpx.get(U + "/admin/settings").json()
            self.assertEqual(settings["defaults"]["model"], "omni-q4")
            self.assertEqual(settings["chat_model"], "inkling-mini")
            body["chat_template_kwargs"]["enable_thinking"] = False
            r = httpx.post(url, json=body)
            self.assertEqual(r.status_code, 200, r.text)
            forwarded = last_body()
            self.assertEqual(forwarded["model"], "inkling-mini")
            self.assertTrue(forwarded["chat_template_kwargs"]["enable_thinking"])
        finally:
            httpx.post(U + "/admin/pin", json={"session": "global", "clear": True})

    def test_retired_models_are_absent_and_old_ids_resume_on_q4(self):
        models = httpx.get(U + "/v1/models").json()["data"]
        self.assertFalse({"omni-q6", "omni-q6x2"} & {entry["id"] for entry in models})
        for old, new in (("omni-q6", "omni-q4"), ("omni-q6x2", "omni-q4x2")):
            response = httpx.post(U + "/v1/chat/completions",
                                  json={"model": old, "messages": [{"role": "user", "content": "continue"}]})
            self.assertEqual(response.status_code, 200, response.text)
            self.assertEqual(last_body()["model"], new)
            try:
                result = httpx.post(U + "/admin/pin", json={"session": "opencode:retired", "model": old})
                self.assertEqual(result.status_code, 200, result.text)
                self.assertEqual(result.json()["pin"]["model"], new)
            finally:
                httpx.post(U + "/admin/pin", json={"session": "opencode:retired", "clear": True})

    def test_auto_uses_q4_beyond_the_old_input_limit(self):
        body = {"model": "auto", "messages": [{"role": "user", "content": "inventory entry\n" * 36_000}]}
        url = U + "/a/opencode/long-window/v1/chat/completions"
        ready = httpx.post(url, json=body)
        self.assertEqual(ready.status_code, 200, ready.text[:500])
        self.assertEqual(last_body()["model"], "omni-q4")
        body["messages"][0]["content"] = "inventory entry\n" * 54_000
        overflow = httpx.post(url, json=body)
        self.assertEqual(overflow.status_code, 400, overflow.text[:500])
        self.assertEqual(overflow.json()["error"]["code"], "context_length_exceeded")

    def test_session_choice_beats_default(self):
        self.assertEqual(set_defaults(model="gen").status_code, 200)
        try:
            self.assertEqual(httpx.post(U + "/admin/pin", json={"session": "opencode:m3", "model": "omni-q4", "think": True}).status_code, 200)
            post("m3")
            b = last_body()
            self.assertEqual(fam(b["model"]), "omni-q4"); self.assertTrue(b["chat_template_kwargs"]["enable_thinking"])
            post("m3b")                                           # другая сессия — по умолчанию
            self.assertEqual(fam(last_body()["model"]), "gen")
        finally:
            httpx.post(U + "/admin/pin", json={"session": "opencode:m3", "clear": True})
            set_defaults()

    def test_skill_text_goes_into_the_prompt(self):
        cat = httpx.get(U + "/admin/skills").json()["skills"]
        pdf = next(s for s in cat if s["id"].endswith("/pdf"))
        self.assertGreater(pdf["tokens"], 100)
        self.assertEqual(set_defaults(skills=["no/such/skill"]).status_code, 400)           # несуществующий skill не принимается
        self.assertEqual(set_defaults(skills=[pdf["id"]]).status_code, 200)
        try:
            post("m4")
            sysmsg = json.dumps(last_body()["messages"][0], ensure_ascii=False)
            self.assertIn("## Skill:", sysmsg)
        finally:
            set_defaults()
        post("m5")
        self.assertNotIn("## Skill:", json.dumps(last_body()["messages"], ensure_ascii=False))     # выключены — в промпте их нет

    def test_bad_choices_are_rejected(self):
        self.assertEqual(set_defaults(model="no-such-model").status_code, 400)
        self.assertEqual(set_defaults(agent="turbo").status_code, 400)
        self.assertEqual(httpx.post(U + "/admin/settings", json={"defaults": {"model": "free-qwen"}}).status_code, 400)   # модели без цензуры — не агентам

    def test_pair_switch_is_stored(self):
        self.assertFalse(httpx.post(U + "/admin/settings", json={"pair_x2": False}).json()["pair_x2"])
        self.assertTrue(httpx.get(U + "/admin/settings").json()["pair_x2"] is False)
        httpx.post(U + "/admin/settings", json={"pair_x2": True})

    def test_catalog_has_prices(self):
        cat = httpx.get(U + "/admin/skills").json()
        self.assertTrue(len(cat["skills"]) > 20)
        self.assertTrue(all(s["tokens"] > 0 and s["id"] and s["group"] for s in cat["skills"]))

    def test_launcher_delegates_agent_shape_and_auto_mode_is_retired(self):
        state = httpx.get(U + "/admin/state").json()
        self.assertTrue(state["shapes_agents"])
        settings = httpx.get(U + "/admin/settings").json()
        self.assertTrue(settings["manual_selection"])
        self.assertEqual(settings["mode"], "manual")
        self.assertEqual(httpx.post(U + "/admin/settings", json={"mode": "auto"}).status_code, 400)
        self.assertEqual(httpx.post(U + "/admin/rung", json={"session": "unused", "rung": 2}).status_code, 410)

    def test_choice_changes_on_next_human_turn(self):
        sid = "stable-choice"
        post(sid, "implement the first task")
        self.assertEqual(fam(last_body()["model"]), "omni-q4")
        try:
            r = httpx.post(U + "/admin/pin", json={"session": f"opencode:{sid}", "model": "gen", "think": True})
            self.assertEqual(r.status_code, 200)
            post(sid, "implement the first task")
            self.assertEqual(fam(last_body()["model"]), "omni-q4")
            post(sid, "now implement the second task")
            self.assertEqual(fam(last_body()["model"]), "gen")
            self.assertTrue(last_body()["chat_template_kwargs"]["enable_thinking"])
        finally:
            httpx.post(U + "/admin/pin", json={"session": f"opencode:{sid}", "clear": True})

    def test_closed_step_rating_is_statistics_only(self):
        sid = "closed-rating"
        post(sid, "first task")
        old = httpx.get(U + "/admin/steps", params={"addr": f"opencode:{sid}"}).json()[0]
        post(sid, "second task")
        r = httpx.post(U + "/admin/step/rate", json={"step_id": old["id"], "score": 1, "complexity": 8})
        self.assertEqual(r.status_code, 200, r.text)
        rows = httpx.get(U + "/admin/steps", params={"addr": f"opencode:{sid}"}).json()
        saved = next(x for x in rows if x["id"] == old["id"])
        self.assertFalse(saved["open"])
        self.assertEqual((saved["user_score"], saved["user_complexity"]), (1, 8))
        post(sid, "third task")
        self.assertEqual(fam(last_body()["model"]), "omni-q4")
        self.assertFalse(last_body()["chat_template_kwargs"]["enable_thinking"])

    def test_rating_keeps_single_turn_choice_temporary(self):
        sid = "once-rating"
        httpx.post(U + "/admin/pin", json={"session": f"opencode:{sid}", "model": "gen", "once": True})
        try:
            post(sid, "first task")
            self.assertEqual(fam(last_body()["model"]), "gen")
            step = httpx.get(U + "/admin/steps", params={"addr": f"opencode:{sid}"}).json()[0]
            r = httpx.post(U + "/admin/step/rate", json={"step_id": step["id"], "score": 1})
            self.assertEqual(r.status_code, 200, r.text)
            post(sid, "second task")
            self.assertEqual(fam(last_body()["model"]), "omni-q4")
        finally:
            httpx.post(U + "/admin/pin", json={"session": f"opencode:{sid}", "clear": True})


if __name__ == "__main__":
    unittest.main()
