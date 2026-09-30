"""Тесты B3 (оценка как совет): только новый ход, только многослотовый загруженный профиль, второй слот, в журнал advice."""
import sqlite3, time, unittest

import httpx

import tests.test_b1 as T1


def advice():
    try:
        db = sqlite3.connect(T1.B1.jdb)
        return db.execute("SELECT session, turn, model, difficulty, type, error FROM advice ORDER BY id").fetchall()
    except sqlite3.OperationalError:
        return []


def post(sid, msgs, model="omni-q6x2"):
    return httpx.post(f"{T1.U}/a/opencode/{sid}/v1/chat/completions", json={"model": model, "messages": msgs}, timeout=30)


def wait_rows(n, t=3):
    t0 = time.time()
    while time.time() - t0 < t:
        if len(advice()) >= n:
            break
        time.sleep(0.1)
    return advice()


class B3(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        T1.B1.start(running="omni-q6x2")

    @classmethod
    def tearDownClass(cls):
        for p in T1.B1.procs:
            p.terminate(); p.wait()
        T1.B1.procs = []

    def test_new_turn_rated_in_second_slot(self):
        n0 = len(advice())
        post("t1", [{"role": "user", "content": "напиши скрипт сводки CSV"}])
        rows = wait_rows(n0 + 1)
        self.assertEqual(rows[-1][1:5], (1, "omni-q6x2", 3, "write"))

    def test_continuation_not_rated(self):
        h = [{"role": "user", "content": "задача продолжения"}]
        post("t2", h); n1 = len(wait_rows(len(advice()) + 1))
        post("t2", h + [{"role": "assistant", "content": "…"}, {"role": "user", "content": "задача продолжения"}])
        time.sleep(0.5)
        self.assertEqual(len(advice()), n1)

    def test_single_slot_not_rated(self):
        httpx.get(f"http://127.0.0.1:{T1.FP}/unload")
        post("t3a", [{"role": "user", "content": "загрузить q6"}], model="omni-q6")      # теперь загружена omni-q6 (1 слот)
        n0 = len(advice())
        post("t3", [{"role": "user", "content": "новая задача на одном слоте"}], model="omni-q6")
        time.sleep(0.6)
        self.assertEqual(len(advice()), n0)


if __name__ == "__main__":
    unittest.main()
