"""Три варианта канала самоотчёта (ТЗ §16, B6): none — escalate нет; free — принимается сразу. earned — в test_b5."""
import json, os, tempfile, unittest

import httpx, yaml

import tests.test_b1 as T1

D = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TOOLS = [{"type": "function", "function": {"name": "bash", "parameters": {"type": "object"}}}]


def start_mode(mode):
    c = yaml.safe_load(open(os.path.join(D, "dispatcher.yaml")))
    c["escalation"]["mode"] = mode
    p = tempfile.mktemp(suffix=".yaml")
    with open(p, "w") as f:
        yaml.safe_dump(c, f, allow_unicode=True)
    T1.B1.start(config=p)


def stop():
    for p in T1.B1.procs:
        p.terminate(); p.wait()
    T1.B1.procs = []
    os.environ.pop("DISPATCHER_CONFIG", None)


def post(sid, text):
    return httpx.post(f"{T1.U}/a/opencode/{sid}/v1/chat/completions",
                      json={"model": "omni-q6", "tools": json.loads(json.dumps(TOOLS)), "messages": [{"role": "user", "content": text}]}, timeout=60)


def last_start():
    return [e for e in httpx.get(f"http://127.0.0.1:{T1.FP}/_events").json() if e[0] == "start"][-1]


class ModeNone(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        start_mode("none")

    @classmethod
    def tearDownClass(cls):
        stop()

    def test_no_escalate_tool(self):
        post("n1", "x")
        self.assertEqual(last_start()[3]["tools"], ["bash"])


class ModeFree(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        start_mode("free")

    @classmethod
    def tearDownClass(cls):
        stop()

    def test_escalate_accepted_immediately(self):
        n0 = len(httpx.get(f"http://127.0.0.1:{T1.FP}/_events").json())
        r = post("f1", "FAKE_ESCALATE сразу")
        seq = [(e[1], e[3].get("think")) for e in httpx.get(f"http://127.0.0.1:{T1.FP}/_events").json()[n0:] if e[0] == "start"]
        # фальшивая модель зовёт escalate снова и снова — каждый раз принимается сразу: q6 → q6+рассуждение → генералист
        self.assertEqual(seq, [("omni-q6", False), ("omni-q4", True), ("omni-q6", True)])   # пролёты (01.10 вечер)
        self.assertNotIn("escalate", json.dumps(r.json()["choices"][0]["message"], ensure_ascii=False))


if __name__ == "__main__":
    unittest.main()
