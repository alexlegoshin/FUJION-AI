"""Stage 3: preserved originals, safe history access, bounded handoff and five agent adapters."""
import copy
import json
import os
from pathlib import Path
import tempfile
import unittest
import subprocess
import sys

import httpx

import compaction as C
from sessions import Sessions
import yaml
import tests.test_b1 as T1


def estimate(b):
    return len(json.dumps(b, ensure_ascii=False)) // 3


class History(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = os.path.join(self.tmp.name, "history.db")
        self.h = C.History(self.path)

    def tearDown(self):
        self.h.db.close()
        self.tmp.cleanup()

    def test_archive_before_replacement_and_after_restart(self):
        b = {"system": "original system", "tools": [{"name": "bash"}], "messages": [
            {"role": "user", "content": "clone repository"},
            {"role": "assistant", "content": "repository already cloned; tests pass"},
            {"role": "user", "content": "Не клонируй заново. Исправь баг."}]}
        n = self.h.capture("agent:a", b)
        self.assertEqual(self.h.capture("agent:a", b), n)
        self.h.capture("agent:a", {"messages": [{"role": "user", "content": "summary"}]})
        self.h.db.close()
        self.h = C.History(self.path)
        found = self.h.search("agent:a", "клонируй")
        self.assertEqual(len(found), 1)
        self.assertIn("Не клонируй заново", self.h.read("agent:a", found[0]["message"])["text"])
        self.assertEqual(self.h.latest("agent:a")["messages"][0]["content"], "summary")

    def test_dedup_messages_preserves_occurrences(self):
        msg = {"role": "tool", "content": "repeated output"}
        self.h.capture("a", {"messages": [msg, msg]})
        self.assertEqual(len(self.h.latest("a")["messages"]), 2)
        self.assertEqual(self.h.db.execute("select count(*) from history_messages").fetchone()[0], 1)

    def test_session_isolation_and_full_message_paging(self):
        text = "prefix " + "x" * 17000 + " UNIQUE_END"
        self.h.capture("a", {"messages": [{"role": "user", "content": text}]})
        key = self.h.search("a", "UNIQUE_END")[0]["message"]
        self.assertEqual(self.h.search("b", "UNIQUE_END"), [])
        self.assertIsNone(self.h.read("b", key))
        parts, offset = [], 0
        while offset is not None:
            page = self.h.read("a", key, offset)
            parts.append(page["text"])
            offset = page["next_offset"]
        self.assertEqual(json.loads("".join(parts))["content"], text)

    def test_reply_does_not_replace_latest_request(self):
        b = {"messages": [{"role": "user", "content": "current task"}]}
        ident = self.h.capture("a", b)
        self.h.capture("a", {"request_snapshot": ident, "messages": [{"role": "assistant", "content": "done"}]}, "reply")
        self.assertEqual(self.h.latest("a")["messages"][0], b["messages"][0])
        self.assertEqual(self.h.latest("a")["messages"][-1]["content"], "done")
        self.assertTrue(self.h.search("a", "done"))

    def test_late_reply_after_interruption_cannot_override_new_human_state(self):
        old = self.h.capture("a", {"messages": [{"role": "user", "content": "old task"}]})
        current = {"messages": [{"role": "user", "content": "Stop; new correction"}]}
        self.h.capture("a", current)
        self.h.capture("a", {"request_snapshot": old, "messages": [{"role": "assistant", "content": "old task done"}]}, "reply")
        self.assertEqual(self.h.latest("a"), current)
        current_id = self.h.capture("a", current)
        self.h.capture("a", {"request_snapshot": current_id, "messages": [{"role": "assistant", "content": "new task done"}]}, "reply")
        self.h.capture("a", {"request_snapshot": old, "messages": [{"role": "assistant", "content": "another late old answer"}]}, "reply")
        self.assertEqual(self.h.latest("a")["messages"][-1]["content"], "new task done")

    def test_saved_handoff_marks_old_task_but_respects_new_human_input(self):
        previous = {"messages": [{"role": "user", "content": "Clone repository"}, {"role": "user", "content": "Now fix test"}]}
        h = self.h.handoff("a", "Next request to myself: fix test; clone already done", previous)
        b = {"messages": [{"role": "user", "content": "Clone repository"}]}
        marked = C.continuation(b, "Clone repository", h)
        self.assertIn("not a request to restart", marked["messages"][-1]["content"])
        new = C.continuation(b, "New task: redo clone explicitly", h)
        self.assertEqual(new["messages"][-2]["role"], "assistant")
        self.assertIn("fix test; clone already done", new["messages"][-2]["content"])
        self.assertEqual("New task: redo clone explicitly", new["messages"][-1]["content"])
        self.assertNotIn("text repeats a recorded task", new["messages"][-1]["content"])
        large = "new human paste " * 10000
        original = {"messages": [{"role": "user", "content": large}]}
        bounded = C.continuation(original, large, h)
        self.assertEqual(bounded["messages"][0]["content"], large)
        self.assertLess(len(bounded["messages"][-1]["content"]), 9000)
        self.h.acknowledge("a", h["generation"] - 1)
        self.assertIsNotNone(self.h.handoff("a"))
        self.h.acknowledge("a", h["generation"])
        self.assertIsNone(self.h.handoff("a"))


class Handoff(unittest.TestCase):
    def prior(self):
        return {"messages": [{"role": "user", "content": "Clone repo and implement feature"},
                             {"role": "assistant", "content": "Clone completed; now fixing test"},
                             {"role": "user", "content": "Репо уже есть. Исправь ТОЛЬКО тест; ничего не клонируй."},
                             {"role": "tool", "content": "test failed at line 42"}]}

    def test_corrections_and_continuation_for_all_protocols(self):
        for anthropic in (False, True):
            b = {"system": [{"type": "text", "text": "original"}]} if anthropic else {}
            b["messages"] = [{"role": "user", "content": "Summarize conversation"}]
            original = copy.deepcopy(b)
            out, trimmed = C.prepare(b, self.prior(), [], 10000, estimate, anthropic)
            self.assertEqual(b, original)
            self.assertFalse(trimmed)
            note = out["messages"][-1]["content"]
            self.assertIn("Репо уже есть. Исправь ТОЛЬКО тест; ничего не клонируй.", note)
            self.assertIn("test failed at line 42", note)
            self.assertIn("Next request to myself", note)
            if anthropic:
                self.assertEqual(out["system"], b["system"])

    def test_oversized_tool_output_keeps_pairs_and_originals(self):
        b = {"messages": [{"role": "assistant", "tool_calls": [{"id": "c1", "function": {"name": "bash", "arguments": "git clone repo"}}]},
                          {"role": "tool", "tool_call_id": "c1", "content": "log " * 100000},
                          {"role": "user", "content": "Summarize"}]}
        original = copy.deepcopy(b)
        out, trimmed = C.prepare(b, self.prior(), [], 4000, estimate)
        self.assertTrue(trimmed)
        self.assertLessEqual(estimate(out), 4000)
        self.assertEqual(out["messages"][1]["tool_call_id"], "c1")
        self.assertEqual(b, original)

    def test_anthropic_tool_result_trim(self):
        b = {"messages": [{"role": "user", "content": [{"type": "tool_result", "tool_use_id": "t1", "content": [{"type": "text", "text": "log" * 60000}]}]}]}
        out, trimmed = C.prepare(b, self.prior(), [], 4000, estimate, True)
        self.assertTrue(trimmed)
        self.assertEqual(out["messages"][0]["content"][0]["tool_use_id"], "t1")
        self.assertLessEqual(estimate(out), 4000)

    def test_serialized_history_and_retry_fit(self):
        b = {"messages": [{"role": "user", "content": "Template\n" + "old log " * 100000 + "\nCreate a checkpoint"}]}
        a, trimmed = C.prepare(b, self.prior(), [], 4000, estimate)
        retry, _ = C.prepare(b, self.prior(), [], 4000, estimate)
        self.assertTrue(trimmed)
        self.assertEqual(a, retry)
        self.assertLessEqual(estimate(a), 4000)
        self.assertIn("Create a checkpoint", a["messages"][0]["content"])

    def test_oversized_recent_observation_does_not_block_summary(self):
        prev = self.prior()
        prev["messages"][-1]["content"] = "tool output " * 100000
        out, _ = C.prepare({"messages": []}, prev, [], 10000, estimate)
        self.assertLessEqual(estimate(out), 10000)

    def test_impossible_recent_instruction_fails_without_destroying_it(self):
        prev = {"messages": [{"role": "user", "content": "x" * 100000}]}
        with self.assertRaisesRegex(ValueError, "original history retained"):
            C.prepare({"messages": []}, prev, [], 1000, estimate)
        self.assertEqual(len(prev["messages"][0]["content"]), 100000)

    def test_claude_collapsed_replay_is_replaced_but_native_environment_and_tools_are_safe(self):
        env = '<system-reminder># Environment\nPrimary working directory: /project with spaces\n</system-reminder>'
        b = {"system": "rules", "messages": [{"role": "user", "content": [
            {"type": "text", "text": "This session is being continued: old task says reply OLD"},
            {"type": "text", "text": env}, {"type": "text", "text": "New question"}]}]}
        h = {"summary": "Completed clone; code BLUE. Next request to myself: verify existing clone", "users": [], "recent": "old answered instructions"}
        projected = C.continuation(b, "New question", h, True)
        self.assertEqual(projected["system"], "rules")
        self.assertIn(env, projected["messages"][0]["content"])
        self.assertEqual(projected["messages"][-2]["role"], "assistant")
        self.assertEqual(projected["messages"][-1]["content"], "New question")
        self.assertNotIn("reply OLD", str(projected["messages"]))
        notification = '<task-notification>background job already completed</task-notification>'
        notified = copy.deepcopy(b)
        notified["messages"][0]["content"].append({"type": "text", "text": notification})
        self.assertIn(notification, str(C.continuation(notified, "New question", h, True)["messages"]))
        image = copy.deepcopy(b)
        image["messages"][0]["content"].append({"type": "image", "source": {"type": "base64", "data": "IMAGE_PAYLOAD"}})
        self.assertIn("IMAGE_PAYLOAD", str(C.continuation(image, "New question", h, True)["messages"]))
        protected = copy.deepcopy(b)
        protected["messages"].append({"role": "tool", "tool_call_id": "pending", "content": "fresh result"})
        result = C.continuation(protected, "New question", h, True)
        self.assertIn("fresh result", str(result["messages"]))


class Adapters(unittest.TestCase):
    def test_native_compaction_signatures(self):
        cfg = yaml.safe_load((Path(T1.D) / "dispatcher.yaml").read_text())
        sess = Sessions(cfg["adapters"])
        cases = {
            "opencode": {"messages": [{"role": "system", "content": "You are a context summarization agent"}]},
            "hermes": {"messages": [{"role": "user", "content": "You are a summarization agent creating a context checkpoint"}]},
            "kimi": {"messages": [{"role": "user", "content": "You are about to run out of context. Create a handoff summary"}]},
            "prime": {"messages": [{"role": "user", "content": "<conversation>\n[User]: clone repo\nCreate a structured context checkpoint summary"}]},
            "claude": {"system": [{"type": "text", "text": "native"}], "messages": [{"role": "user", "content": "Your task is to create a detailed summary of the conversation"}]},
        }
        for agent, body in cases.items():
            r = sess.classify(body, {}, "agent", agent, "a")
            self.assertEqual(r["service"], "compaction", agent)
            self.assertEqual(r["turn_new"], 0, agent)


class Recovery(unittest.IsolatedAsyncioTestCase):
    def test_anthropic_message_stop_cannot_complete_a_truncated_summary(self):
        for events, expected in (
            ([{"type": "message_delta", "delta": {"stop_reason": "max_tokens"}}, {"type": "message_stop"}], False),
            ([{"type": "message_delta", "delta": {"stop_reason": "end_turn"}}, {"type": "message_stop"}], True),
            ([{"stop_reason": "max_tokens"}], False),
            ([{"stop_reason": "end_turn"}], True),
            ([{"choices": [{"finish_reason": "length"}]}], False),
            ([{"choices": [{"finish_reason": "stop"}]}], True),
        ):
            rec = {}
            for event in events:
                C.track_completion(event, rec)
            self.assertEqual(bool(rec.get("_reply_complete")), expected)

    async def test_json_and_stream_retry_only_context_errors(self):
        for streamed in (False, True):
            bodies = []
            def handler(req):
                bodies.append(json.loads(req.content))
                if len(bodies) == 1:
                    return httpx.Response(400, json={"error": {"code": "context_length_exceeded"}})
                return httpx.Response(200, content=b"data: summary\n\n" if streamed else b'{"summary":"ok"}')
            async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
                if streamed:
                    async with C.stream(client, "http://test/v1/chat/completions", {"text": "long"}, {}, lambda: {"text": "x"}) as r:
                        self.assertEqual(b"".join([v async for v in r.aiter_bytes()]), b"data: summary\n\n")
                else:
                    self.assertEqual((await C.post(client, "http://test/v1/chat/completions", {"text": "long"}, {}, lambda: {"text": "x"})).status_code, 200)
            self.assertEqual([b["text"] for b in bodies], ["long", "x"])

    async def test_failed_retry_stops_and_unrelated_error_is_not_retried(self):
        for error, expected in (("prompt is too long", 2), ("bad API key", 1)):
            calls = []
            def handler(req):
                calls.append(req)
                return httpx.Response(400, json={"error": {"message": error}})
            async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
                async with C.stream(client, "http://test/v1/messages", {}, {}, lambda: {"smaller": True}) as r:
                    self.assertEqual(r.status_code, 400)
                    self.assertIn(error.encode(), b"".join([x async for x in r.aiter_bytes()]))
            self.assertEqual(len(calls), expected)


class Integration(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.environ["DISPATCHER_POLICY"] = "manual"
        T1.B1.start()

    @classmethod
    def tearDownClass(cls):
        for p in T1.B1.procs:
            p.terminate(); p.wait()
        T1.B1.procs = []
        os.environ["DISPATCHER_POLICY"] = "legacy"

    def test_five_agent_history_compaction_chain(self):
        for agent in ("opencode", "hermes", "kimi", "prime", "claude"):
            with self.subTest(agent=agent):
                rid = "stage3_" + agent
                path = f"{T1.U}/a/{agent}/{rid}/v1/chat/completions"
                # Small explicit model simulates the overflow that triggers a native compaction.
                msgs = [{"role": "user", "content": "Clone repository"},
                        {"role": "assistant", "content": "Repository cloned. Test failed; fixing test."},
                        {"role": "user", "content": "Репо уже клонировано. Чини тест, не клонируй снова."},
                        {"role": "assistant", "tool_calls": [{"id": "t1", "type": "function", "function": {"name": "bash", "arguments": "pytest"}}]},
                        {"role": "tool", "tool_call_id": "t1", "content": "test output " * 50000}]
                r = httpx.post(path, json={"model": "gen", "messages": msgs}, timeout=30)
                self.assertEqual(r.status_code, 400, r.text[:100])
                # Explicit small model cannot pin the summarizer to a small context.
                markers = {"opencode": "Output exactly the Markdown structure shown inside <template>",
                           "hermes": "You are a summarization agent creating a context checkpoint",
                           "kimi": "You are about to run out of context. Create a handoff summary",
                           "prime": "Create a structured context checkpoint summary",
                           "claude": "Your task is to create a detailed summary of this conversation"}
                body = {"model": "gen", "messages": msgs + [{"role": "user", "content": markers[agent]}]}
                r = httpx.post(path, json=body, timeout=30)
                self.assertEqual(r.status_code, 200, r.text[:100])
                forwarded = httpx.get(f"http://127.0.0.1:{T1.FP}/_last").json()
                self.assertEqual(forwarded["model"], "omni-q4")
                self.assertIn("Репо уже клонировано", json.dumps(forwarded, ensure_ascii=False))
                self.assertIn("Next request to myself", json.dumps(forwarded))
                params = {"agent": agent, "rid": rid, "query": "test output"}
                found = httpx.get(T1.U + "/admin/history/search", params=params).json()["matches"]
                self.assertTrue(found)
                read = httpx.get(T1.U + "/admin/history/read", params={"agent": agent, "rid": rid, "message": found[0]["message"]}).json()
                self.assertIn("test output", read["text"])
                self.assertIsNotNone(read["next_offset"])
                r = httpx.post(path, json={"model": "auto", "messages": [{"role": "user", "content": "New request: report the saved code and next action"}]}, timeout=30)
                self.assertEqual(r.status_code, 200)
                forwarded = httpx.get(f"http://127.0.0.1:{T1.FP}/_last").json()
                self.assertEqual(forwarded["messages"][-2]["role"], "assistant")
                self.assertEqual(forwarded["messages"][-1]["content"], "New request: report the saved code and next action")

    def test_mcp_history_scope_cannot_be_overridden(self):
        rid = "mcp_stage3"
        httpx.post(f"{T1.U}/a/opencode/{rid}/v1/chat/completions", json={"model": "auto", "messages": [{"role": "user", "content": "OWN_HISTORY_SECRET_MARKER"}]}, timeout=30)
        script = str(Path(T1.D).parent / "bridge/mcp_bridge.py")
        req = {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "history_search", "arguments": {"query": "OWN_HISTORY_SECRET_MARKER", "agent": "claude", "rid": "other"}}}
        result = subprocess.run([sys.executable, script], input=json.dumps(req) + "\n", text=True, capture_output=True, timeout=15,
                                env=dict(os.environ, FUJION_AGENT="opencode", FUJION_SESSION=rid, FUJION_DISPATCHER=T1.U, FUJION_BRIDGE="http://127.0.0.1:1"))
        self.assertEqual(result.returncode, 0, result.stderr)
        reply = json.loads(result.stdout)
        self.assertFalse(reply["result"].get("isError"))
        self.assertIn("OWN_HISTORY_SECRET_MARKER", reply["result"]["content"][0]["text"])
        resumed = "resumed_stage3"
        alias = httpx.post(T1.U + "/admin/alias", json={"addr": "opencode:" + resumed, "session": "opencode:" + rid})
        self.assertEqual(alias.status_code, 200)
        found = httpx.get(T1.U + "/admin/history/search", params={"agent": "opencode", "rid": resumed, "query": "OWN_HISTORY_SECRET_MARKER"}).json()["matches"]
        self.assertTrue(found)


if __name__ == "__main__":
    unittest.main()
