"""Политики флагами и проверка «готово» (01.10). Проверка видит только переписку; лестница full/model_only/effort_only; passive."""
import json, os, tempfile, unittest

import httpx, yaml

import tests.test_b1 as T1
import done_check as DC
import escalation as E

D = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TOOLS = [{"type": "function", "function": {"name": "bash", "parameters": {"type": "object"}}}]


def call(i, name, args):
    return {"role": "assistant", "content": "", "tool_calls": [{"id": f"c{i}", "type": "function", "function": {"name": name, "arguments": json.dumps(args)}}]}


def res(i, text):
    return {"role": "tool", "tool_call_id": f"c{i}", "content": text}


TASK = {"role": "user", "content": "Почини функцию и проверь."}
EDIT = [call(1, "write", {"path": "a.py", "content": "x=1"}), res(1, "Wrote a.py")]
RED = [call(2, "bash", {"command": "python3 -m unittest"}), res(2, "F\nFAIL: test_x\nAssertionError\nRan 1 test\nFAILED (failures=1)")]
GREEN = [call(3, "bash", {"command": "python3 -m unittest -v"}), res(3, "test_x ... ok\nRan 1 test in 0.01s\n\nOK")]


class Verdict(unittest.TestCase):
    def test_states(self):
        self.assertEqual(DC.verdict({"messages": [TASK]})[0], "no_edits")
        self.assertEqual(DC.verdict({"messages": [TASK] + EDIT})[0], "no_tests")
        self.assertEqual(DC.verdict({"messages": [TASK] + GREEN + EDIT})[0], "no_tests_after_edit")
        self.assertEqual(DC.verdict({"messages": [TASK] + EDIT + RED})[0], "red")
        self.assertEqual(DC.verdict({"messages": [TASK] + EDIT + GREEN})[0], "green")

    def test_anthropic_format(self):
        msgs = [{"role": "user", "content": "task"},
                {"role": "assistant", "content": [{"type": "tool_use", "id": "t1", "name": "Edit", "input": {"file_path": "a.py"}}]},
                {"role": "user", "content": [{"type": "tool_result", "tool_use_id": "t1", "content": "ok"}]},
                {"role": "assistant", "content": [{"type": "tool_use", "id": "t2", "name": "Bash", "input": {"command": "pytest -q"}}]},
                {"role": "user", "content": [{"type": "tool_result", "tool_use_id": "t2", "content": [{"type": "text", "text": "2 failed, 3 passed"}]}]}]
        self.assertEqual(DC.verdict({"messages": msgs})[0], "red")

    def test_shell_edit_counts(self):
        sed = [call(4, "bash", {"command": "sed -i 's/a/b/' a.py"}), res(4, "")]
        self.assertEqual(DC.verdict({"messages": [TASK] + GREEN + sed})[0], "no_tests_after_edit")

    def test_not_tests(self):   # 01.10: git/grep по папке Testing — не тесты; неясный вывод — не отказ
        g = [call(5, "bash", {"command": "git clone https://x/InteropTools && grep -rn foo Testing/"}), res(5, "Cloning... error: something")]
        self.assertEqual(DC.verdict({"messages": [TASK] + EDIT + g})[0], "no_tests")
        self.assertEqual(DC.note_for("red?", "", "tests+review", {"review"}), (None, None))

    def test_review_once(self):
        self.assertEqual(DC.note_for("green", "", "tests+review", set())[0], "review")
        self.assertEqual(DC.note_for("green", "", "tests+review", {"review"}), (None, None))
        self.assertEqual(DC.note_for("no_edits", "", "tests+review", set()), (None, None))   # вопрос без правок — не трогаем
        self.assertEqual(DC.note_for("no_tests", "", "tests+review", {"no_tests"})[0], "review")   # «тестов нет» — один раз, дальше сверка


