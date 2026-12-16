"""Assessment preference, working-model fallback and explicit skips using mock HTTP only."""
import importlib
import json
import os
import tempfile
import unittest
from unittest.mock import Mock, patch

import httpx
from assessment import assess

VALID = {"types": ["feature"], "complexity": 4, "note": "a small change"}
PREFERRED = {"url": "http://127.0.0.1:8131", "model": "tiny-assessor", "timeout_s": 0.2}


class Assessment(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.calls = []
        self.failure = None

        def handler(request):
            body = json.loads(request.content)
            self.calls.append((request.url.port, body["model"]))
            if request.url.port == 8131:
                if self.failure == "timeout":
                    raise httpx.ReadTimeout("test timeout", request=request)
                if self.failure == "invalid":
                    return httpx.Response(200, json={"choices": [{"message": {"content": "not JSON"}}]})
            elif self.failure == "truncated":
                return httpx.Response(200, json={"choices": [{"message": {"content": '{"types":["feature"],'}}]})
            elif self.failure == "invalid_note":
                return httpx.Response(200, json={"choices": [{"message": {"content": json.dumps(dict(VALID, note=7))}}]})
            return httpx.Response(200, json={"choices": [{"message": {"content": json.dumps(VALID)}}]})

        self.client = httpx.AsyncClient(transport=httpx.MockTransport(handler))

    async def asyncTearDown(self):
        await self.client.aclose()

    async def rate(self, **kwargs):
        return await assess(self.client, "http://127.0.0.1:8080", "omni-q4", "test request", **kwargs)

    async def test_unconfigured_assistant_uses_working_model(self):
        j, source, _, err = await self.rate()
        self.assertEqual(source, "omni-q4")
        self.assertEqual(j["complexity"], 4)
        self.assertIsNone(err)
        self.assertEqual(self.calls, [(8080, "omni-q4")])

    async def test_assistant_success_does_not_touch_working_model(self):
        j, source, _, err = await self.rate(preferred=PREFERRED)
        self.assertEqual(source, "gtx960:tiny-assessor")
        self.assertIsNotNone(j)
        self.assertIsNone(err)
        self.assertEqual(self.calls, [(8131, "tiny-assessor")])

    async def test_timeout_falls_back_once(self):
        self.failure = "timeout"
        j, source, _, err = await self.rate(preferred=PREFERRED)
        self.assertEqual(source, "omni-q4")
        self.assertIsNotNone(j)
        self.assertIsNone(err)
        self.assertEqual(self.calls, [(8131, "tiny-assessor"), (8080, "omni-q4")])

    async def test_invalid_assistant_output_falls_back(self):
        self.failure = "invalid"
        j, source, _, err = await self.rate(preferred=PREFERRED)
        self.assertEqual(source, "omni-q4")
        self.assertIsNotNone(j)
        self.assertIsNone(err)
        self.assertEqual(len(self.calls), 2)

    async def test_truncated_working_model_assessment_is_recorded_without_retry(self):
        self.failure = "truncated"
        j, source, _, err = await self.rate()
        self.assertIsNone(j)
        self.assertEqual(source, "omni-q4")
        self.assertEqual(err, "некорректный JSON оценки")
        self.assertEqual(self.calls, [(8080, "omni-q4")])

    async def test_invalid_optional_note_does_not_discard_assessment(self):
        self.failure = "invalid_note"
        j, _, _, err = await self.rate()
        self.assertEqual(j["complexity"], 4)
        self.assertEqual(j["note"], "")
        self.assertIsNone(err)

    async def test_disabled_fallback_is_an_explicit_skip(self):
        self.failure = "timeout"
        j, source, _, err = await self.rate(preferred=PREFERRED, fallback_self=False)
        self.assertIsNone(j)
        self.assertIsNone(source)
        self.assertIn("пропущена", err)
        self.assertEqual(self.calls, [(8131, "tiny-assessor")])

    async def test_busy_working_model_is_not_reloaded_for_assessment(self):
        j, source, _, err = await self.rate(allow_self=False, skip_reason="пропущена: другая модель занята")
        self.assertIsNone(j)
        self.assertIsNone(source)
        self.assertIn("занята", err)
        self.assertEqual(self.calls, [])

    async def test_assistant_configuration_cannot_send_project_data_off_machine(self):
        j, source, _, err = await self.rate(preferred=dict(PREFERRED, url="https://example.com"))
        self.assertEqual(source, "omni-q4")
        self.assertIsNotNone(j)
        self.assertIsNone(err)
        self.assertEqual(self.calls, [(8080, "omni-q4")])

    async def test_disabled_assessment_is_recorded_not_left_pending(self):
        with patch.dict(os.environ, {"DISPATCHER_TEST": "1", "DISPATCHER_JOURNAL": tempfile.mktemp(suffix=".db")}):
            app = importlib.import_module("app")
        rows = Mock()
        with patch.object(app, "STEPS", rows), patch.dict(app.CFG, steps={"triage": False}):
            await app.step_prelude(5, "omni-q4", "test request", None, None)
        self.assertIsNone(rows.set_triage.call_args.args[2])
        self.assertIn("выключена", rows.set_triage.call_args.args[4])


if __name__ == "__main__":
    unittest.main()
