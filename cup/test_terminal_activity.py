"""POSIX terminal relay acceptance: keys, resize and exit status, without a real agent or model."""
import os
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import pty
import select
import signal
import subprocess
import sys
import termios
import time
import threading
import unittest


class Terminal(unittest.TestCase):
    def test_input_resize_and_exit_code_survive_relay(self):
        events, typed = [], threading.Event()

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                events.append(body)
                if body["event"] == "typing":
                    typed.set()
                self.send_response(200)
                self.end_headers()
                self.wfile.write(b'{"ok": true}')

            def log_message(self, *_):
                pass

        server = None
        for port in range(8110, 8180):
            try:
                server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
                break
            except OSError:
                continue
        self.assertIsNotNone(server, "no free local test port")
        worker = threading.Thread(target=server.serve_forever, daemon=True)
        worker.start()
        master, slave = pty.openpty()
        termios.tcsetwinsize(slave, (33, 99))
        child = ("import sys,termios; print('READY',flush=True); "
                 "line=sys.stdin.readline().strip(); print('RECEIVED:'+line,flush=True); "
                 "print('SIZE:'+str(termios.tcgetwinsize(0)),flush=True); sys.stdin.readline(); sys.exit(7)")
        env = dict(os.environ, FUJION_ACTIVITY_URL=f"http://127.0.0.1:{server.server_port}")
        process = subprocess.Popen([sys.executable, str(Path(__file__).with_name("terminal_activity.py")),
                                    "opencode", "test-window", "--", sys.executable, "-u", "-c", child],
                                   stdin=slave, stdout=slave, stderr=slave, env=env, start_new_session=True)
        os.close(slave)
        output = bytearray()

        def until(marker, timeout=5):
            end = time.monotonic() + timeout
            while marker not in output and time.monotonic() < end:
                if select.select([master], [], [], 0.1)[0]:
                    try:
                        output.extend(os.read(master, 65536))
                    except OSError:
                        break
            self.assertIn(marker, output, output.decode(errors="replace"))

        try:
            until(b"READY")
            termios.tcsetwinsize(master, (41, 110))
            os.kill(process.pid, signal.SIGWINCH)
            os.write(master, b"a typed message\n")
            until(b"SIZE:(41, 110)")
            self.assertIn(b"RECEIVED:a typed message", output)
            self.assertTrue(typed.wait(timeout=2), events)
            os.write(master, b"finish\n")
            self.assertEqual(process.wait(timeout=5), 7)
            self.assertTrue(any(x["event"] == "closed" for x in events))
            self.assertTrue(all(set(x) == {"agent", "rid", "event"} for x in events))
            self.assertNotIn("a typed message", json.dumps(events))
        finally:
            if process.poll() is None:
                process.terminate()
                process.wait(timeout=5)
            os.close(master)
            server.shutdown()
            server.server_close()
            worker.join(timeout=2)


if __name__ == "__main__":
    unittest.main()
