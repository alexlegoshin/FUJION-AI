"""Этап 1 (правки 05.11): повторы вызовов (сворачивание, «петля»), прогресс «читает контекст» с кэшем слота, фаза «думает».
Запуск: .venv/bin/python -m unittest tests.test_stage1 -v (из dispatcher/)"""
import asyncio, copy, importlib, json, os, sys, tempfile, time, unittest

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HERE)
import loops as LP  # noqa: E402

BIG = "line of a long log\n" * 30          # > MIN_COLLAPSE


def oa_calls(n, args='{"job": "j1"}', result=BIG, name="job_status", start=0):
    out = []
    for k in range(start, start + n):
        out.append({"role": "assistant", "content": None, "tool_calls": [{"id": f"c{k}", "type": "function", "function": {"name": name, "arguments": args}}]})
        out.append({"role": "tool", "tool_call_id": f"c{k}", "content": result})
    return out


def an_calls(n, inp=None, result=BIG, name="job_status", start=0):
    out = []
    for k in range(start, start + n):
        out.append({"role": "assistant", "content": [{"type": "tool_use", "id": f"t{k}", "name": name, "input": inp or {"job": "j1"}}]})
        out.append({"role": "user", "content": [{"type": "tool_result", "tool_use_id": f"t{k}", "content": [{"type": "text", "text": result}]}]})
    return out


def body(msgs):
    return {"messages": [{"role": "system", "content": "s"}, {"role": "user", "content": "do the thing"}] + msgs, "tools": [{}]}


def last_text(b):
    m = b["messages"][-1]
    if m["role"] == "tool":
        return m["content"]
    return m["content"][0]["content"] if isinstance(m["content"][0]["content"], str) else m["content"][0]["content"][0]["text"]


class Collapse(unittest.TestCase):
    def test_openai_loop_and_collapse(self):
        b = body(oa_calls(6))
        orig = copy.deepcopy(b)
        nb, info = LP.process(b)
        self.assertEqual(b, orig)                                            # исходное тело цело
        self.assertEqual(info["collapsed"], 4); self.assertEqual(info["loop"], {"n": 6, "tool": "job_status"})
        tools = [m for m in nb["messages"] if m["role"] == "tool"]
        self.assertEqual(tools[0]["content"], BIG)                           # первый — как был
        self.assertTrue(all(m["content"] == LP.MARK for m in tools[1:-1]))   # середина свёрнута
        self.assertIn("ничего не меняется", tools[-1]["content"]); self.assertTrue(tools[-1]["content"].startswith(BIG))

    def test_anthropic_format(self):
        nb, info = LP.process(body(an_calls(3)))
        self.assertEqual((info["collapsed"], info["loop"]), (1, None))       # 3 одинаковых: середина свёрнута, петли ещё нет
        blocks = [m["content"][0] for m in nb["messages"] if m["role"] == "user" and isinstance(m["content"], list)]
        self.assertEqual(blocks[1]["content"], LP.MARK)

    def test_marker_is_stable_for_the_cache(self):
        """в каждом следующем запросе уже свёрнутое остаётся тем же текстом: префикс кэша не рвётся"""
        a, _ = LP.process(body(oa_calls(4)))
        b, _ = LP.process(body(oa_calls(5)))
        ta = [m["content"] for m in a["messages"] if m["role"] == "tool"]
        tb = [m["content"] for m in b["messages"] if m["role"] == "tool"]
        self.assertEqual(ta[:2], tb[:2]); self.assertEqual(tb[1], LP.MARK)

    def test_different_results_do_not_collapse(self):
        msgs = oa_calls(2) + oa_calls(1, result="other " * 60, start=2) + oa_calls(2, start=3)
        nb, info = LP.process(body(msgs))
        self.assertEqual((info["collapsed"], info["loop"]), (0, None))

    def test_human_message_breaks_the_run(self):
        msgs = oa_calls(2) + [{"role": "user", "content": "ещё раз, пожалуйста"}] + oa_calls(2, start=2)
        nb, info = LP.process(body(msgs))
        self.assertEqual((info["collapsed"], info["loop"]), (0, None))

    def test_different_args_are_not_a_repeat(self):
        msgs = oa_calls(1, args='{"job": "a"}') + oa_calls(1, args='{"job": "b"}', start=1) + oa_calls(1, args='{"job": "a"}', start=2)
        self.assertEqual(LP.process(body(msgs))[1]["collapsed"], 0)

    def test_short_results_loop_without_collapse(self):
        nb, info = LP.process(body(oa_calls(5, result="No such file", name="read")))
        self.assertEqual((info["collapsed"], info["loop"]["n"]), (0, 5))
        self.assertIn("No such file", last_text(nb)); self.assertIn("ничего не меняется", last_text(nb))

    def test_loop_must_be_at_the_tail(self):
        msgs = oa_calls(6) + oa_calls(1, result="fresh output " * 30, start=6)          # серия оборвалась новым результатом
        nb, info = LP.process(body(msgs))
        self.assertIsNone(info["loop"]); self.assertEqual(info["collapsed"], 4)         # но старые повторы всё равно свёрнуты

    def test_register_and_expire(self):
        LP.ACTIVE.clear()
        LP.register("opencode:s1", {"loop": {"n": 7, "tool": "job_status"}})
        self.assertEqual([x["session"] for x in LP.active()], ["opencode:s1"])
        LP.register("opencode:s1", {"loop": None})
        self.assertEqual(LP.active(), [])
        LP.register("a:b", {"loop": {"n": 5, "tool": "x"}}); LP.ACTIVE["a:b"]["ts"] -= 4000
        self.assertEqual(LP.active(), [])


