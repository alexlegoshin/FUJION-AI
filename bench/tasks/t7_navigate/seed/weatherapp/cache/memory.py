import time


class MemoryCache:
    def __init__(self, ttl_minutes=5):
        self.ttl = ttl_minutes * 60
        self.data = {}

    def get(self, k):
        v = self.data.get(k)
        if v and time.time() - v[1] < self.ttl:
            return v[0]
        return None

    def put(self, k, val):
        self.data[k] = (val, time.time())
