"""CUP choice persistence and error propagation without terminals, models or working databases."""
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import AsyncMock, patch

import httpx

TEST_ROOT = Path(tempfile.mkdtemp(prefix="cup-choices-"))
os.environ["CUP_DB"] = str(TEST_ROOT / "cup.db")
import web


class Choices(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.calls = []

        def upstream(request):
            payload = json.loads(request.content or b"{}")
            self.calls.append((request.url.path, payload))
            if request.url.path == "/admin/skills":
                return httpx.Response(200, json={"skills": [{"id": "common/skills/pdf", "tokens": 600}]})
            if request.url.path == "/admin/settings":
                return httpx.Response(200, json={"perms": "normal"})
            if payload.get("skills") == ["missing"]:
                return httpx.Response(400, json={"error": "unknown skill"})
            return httpx.Response(200, json={"ok": True, "pin": payload, "preloading": False})

        self.upstream = httpx.AsyncClient(transport=httpx.MockTransport(upstream))
        self.patches = [patch.object(web, "HC", self.upstream),
                        patch.object(web.paths, "DOCS", str(TEST_ROOT)),
                        patch.object(web, "open_terminal"),
                        patch.object(web, "agent_launches_one", AsyncMock(return_value={}))]
        for p in self.patches:
            p.start()
        self.terminal = web.open_terminal
        self.client = httpx.AsyncClient(transport=httpx.ASGITransport(app=web.app), base_url="http://cup")

    async def asyncTearDown(self):
        await self.client.aclose()
        await self.upstream.aclose()
        for p in reversed(self.patches):
            p.stop()

    async def start(self, skills):
        return await self.client.post("/api/agent/start", json={"agent": "opencode", "project": "Project",
                                       "profile": "auto", "pin": {"model": "omni-q4", "agent": "core", "skills": skills}})

    async def test_catalog_is_available_through_cup(self):
        r = await self.client.get("/api/d/skills")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["skills"][0]["tokens"], 600)

    async def test_rejected_launch_does_not_open_terminal_or_create_record(self):
        before = web.registry.counts()["launches"]
        r = await self.start(["missing"])
        self.assertEqual(r.status_code, 400)
        self.terminal.assert_not_called()
        self.assertEqual(web.registry.counts()["launches"], before)

    async def test_start_and_resume_preserve_skills(self):
        skills = ["common/skills/pdf"]
        r = await self.start(skills)
        self.assertEqual(r.status_code, 200)
        rid = r.json()["rid"]
        self.assertEqual(web.registry.launch(rid)["pin"]["skills"], skills)
        resumed = await self.client.post(f"/api/agent/resume/{rid}")
        self.assertEqual(resumed.status_code, 200)
        self.assertEqual(web.registry.launch(resumed.json()["rid"])["pin"]["skills"], skills)
        self.assertEqual(self.terminal.call_count, 2)

    async def test_rejected_edit_preserves_existing_choice(self):
        r = await self.start(["common/skills/pdf"])
        rid = r.json()["rid"]
        before = web.registry.launch(rid)["pin"]
        r = await self.client.post(f"/api/agent/pin/{rid}", json={"skills": ["missing"]})
        self.assertEqual(r.status_code, 400)
        self.assertEqual(web.registry.launch(rid)["pin"], before)

    async def test_skills_only_choice_is_sent_to_dispatcher(self):
        result = await web.put_pin("opencode", "skills-only", {"skills": ["common/skills/pdf"]})
        self.assertTrue(result["ok"])
        self.assertEqual(self.calls[-1][1]["skills"], ["common/skills/pdf"])


if __name__ == "__main__":
    unittest.main()
