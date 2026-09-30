import unittest

from weatherapp.cache.memory import MemoryCache


class T(unittest.TestCase):
    def test_put_get(self):
        c = MemoryCache(5); c.put("a", 1)
        self.assertEqual(c.get("a"), 1)
