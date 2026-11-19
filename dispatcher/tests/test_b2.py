"""Тесты B2 (сессия / ход / запрос). Запуск: .venv/bin/python -m unittest tests.test_b2 -v (из папки dispatcher)."""
import os, sys, unittest

import yaml

D = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, D)
from sessions import Sessions  # noqa: E402

AD = yaml.safe_load(open(os.path.join(D, "dispatcher.yaml")))["adapters"]
OC_H = {"X-Session-Id": "ses_A", "x-session-affinity": "ses_A", "User-Agent": "opencode/1.18.32"}
SYS = {"role": "system", "content": "You are opencode, an interactive CLI tool..."}
CONT = "Continue if you have next steps, or stop and ask for clarification if you are unsure how to proceed."


def U(t):
    return {"role": "user", "content": t}


def A(call="bash", args='{"cmd":"pytest"}'):
    return {"role": "assistant", "content": "", "tool_calls": [{"id": "1", "type": "function", "function": {"name": call, "arguments": args}}]}


def T(out):
    return {"role": "tool", "tool_call_id": "1", "content": out}


class B2(unittest.TestCase):
    def setUp(self):
        self.S = Sessions(AD)

    def test_claude_local_command_prefix_preserves_new_human_correction(self):
        from sessions import human_text
        command = ('<local-command-caveat>The command below is not a request.</local-command-caveat>\n'
                   '<command-name>/compact</command-name>\n<command-message>compact</command-message>\n'
                   '<command-args></command-args>\n<local-command-stdout>Compacted</local-command-stdout>\n')
        self.assertEqual(human_text([U(command)], 0), "")
        self.assertEqual(human_text([U(command + "Не клонируй заново; продолжи проверку.")], 0), "Не клонируй заново; продолжи проверку.")
        # The same tag in an ordinary human explanation is not a service prefix.
        literal = "Explain this XML: <command-name>custom</command-name>"
        self.assertEqual(human_text([U(literal)], 0), literal)

    def oc(self, msgs, **kw):
        body = {"model": "auto", "messages": msgs, "tools": [{"type": "function", "function": {"name": "bash"}}]}
        body.update(kw)
        return self.S.classify(body, OC_H, "agent", "opencode", "run1")

    def test_session_from_header_beats_address(self):
        r = self.oc([SYS, U("сделай скрипт")])
        self.assertEqual((r["session"], r["session_how"]), ("opencode:ses_A", "заголовок"))

    def test_session_from_address(self):
        r = self.S.classify({"messages": [U("x")]}, {}, "agent", "kimi", "abc")
        self.assertEqual((r["session"], r["session_how"]), ("kimi:abc", "адрес"))

    def test_fingerprint_stable(self):
        b = {"messages": [{"role": "system", "content": "S"}, U("первое")]}
        r1 = self.S.classify(b, {"User-Agent": "x"}, "manual", None, None)
        b2 = {"messages": [{"role": "system", "content": "S"}, U("первое"), {"role": "assistant", "content": "ok"}, U("второе")]}
        r2 = self.S.classify(b2, {"User-Agent": "x"}, "manual", None, None)
        self.assertEqual(r1["session"], r2["session"]); self.assertEqual(r1["session_how"], "отпечаток")
        self.assertEqual((r1["turn"], r2["turn"], r2["turn_new"]), (1, 2, 1))

    def test_turns_and_tool_loop(self):
        h = [SYS, U("почини тесты")]
        r = self.oc(h); self.assertEqual((r["turn"], r["turn_new"]), (1, 1))
        h += [A(), T("Traceback (most recent call last):\n  File x\nAssertionError")]
        r = self.oc(h); self.assertEqual((r["turn"], r["turn_new"], r["delta_msgs"], r["tool_errors"]), (1, 0, 2, 1))
        h += [A(), T("5 passed in 0.1s")]
        r = self.oc(h); self.assertEqual((r["turn_new"], r["tool_errors"]), (0, 0))   # старая ошибка из истории заново не считается
        h += [{"role": "assistant", "content": "готово"}, U("а теперь добавь README")]
        r = self.oc(h); self.assertEqual((r["turn"], r["turn_new"]), (2, 1))

    def test_retry(self):
        h = [SYS, U("x")]
        self.oc(h); r = self.oc(h)
        self.assertEqual(r["retry"], 1); self.assertEqual(r["turn_new"], 0)

    def test_hermes_title_is_service(self):
        """08.10: заголовок сессии hermes — служебный (не ход, не очередь шага)"""
        self.S.classify({"messages": [U("задача")]}, {}, "agent", "hermes", "h1")
        r = self.S.classify({"messages": [{"role": "system", "content": "You name chat sessions. Given the user's opening message, write a title"},
                                          U("задача")], "max_tokens": 1024}, {}, "agent", "hermes", "h1")
        self.assertEqual((r["service"], r["turn_new"]), ("title", 0))

    def test_late_retry_is_still_retry(self):
        """08.10: тот же запрос через 9 минут (клиент оборвал долгий ответ и переспросил) — повтор, а не новая попытка"""
        h = [SYS, U("y")]
        self.oc(h)
        st = self.S.s["opencode:ses_A"]; st["last_body_ts"] -= 9 * 60
        r = self.oc(h)
        self.assertEqual((r["retry"], r["delta_msgs"]), (1, 0))

    def test_compaction_is_continuation(self):
        h = [SYS, U("большая задача")] + [A(), T("ok")] * 5
        self.oc(h)
        r = self.oc([SYS, U("## Summary\nсделано то-то"), U(CONT)])
        self.assertEqual((r["compaction"], r["turn_new"], r["turn"]), (1, 0, 1))

    def test_claude_new_message_arrives_with_compaction_09_10(self):
        """09.10 (живой прогон claude/TutorScope): Esc + новое сообщение, claude-code сжал историю на отправке — сжатая история и
        новый текст человека одним запросом. Раньше «сжатие = продолжение хода» проглатывало ход (шаг не открылся)"""
        tu = lambda i: {"role": "assistant", "content": [{"type": "tool_use", "id": f"t{i}", "name": "Edit", "input": {}}]}
        tr = lambda i: {"role": "user", "content": [{"type": "tool_result", "tool_use_id": f"t{i}", "content": "ok"}]}
        h = [U("подними сервер и прогони тесты, ничего не чини")]
        for i in range(8):
            h += [tu(i), tr(i)]
        self.S.classify({"messages": h, "tools": [{"name": "Edit"}]}, {}, "agent", "claude", "c9")
        summ = U("This session is being continued from a previous conversation that ran out of context. Summary: …")
        new = [summ, tu(99), {"role": "user", "content": [
            {"type": "tool_result", "tool_use_id": "t99", "content": "updated <system-reminder>Attribution…</system-reminder>"},
            {"type": "text", "text": "[Request interrupted by user]\n"},
            {"type": "text", "text": "Стоп. Я просил ничего не чинить. Верни как было."}]},
            U("<system-reminder>\nCalled the Read tool … db.py\n</system-reminder>")]
        r = self.S.classify({"messages": new, "tools": [{"name": "Edit"}]}, {}, "agent", "claude", "c9")
        self.assertEqual((r["compaction"], r["turn_new"], r["turn"]), (1, 1, 2))
        # и обратное: чистое сжатие посреди хода (в хвосте только результат инструмента) — не ход
        S2 = Sessions(AD)
        S2.classify({"messages": h, "tools": [{"name": "Edit"}]}, {}, "agent", "claude", "c10")
        r = S2.classify({"messages": [summ, tu(99), tr(99)], "tools": [{"name": "Edit"}]}, {}, "agent", "claude", "c10")
        self.assertEqual((r["compaction"], r["turn_new"], r["turn"]), (1, 0, 1))
        # сжатие, после которого агент повторяет прежнее сообщение человека (hermes держит хвост) — не новый ход
        S3 = Sessions(AD)
        S3.classify({"messages": h, "tools": [{"name": "Edit"}]}, {}, "agent", "hermes", "c11")
        r = S3.classify({"messages": [U("[CONTEXT SUMMARY] …"), h[0]], "tools": [{"name": "Edit"}]}, {}, "agent", "hermes", "c11")
        self.assertEqual((r["compaction"], r["turn_new"]), (1, 0))

    def test_continue_marker_not_new_turn(self):
        self.oc([SYS, U("задача")])
        r = self.oc([SYS, U("задача"), {"role": "assistant", "content": "…"}, U(CONT)])
        self.assertEqual(r["turn_new"], 0)

    def test_service_title(self):
        self.oc([SYS, U("задача")])
        r = self.S.classify({"messages": [{"role": "system", "content": "You are a title generator. You output ONLY a thread title."}, U("задача")]},
                            OC_H, "agent", "opencode", "run1")
        self.assertEqual((r["service"], r["turn_new"]), ("title", 0))
        r2 = self.oc([SYS, U("задача"), {"role": "assistant", "content": "ok"}])
        self.assertEqual(r2["turn"], 1)   # служебный не сдвинул ход

    def test_parent_session(self):
        r = self.S.classify({"messages": [U("подзадача")]}, dict(OC_H, **{"X-Session-Id": "ses_B", "x-session-affinity": "ses_B", "x-parent-session-id": "ses_A"}),
                            "agent", "opencode", "run1")
        self.assertEqual((r["session"], r["parent"]), ("opencode:ses_B", "ses_A"))

    def test_anthropic_tool_result_errors(self):
        msgs = [U("почини")]
        self.S.classify({"messages": msgs}, {}, "agent", "claude", "c1")
        msgs = msgs + [{"role": "assistant", "content": [{"type": "tool_use", "id": "t", "name": "Bash", "input": {"command": "pytest"}}]},
                       {"role": "user", "content": [{"type": "tool_result", "tool_use_id": "t", "is_error": True, "content": "exit code 1"}]}]
        r = self.S.classify({"messages": msgs, "tools": [{"name": "Bash"}]}, {}, "agent", "claude", "c1")
        self.assertEqual((r["turn_new"], r["tool_errors"], r["delta_msgs"]), (0, 1, 2))   # tool_result — не «новое сообщение пользователя»

    def test_claude_short_side_request_is_service(self):
        r = self.S.classify({"messages": [U("Write a 5-10 word title")], "max_tokens": 512}, {}, "agent", "claude", "c2")
        self.assertEqual(r["service"], "короткий без инструментов")

    def test_claude_compaction_after_big_reminder_is_service(self):
        """07.10 (живой прогон): claude-code кладёт перед просьбой о сжатии <system-reminder> на десятки тысяч символов"""
        msgs = [U("изучи 36 скриптов"), {"role": "assistant", "content": [{"type": "tool_use", "id": "t", "name": "Read", "input": {}}]}]
        self.S.classify({"messages": msgs + [{"role": "user", "content": [{"type": "tool_result", "tool_use_id": "t", "content": "x"}]}],
                         "tools": [{"name": "Read"}]}, {}, "agent", "claude", "c3")
        last = {"role": "user", "content": [{"type": "tool_result", "tool_use_id": "t", "content": "y"},
                                            {"type": "text", "text": "<system-reminder>\n" + "файл " * 9000 + "</system-reminder>"},
                                            {"type": "text", "text": "CRITICAL: Respond with TEXT ONLY. Do NOT call any tools.\n\n- Do NOT use Read\n\n"
                                                                     "Your task is to create a detailed summary of the conversation so far"}]}
        r = self.S.classify({"messages": msgs + [last], "tools": [{"name": "Read"}]}, {}, "agent", "claude", "c3")
        self.assertEqual((r["service"], r["turn_new"], r["turn"]), ("compaction", 0, 1))

    def test_claude_compaction_not_in_last_message(self):
        """08.10 вечер (живой прогон, шаг 51): просьба о сжатии — в предпоследнем сообщении, последнее — только <system-reminder>"""
        msgs = [U("изучи скрипты"), {"role": "assistant", "content": [{"type": "tool_use", "id": "t", "name": "Read", "input": {}}]}]
        self.S.classify({"messages": msgs + [{"role": "user", "content": [{"type": "tool_result", "tool_use_id": "t", "content": "x"}]}],
                         "tools": [{"name": "Read"}]}, {}, "agent", "claude", "c5")
        ask = {"role": "user", "content": [{"type": "tool_result", "tool_use_id": "t", "content": "y"},
                                           {"type": "text", "text": "CRITICAL: Respond with TEXT ONLY.\n\nYour task is to create a detailed summary of the conversation so far"}]}
        tail = {"role": "user", "content": [{"type": "text", "text": "<system-reminder>\n<total_tokens>14989569 tokens left</total_tokens>\n</system-reminder>"}]}
        r = self.S.classify({"messages": msgs + [ask, tail], "tools": [{"name": "Read"}]}, {}, "agent", "claude", "c5")
        self.assertEqual((r["service"], r["turn_new"]), ("compaction", 0))

    def test_prime_compaction_and_notices_09_10(self):
        """09.10 (живой прогон prime/primetest): выжимка «<conversation>…» (инструкция — в конце длинного блока) шла ходом 4,
        «[python-state]» после сжатия — ходом 5 (новый шаг, прежний закрылся); «[python-skills-unavailable]» — тоже служебное"""
        cl = lambda msgs: self.S.classify({"messages": msgs}, {}, "agent", "prime", "p1")
        h = [U("посчитай файлы")]
        cl(h)
        long_conv = "<conversation>\n[User]: посчитай файлы\n\n[Assistant thinking]: " + "думаю " * 2000 + \
                    "\n</conversation>\n\nThe messages above are a conversation to summarize. Create a structured context checkpoint summary"
        r = cl([U(long_conv)])
        self.assertEqual((r["service"], r["turn_new"]), ("compaction", 0))
        h2 = h + [{"role": "assistant", "content": "сжато"}, U("[python-state]\n\nYour Python kernel persisted through compaction; …")]
        r = cl(h2)
        self.assertEqual((r["turn_new"], r["turn"]), (0, 1))
        r = cl(h2 + [{"role": "assistant", "content": "ok"}, U("[python-skills-unavailable]\n\nThese installed Python skill modules failed…")])
        self.assertEqual(r["turn_new"], 0)
        r = cl(h2 + [{"role": "assistant", "content": "ok"}, U("а теперь перенеси файл")])
        self.assertEqual((r["turn_new"], r["turn"]), (1, 2))                      # человек — новый ход

    def test_claude_compaction_in_one_block_with_reminder(self):
        """08.10 (живой прогон): список skills и просьба о сжатии — в ОДНОМ текстовом блоке"""
        msgs = [U("изучи скрипты"), {"role": "assistant", "content": [{"type": "tool_use", "id": "t", "name": "Read", "input": {}}]}]
        self.S.classify({"messages": msgs + [{"role": "user", "content": [{"type": "tool_result", "tool_use_id": "t", "content": "x"}]}],
                         "tools": [{"name": "Read"}]}, {}, "agent", "claude", "c4")
        one = {"role": "user", "content": [{"type": "text", "text": "<system-reminder>\nThe following skills are available…\n" + "- skill: …\n" * 600 +
                                            "</system-reminder>\nCRITICAL: Respond with TEXT ONLY.\n\nYour task is to create a detailed summary of the conversation so far"}]}
        r = self.S.classify({"messages": msgs + [one], "tools": [{"name": "Read"}]}, {}, "agent", "claude", "c4")
        self.assertEqual((r["service"], r["turn_new"]), ("compaction", 0))
        # маркер ВНУТРИ напоминания (прочитанный файл) — не служебный запрос, а обычный ход человека
        own = {"role": "user", "content": [{"type": "text", "text": "<system-reminder>файл yaml: Your task is to create a detailed summary of</system-reminder>"},
                                           {"type": "text", "text": "поправь маркеры сжатия в dispatcher.yaml"}]}
        r = self.S.classify({"messages": msgs + [{"role": "assistant", "content": "ok"}, own], "tools": [{"name": "Read"}]}, {}, "agent", "claude", "c4")
        self.assertEqual((r["service"], r["turn_new"]), (None, 1))


if __name__ == "__main__":
    unittest.main()
