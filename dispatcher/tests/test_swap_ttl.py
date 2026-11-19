"""Optional installed llama-swap acceptance with an HTTP stub, an isolated HOME and a two-second TTL."""
import os
from pathlib import Path
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import unittest

import httpx
import yaml


class SwapTTL(unittest.TestCase):
    @unittest.skipUnless(shutil.which("llama-swap"), "installed llama-swap is not available")
    def test_real_ttl_and_health_do_not_reload(self):
        root = Path(tempfile.mkdtemp(prefix="swap-ttl-test-"))
        selected = None
        for port in range(8110, 8170):
            probes = []
            try:
                for p in (port, port + 1, port + 2):
                    sock = socket.socket()
                    probes.append(sock)
                    sock.bind(("127.0.0.1", p))
                selected = port
                break
            except OSError:
                continue
            finally:
                for sock in probes:
                    sock.close()
        self.assertIsNotNone(selected, "no free local test ports")
        config = yaml.safe_load((Path(__file__).parents[2] / "models" / "llama-swap.yaml").read_text())
        config = {"healthCheckTimeout": 10, "startPort": selected + 1, "upstream": config["upstream"],
                  "models": {"toy": {"cmd": f"{sys.executable} {Path(__file__).with_name('fake_model_http.py')} --port ${{PORT}}", "ttl": 2}}}
        (root / "config.yaml").write_text(yaml.safe_dump(config))
        env = dict(os.environ, HOME=str(root), XDG_CONFIG_HOME=str(root / "config"),
                   XDG_DATA_HOME=str(root / "data"), XDG_CACHE_HOME=str(root / "cache"))
        with (root / "swap.log").open("w") as log:
            process = subprocess.Popen([shutil.which("llama-swap"), "-config", str(root / "config.yaml"),
                                        "-listen", f"127.0.0.1:{selected}"], cwd=root, env=env, stdout=log, stderr=log)
            client = httpx.Client(base_url=f"http://127.0.0.1:{selected}", timeout=15)
            try:
                deadline = time.monotonic() + 10
                while True:
                    try:
                        client.get("/health").raise_for_status()
                        break
                    except httpx.HTTPError:
                        if process.poll() is not None or time.monotonic() >= deadline:
                            self.fail((root / "swap.log").read_text())
                        time.sleep(0.1)
                client.get("/upstream/toy/props").raise_for_status()
                end = time.monotonic() + 3.2
                while time.monotonic() < end:
                    client.get("/upstream/toy/health").raise_for_status()
                    self.assertTrue(client.get("/running").json()["running"])
                    time.sleep(0.3)
                deadline = time.monotonic() + 6
                while client.get("/running").json()["running"] and time.monotonic() < deadline:
                    time.sleep(0.2)
                self.assertFalse(client.get("/running").json()["running"], (root / "swap.log").read_text())
                self.assertEqual(client.get("/upstream/toy/health").status_code, 409)
                self.assertFalse(client.get("/running").json()["running"])
                client.get("/upstream/toy/props").raise_for_status()
                client.get("/unload").raise_for_status()
                self.assertEqual(client.get("/upstream/toy/health").status_code, 409)
                self.assertFalse(client.get("/running").json()["running"])
            finally:
                client.close()
                process.terminate()
                process.wait(timeout=15)
