"""Window liveness, speculative loading and unload priority without models or GPU."""
import asyncio
import importlib
import os
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

import httpx
from warmup import Leases
from guard import Guard


class LeaseTests(unittest.TestCase):
    def test_closed_or_expired_window_releases_model(self):
        now = [100.0]
        leases = Leases(ttl=75, clock=lambda: now[0])
        leases.touch("opencode:r1", "omni-q4", "omni-q4x2")
        self.assertTrue(leases.owns("omni-q4x2"))
        self.assertFalse(leases.owns("omni-q4", except_addr="opencode:r1"))
        leases.close("opencode:r1")
        self.assertFalse(leases.owns("omni-q4"))
        leases.touch("opencode:r1", "omni-q4")
        now[0] += 75
        self.assertEqual(leases.snapshot(), [])


class Warmup(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        os.environ.setdefault("DISPATCHER_TEST", "1")
        os.environ.setdefault("DISPATCHER_JOURNAL", tempfile.mktemp(suffix=".db"))
        self.app = importlib.import_module("app")
        self.events = []
        self.running = None
        self.slow = False
        self.started = asyncio.Event()
        self.finish = asyncio.Event()

        async def upstream(request):
            self.events.append((request.method, request.url.path))
            if request.url.path == "/running":
                return httpx.Response(200, json={"running": [{"model": self.running, "state": "ready"}] if self.running else []})
            if request.url.path.endswith("/props"):
                self.started.set()
                if self.slow:
                    await self.finish.wait()
                self.running = request.url.path.split("/")[2]
                return httpx.Response(200, json={"default_generation_settings": {}})
            if request.url.path.endswith("/health"):
                return httpx.Response(200 if self.running else 409, json={"ok": bool(self.running)})
            if request.url.path == "/unload":
                self.running = None
                return httpx.Response(200, json={"ok": True})
            raise AssertionError(f"Unexpected upstream call: {request.method} {request.url}")

        self.client = httpx.AsyncClient(transport=httpx.MockTransport(upstream))
        self.guard = Guard({"relief_flag": "/nonexistent/codex-test-flag"}, self.app.PROFILES)
        self.guard.fits = Mock(return_value=(True, 12000))
        self.leases = Leases()
        self.patches = [patch.object(self.app, "CLIENT", self.client), patch.object(self.app, "GUARD", self.guard),
                        patch.object(self.app, "CONS", SimpleNamespace(running=None)),
                        patch.object(self.app, "ACTIVITY", self.leases), patch.object(self.app, "LIVE", {}),
                        patch.object(self.app, "SEEN", {}), patch.object(self.app, "PRELOAD_TASKS", {}),
                        patch.object(self.app, "PRELOAD_STATE", {}), patch.object(self.app, "PINS", {}),
                        patch.object(self.app, "ADDR", {}), patch.object(self.app, "ALIAS", {}),
                        patch.object(self.app, "LAST_MODEL", {})]
        self.patches.append(patch.dict(self.app.POL, manual=True))
        for p in self.patches:
            p.start()
        self.api = httpx.AsyncClient(transport=httpx.ASGITransport(app=self.app.app), base_url="http://dispatcher")

    async def asyncTearDown(self):
        tasks = list(self.app.PRELOAD_TASKS.values())
        for t in tasks:
            t.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
        await self.api.aclose()
        await self.client.aclose()
        for p in reversed(self.patches):
            p.stop()

    async def drain(self):
        await asyncio.gather(*list(self.app.PRELOAD_TASKS.values()))

    def calls(self, suffix):
        return [x for x in self.events if x[1].endswith(suffix)]

    async def test_preload_coalesces_and_generates_no_tokens(self):
        self.assertTrue(await self.app.start_preload("omni-q4", owner="opencode:r1"))
        self.assertTrue(await self.app.start_preload("omni-q4", owner="opencode:r1"))
        await self.drain()
        self.assertEqual(len(self.calls("/props")), 1)
        self.assertFalse(any(method == "POST" for method, _ in self.events))
        self.assertEqual(sum(self.guard.active.values()), 0)

    async def test_typing_warms_but_alive_does_not_reload(self):
        body = {"agent": "opencode", "rid": "r1", "event": "alive"}
        self.assertEqual((await self.api.post("/admin/activity", json=body)).status_code, 200)
        self.assertFalse(self.calls("/props"))
        r = await self.api.post("/admin/activity", json=dict(body, event="typing"))
        self.assertTrue(r.json()["preloading"])
        await self.drain()
        self.assertEqual(self.running, "omni-q4")

    async def test_other_agent_and_x2_cache_are_not_evicted(self):
        self.running = "omni-q4x2"
        self.leases.touch("hermes:r2", "omni-q4")
        self.assertFalse(await self.app.start_preload("inkling-mini", owner="opencode:r1"))
        self.assertFalse(await self.app.start_preload("omni-q4", owner="opencode:r1"))
        self.assertFalse(self.calls("/props"))

    async def test_explicit_pair_pin_preloads_an_idle_single(self):
        self.running = "omni-q4"
        self.leases.touch("opencode:r1", "omni-q4", "omni-q4")
        self.assertFalse(await self.app.start_preload("omni-q4x2", owner="opencode:r1"))
        r = await self.api.post("/admin/pin", json={"session": "opencode:r1", "model": "omni-q4x2"})
        self.assertTrue(r.json()["preloading"])
        await self.drain()
        self.assertEqual(self.running, "omni-q4x2")
        self.assertEqual(self.calls("/props"), [("GET", "/upstream/omni-q4x2/props")])

    async def test_human_choice_can_replace_own_idle_model(self):
        self.running = "gen"
        self.leases.touch("opencode:r1", "omni-q4", "gen")
        self.assertTrue(await self.app.start_preload("omni-q4", owner="opencode:r1"))
        await self.drain()
        self.assertEqual(self.running, "omni-q4")

    async def test_memory_relief_consult_and_busy_model_block_preload(self):
        for attr in ("yielding", "pending_unload"):
            setattr(self.guard, attr, True)
            self.assertFalse(await self.app.start_preload("omni-q4"))
            setattr(self.guard, attr, False)
        with patch.object(self.guard, "relief", return_value=0):
            self.assertFalse(await self.app.start_preload("omni-q4"))
        self.app.CONS.running = 1
        self.assertFalse(await self.app.start_preload("omni-q4"))
        self.app.CONS.running = None
        self.running = "gen"
        self.guard.active["gen"] = 1
        self.assertFalse(await self.app.start_preload("omni-q4", owner="opencode:r1"))
        self.guard.active.clear()
        self.guard.fits.return_value = (False, 0)
        self.assertFalse(await self.app.start_preload("omni-q4", owner="opencode:r1"))

    async def test_hold_uses_health_only_and_stops_after_close(self):
        self.running = "omni-q4"
        self.leases.touch("opencode:r1", "omni-q4")
        self.assertTrue(await self.app.keep_model_alive())
        self.assertEqual(self.calls("/health"), [("GET", "/upstream/omni-q4/health")])
        self.assertFalse(self.calls("/props"))
        await self.api.post("/admin/activity", json={"agent": "opencode", "rid": "r1", "event": "closed"})
        self.assertFalse(await self.app.keep_model_alive())
        self.assertEqual(len(self.calls("/health")), 1)

    async def test_hold_never_reloads_unloaded_model(self):
        self.leases.touch("opencode:r1", "omni-q4")
        self.assertFalse(await self.app.keep_model_alive())
        self.assertFalse(self.calls("/health"))
        self.assertFalse(self.calls("/props"))
        self.running = "omni-q4"
        self.guard.yielding = True
        self.assertFalse(await self.app.keep_model_alive())
        self.assertFalse(self.calls("/health"))

    async def test_unload_cancels_pending_preload(self):
        self.slow = True
        self.assertTrue(await self.app.start_preload("omni-q4", owner="opencode:r1"))
        await asyncio.wait_for(self.started.wait(), 2)
        await self.app.unload_all()
        self.assertIsNone(self.running)
        self.assertEqual(self.app.PRELOAD_STATE["omni-q4"]["state"], "cancelled")
        self.assertEqual(sum(self.guard.active.values()), 0)
        self.assertFalse(self.app.PRELOAD_TASKS)

    async def test_invalid_activity_does_not_create_lease(self):
        r = await self.api.post("/admin/activity", json={"agent": "opencode", "rid": "../invalid", "event": "typing"})
        self.assertEqual(r.status_code, 400)
        self.assertEqual(self.leases.snapshot(), [])

    async def test_manual_consultant_does_not_start_from_night_schedule(self):
        self.app.CONS.force = False
        self.app.CONS.in_night = lambda: True
        self.assertFalse(self.app.consultant_requested(idle=True))
        self.app.CONS.force = True
        self.assertTrue(self.app.consultant_requested(idle=False))


if __name__ == "__main__":
    unittest.main()