class Ladder(unittest.TestCase):
    CFG = {"ladder": {"omni-q6": [{"model": "omni-q6", "think": True}, {"model": "gen", "think": False}, {"model": "gen", "think": True}]}}

    def lad(self, kind):
        return [(x["model"], x["think"]) for x in E.Escalation(dict(self.CFG, ladder_kind=kind)).ladder("omni-q6")]

    def test_kinds(self):
        self.assertEqual(self.lad("full"), [("omni-q6", False), ("omni-q6", True), ("gen", False), ("gen", True)])
        self.assertEqual(self.lad("model_only"), [("omni-q6", False), ("gen", False)])
        self.assertEqual(self.lad("effort_only"), [("omni-q6", False), ("omni-q6", True)])

    def test_scope_session_keeps_rung_across_turns(self):
        for scope, want in (("session", 1), ("turn", 1), ("request", 0)):
            es = E.Escalation(dict(self.CFG, scope=scope, memory_s=0 if scope == "session" else 1800))
            es.step("s", "t1", True, "omni-q6", 0, 0, None); es.up("s", "x")
            rung, _ = es.step("s", "t2", True, "omni-q6", 0, 0, None)
            self.assertEqual(rung, want, scope)


def start_policy(name):
    os.environ["DISPATCHER_POLICY"] = name
    T1.B1.start()


def stop():
    for p in T1.B1.procs:
        p.terminate(); p.wait()
    T1.B1.procs = []
    os.environ["DISPATCHER_POLICY"] = "legacy"


def post(sid, msgs):
    return httpx.post(f"{T1.U}/a/opencode/{sid}/v1/chat/completions",
                      json={"model": "omni-q6", "tools": json.loads(json.dumps(TOOLS)), "messages": msgs}, timeout=60)


def starts_since(n0):
    return [e for e in httpx.get(f"http://127.0.0.1:{T1.FP}/_events").json()[n0:] if e[0] == "start"]


def n_events():
    return len(httpx.get(f"http://127.0.0.1:{T1.FP}/_events").json())


class PolicyP7(unittest.TestCase):
    """P7 = модель за задачей + проверка «готово» (без эскалации)"""
    @classmethod
    def setUpClass(cls):
        start_policy("P7")

    @classmethod
    def tearDownClass(cls):
        stop()

    def test_no_tests_after_edit_rejected_then_accepted(self):
        n0 = n_events()
        r = post("p7a", [TASK] + GREEN + EDIT)
        st = starts_since(n0)
        self.assertEqual(len(st), 3)                         # ответ «готово» → отказ → отказ → принят (лимит повторов)
        self.assertEqual(st[0][3]["tools"], ["bash"])        # escalate не добавлен: эскалация выключена
        last = httpx.get(f"http://127.0.0.1:{T1.FP}/_last").json()["messages"]
        self.assertIn("тесты не запускались", last[-1]["content"])
        self.assertNotIn("[FUJION]", json.dumps(r.json(), ensure_ascii=False))   # агент отказов не видит

    def test_no_tests_then_review(self):
        n0 = n_events()
        post("p7e", [TASK] + EDIT)
        self.assertEqual(len(starts_since(n0)), 3)           # «запусти тесты» → сверка с требованиями → принят
        last = httpx.get(f"http://127.0.0.1:{T1.FP}/_last").json()["messages"]
        self.assertIn("КАЖДЫМ", last[-1]["content"])
        self.assertIn("не запускал тесты", last[-3]["content"])

    def test_red_tests_detail_in_note(self):
        post("p7b", [TASK] + EDIT + RED)
        last = httpx.get(f"http://127.0.0.1:{T1.FP}/_last").json()["messages"]
        notes = [m["content"] for m in last if m.get("role") == "user" and "[FUJION]" in str(m.get("content"))]
        self.assertTrue(notes and "FAILED (failures=1)" in notes[0])

    def test_green_review_once(self):
        n0 = n_events()
        post("p7c", [TASK] + EDIT + GREEN)
        self.assertEqual(len(starts_since(n0)), 2)           # сверка с требованиями один раз, потом принято

    def test_question_without_edits_untouched(self):
        n0 = n_events()
        post("p7d", [{"role": "user", "content": "что делает эта функция?"}])
        self.assertEqual(len(starts_since(n0)), 1)