class LiveProgress(unittest.TestCase):
    def setUp(self):
        d = tempfile.mkdtemp()
        os.environ.update(DISPATCHER_JOURNAL=os.path.join(d, "journal.db"), DISPATCHER_TEST="1")
        self.app = importlib.import_module("app")

    def card(self, slot, gen_phase=None):
        app = self.app

        class R:
            def json(self):
                return [slot]

        class C:
            async def get(self, *a, **k):
                return R()
        old = app.CLIENT, app.running_model, dict(app.GUARD.active)
        app.CLIENT = C()

        async def run():
            return "omni-q4"
        app.running_model = run
        K = "kimi:cache1"
        try:
            app.LIVE[K] = {"rq": 1, "since": time.time() - 10, "model": "omni-q4", "phase": "запрос"}
            if gen_phase:
                app.LIVE[K]["gen_phase"] = gen_phase
            app.GUARD.active.clear(); app.GUARD.active["omni-q4"] = 1
            out = {K: {}}
            asyncio.run(app.add_live(out, {}))
            return out[K]["now"]
        finally:
            app.LIVE.pop(K, None)
            app.CLIENT, app.running_model = old[0], old[1]
            app.GUARD.active.clear(); app.GUARD.active.update(old[2])

    def test_cache_is_not_part_of_the_work(self):
        """контекст 89K: 32K взято из кэша, дочитывать 57K — прогресс считается от 57K, а не от 89K"""
        w = self.card({"is_processing": True, "n_prompt_tokens": 89000, "n_prompt_tokens_cache": 32000, "n_prompt_tokens_processed": 55000,
                       "next_token": [{"n_decoded": 0}]})
        self.assertEqual((w["prompt_total"], w["prompt_cached"], w["prompt_need"], w["prompt_done"]), (89000, 32000, 57000, 55000))
        self.assertEqual(w["phase"], "читает контекст")

    def test_all_read_waits_for_first_token(self):
        w = self.card({"is_processing": True, "n_prompt_tokens": 89000, "n_prompt_tokens_cache": 32000, "n_prompt_tokens_processed": 57000,
                       "next_token": [{"n_decoded": 0}]})
        self.assertEqual((w["phase"], w["prompt_done"]), ("ждёт первый токен", 57000))

    def test_thinking_and_writing(self):
        slot = {"is_processing": True, "n_prompt_tokens": 1000, "n_prompt_tokens_cache": 900, "n_prompt_tokens_processed": 100, "next_token": [{"n_decoded": 40}]}
        self.assertEqual(self.card(slot, "думает")["phase"], "думает")
        self.assertEqual(self.card(slot)["phase"], "пишет ответ")

    def test_phase_from_stream_chunks(self):
        k = self.app.gen_phase_kind
        self.assertEqual(k({"choices": [{"delta": {"reasoning_content": "hm"}}]}), "думает")
        self.assertEqual(k({"choices": [{"delta": {"content": "hi"}}]}), "пишет ответ")
        self.assertEqual(k({"choices": [{"delta": {"tool_calls": [{}]}}]}), "пишет ответ")
        self.assertEqual(k({"type": "content_block_delta", "delta": {"type": "thinking_delta", "thinking": "x"}}), "думает")
        self.assertEqual(k({"type": "content_block_delta", "delta": {"type": "text_delta", "text": "x"}}), "пишет ответ")
        self.assertIsNone(k({"choices": [{"delta": {}}]}))


if __name__ == "__main__":
    unittest.main()
