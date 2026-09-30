import json
import os
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

from kv import KVStore

HERE = os.path.dirname(os.path.abspath(__file__))


class Clock:
    def __init__(self):
        self.t = 1000.0

    def __call__(self):
        return self.t


class T(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp(); self.p = os.path.join(self.d, "db.json"); self.c = Clock()

    def test_basic(self):
        s = KVStore(self.p, now=self.c)
        s.set("a", 1); s.set("b", {"x": [1, 2]})
        self.assertEqual(s.get("a"), 1); self.assertEqual(s.get("b"), {"x": [1, 2]}); self.assertEqual(s.get("zz", "dflt"), "dflt")
        self.assertEqual(s.keys(), ["a", "b"])

    def test_ttl(self):
        s = KVStore(self.p, now=self.c)
        s.set("t", "v", ttl=10); s.set("f", "v")
        self.c.t += 9.9; self.assertEqual(s.get("t"), "v")
        self.c.t += 0.2; self.assertIsNone(s.get("t")); self.assertEqual(s.keys(), ["f"])
        self.assertEqual(s.purge(), 1); self.assertEqual(s.purge(), 0)

    def test_delete(self):
        s = KVStore(self.p, now=self.c)
        s.set("a", 1, ttl=5)
        self.assertTrue(s.delete("a")); self.assertFalse(s.delete("a"))
        s.set("b", 1, ttl=5); self.c.t += 6
        self.assertFalse(s.delete("b"))

    def test_persist_and_expire_on_load(self):
        s = KVStore(self.p, now=self.c)
        s.set("keep", [1]); s.set("gone", 2, ttl=1)
        self.c.t += 5
        s2 = KVStore(self.p, now=self.c)
        self.assertEqual(s2.keys(), ["keep"]); self.assertEqual(s2.get("keep"), [1])

    def test_file_is_json_after_each_change(self):
        s = KVStore(self.p, now=self.c)
        s.set("a", 1)
        json.load(open(self.p))
        s.delete("a")
        json.load(open(self.p))

    def test_atomic_replace(self):
        s = KVStore(self.p, now=self.c)
        s.set("a", 1)
        with mock.patch("os.replace", side_effect=OSError("disk full")):
            with self.assertRaises(OSError):
                s.set("b", 2)
        s2 = KVStore(self.p, now=self.c)
        self.assertEqual(s2.get("a"), 1)     # старый файл цел

    def test_invalid_json(self):
        open(self.p, "w").write("{broken")
        with self.assertRaises(ValueError):
            KVStore(self.p, now=self.c)
        self.assertEqual(open(self.p).read(), "{broken")

    def test_missing_file(self):
        self.assertEqual(KVStore(os.path.join(self.d, "new.json"), now=self.c).keys(), [])

    def cli(self, *a):
        return subprocess.run([sys.executable, os.path.join(HERE, "kv.py"), "--db", self.p, *a], capture_output=True, text=True)

    def test_cli(self):
        self.assertEqual(self.cli("set", "k", "hello").returncode, 0)
        r = self.cli("get", "k"); self.assertEqual((r.returncode, r.stdout.strip()), (0, "hello"))
        self.assertEqual(self.cli("get", "nope").returncode, 1)
        self.cli("set", "a", "1")
        self.assertEqual(self.cli("keys").stdout.split(), ["a", "k"])
        self.assertEqual(self.cli("del", "a").returncode, 0); self.assertEqual(self.cli("del", "a").returncode, 1)

    def test_cli_ttl(self):
        self.cli("set", "x", "y", "--ttl", "0.001")
        import time; time.sleep(0.05)
        self.assertEqual(self.cli("get", "x").returncode, 1)


if __name__ == "__main__":
    unittest.main()