class PolicyPassive(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        start_policy("passive")

    @classmethod
    def tearDownClass(cls):
        stop()

    def test_only_journal(self):
        n0 = n_events()
        post("pp1", [TASK] + EDIT)
        st = starts_since(n0)
        self.assertEqual(len(st), 1)
        self.assertEqual(st[0][3]["tools"], ["bash"])
        rows = httpx.get(f"{T1.U}/admin/log?n=1").json()
        rows = rows.get("rows", rows) if isinstance(rows, dict) else rows
        self.assertEqual(rows[0]["policy"], "passive")
        self.assertTrue(rows[0]["session"] and rows[0]["turn"])   # сессия и ход пишутся — данные для H1


class Ratings(unittest.TestCase):
    """кнопки ЦУП: bad — ступень вверх со следующего хода; good/ok — память провала сброшена; passive — только журнал"""
    @classmethod
    def setUpClass(cls):
        start_policy("P5")

    @classmethod
    def tearDownClass(cls):
        stop()

    def rate(self, sid, verdict, **kw):
        return httpx.post(f"{T1.U}/admin/rate", json=dict(session=sid, verdict=verdict, **kw), timeout=10)

    def test_bad_escalates_next_turn_good_resets(self):
        sid = "opencode:rt1"
        post("rt1", [{"role": "user", "content": "задача 1"}])
        sess = [k for k in httpx.get(f"{T1.U}/admin/state").json()["sessions"] if k.endswith("rt1")][0]
        r = self.rate(sess, "bad", note="не то")
        self.assertEqual(r.json()["effect"], "ступень 1")
        n0 = n_events()
        post("rt1", [{"role": "user", "content": "задача 1"}, {"role": "assistant", "content": "ok"}, {"role": "user", "content": "переделай"}])
        st = starts_since(n0)
        self.assertEqual((st[0][1], st[0][3]["think"]), ("omni-q4", True))     # база Q6, без форм: ступень 1 = Q4 думает (пролёты)
        self.assertEqual(self.rate(sess, "good").json()["effect"], "память провала сброшена")
        n0 = n_events()
        post("rt1", [{"role": "user", "content": "задача 1"}, {"role": "assistant", "content": "ok"}, {"role": "user", "content": "переделай"},
                     {"role": "assistant", "content": "ok"}, {"role": "user", "content": "новая задача 2"}])
        self.assertEqual(starts_since(n0)[0][3]["think"], False)
        rows = httpx.get(f"{T1.U}/admin/ratings").json()
        self.assertEqual([x["verdict"] for x in rows[:2]], ["good", "bad"])
        self.assertEqual(rows[1]["note"], "не то")

    def test_validation(self):
        self.assertEqual(self.rate("x", "meh").status_code, 400)
        self.assertEqual(self.rate("", "bad").status_code, 400)
        self.assertEqual(self.rate("some:new", "ok").json()["verdict"], "ok")


class RatingsPassive(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        start_policy("passive")

    @classmethod
    def tearDownClass(cls):
        stop()

    def test_journal_only(self):
        r = httpx.post(f"{T1.U}/admin/rate", json={"session": "a:b", "verdict": "bad"}, timeout=10).json()
        self.assertEqual(r["effect"], "журнал")


class PolicyUnknown(unittest.TestCase):
    def test_load_policy(self):
        os.environ["DISPATCHER_JOURNAL"] = tempfile.mktemp(suffix=".db")   # импорт app не должен трогать настоящий журнал
        import app
        c = yaml.safe_load(open(os.path.join(D, "dispatcher.yaml")))
        os.environ["DISPATCHER_POLICY"] = "P6"
        p = app.load_policy(c)
        self.assertEqual((p["ladder"], p["give_up"], p["done_check"], p["route_scope"]), ("full", "earned", "tests+review", "turn"))
        os.environ["DISPATCHER_POLICY"] = "P99"
        with self.assertRaises(SystemExit):
            app.load_policy(c)
        os.environ["DISPATCHER_POLICY"] = "legacy"


if __name__ == "__main__":
    unittest.main()
