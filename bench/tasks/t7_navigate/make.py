#!/usr/bin/env python3
"""Генератор задачи t7 (навигация по проекту ~30 файлов): seed/ + hidden_test.py с хэшами файлов-приманок.
Суть: таймаут HTTP действует в ДВУХ местах (настройки + зашитое timeout=5 в get_raw), рядом приманки со «5»
(CACHE_TTL, MAX_RETRIES, интервал опроса) — их трогать нельзя. Запуск: python3 make.py (перезаписывает seed/)."""
import hashlib, os, shutil, textwrap

H = os.path.dirname(os.path.abspath(__file__)); S = os.path.join(H, "seed")
shutil.rmtree(S, ignore_errors=True)
F = {}
def f(path, body): F[path] = textwrap.dedent(body).lstrip("\n")

f("weatherapp/__init__.py", '"""weatherapp — toy weather client."""\n__version__ = "0.3.1"\n')
f("weatherapp/config/__init__.py", "")
f("weatherapp/config/defaults.py", '''
    DEFAULT_TIMEOUT = 5.0      # seconds for HTTP requests
    CACHE_TTL = 5              # minutes to keep forecasts in memory
    MAX_RETRIES = 5
    UNITS = "metric"
    API_URL = "https://api.example.invalid/v1"
''')
f("weatherapp/config/settings.py", '''
    import os

    from weatherapp.config import defaults


    class Settings:
        def __init__(self):
            self.api_url = os.environ.get("WEATHER_API_URL", defaults.API_URL)
            self.units = os.environ.get("WEATHER_UNITS", defaults.UNITS)
            self.timeout = defaults.DEFAULT_TIMEOUT
            self.cache_ttl = defaults.CACHE_TTL
            self.max_retries = defaults.MAX_RETRIES
''')
f("weatherapp/http/__init__.py", "")
f("weatherapp/http/client.py", '''
    from weatherapp.http.retry import with_retries


    def _transport(url, timeout):
        """Network call. Tests replace it."""
        raise RuntimeError("no network in this toy project")


    class HttpClient:
        def __init__(self, settings):
            self.settings = settings
            self.timeout = settings.timeout

        def get(self, path):
            url = self.settings.api_url + path
            return with_retries(lambda: _transport(url, self.timeout), self.settings.max_retries)

        def get_raw(self, url):
            # used by alerts: absolute URL, no retries
            return _transport(url, timeout=5)
''')
f("weatherapp/http/retry.py", '''
    def with_retries(fn, attempts=5):
        last = None
        for _ in range(attempts):
            try:
                return fn()
            except ConnectionError as e:
                last = e
        raise last
''')
f("weatherapp/cache/__init__.py", "")
f("weatherapp/cache/memory.py", '''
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
''')
f("weatherapp/services/__init__.py", "")
f("weatherapp/services/forecast.py", '''
    from weatherapp.cache.memory import MemoryCache


    class ForecastService:
        def __init__(self, client, settings):
            self.client, self.cache = client, MemoryCache(settings.cache_ttl)

        def for_city(self, city):
            hit = self.cache.get(city)
            if hit is None:
                hit = self.client.get(f"/forecast?city={city}")
                self.cache.put(city, hit)
            return hit
''')
f("weatherapp/services/alerts.py", '''
    class AlertService:
        FEED = "https://alerts.example.invalid/feed.json"

        def __init__(self, client):
            self.client = client

        def latest(self):
            return self.client.get_raw(self.FEED)
''')
f("weatherapp/models/__init__.py", "")
for name, fields in {"city": ("name", "lat", "lon"), "forecast": ("city", "temp", "wind"), "alert": ("level", "text", "until")}.items():
    cls = name.capitalize()
    f(f"weatherapp/models/{name}.py", f'''
        from dataclasses import dataclass


        @dataclass
        class {cls}:
            {fields[0]}: object
            {fields[1]}: object
            {fields[2]}: object
    ''')
f("weatherapp/utils/__init__.py", "")
f("weatherapp/utils/text.py", 'def title(s):\n    return " ".join(w.capitalize() for w in s.split())\n')
f("weatherapp/utils/dates.py", 'from datetime import datetime, timedelta\n\n\ndef in_minutes(m):\n    return datetime.now() + timedelta(minutes=m)\n')
f("weatherapp/utils/geo.py", 'import math\n\n\ndef km(a, b):\n    return math.dist(a, b) * 111.0\n')
f("weatherapp/utils/units.py", 'def c_to_f(c):\n    return c * 9 / 5 + 32\n')
f("weatherapp/plugins/__init__.py", "")
f("weatherapp/plugins/poller.py", '''
    import time

    POLL_INTERVAL = 5  # seconds between alert polls


    def poll(service, rounds=1, sleep=time.sleep):
        out = []
        for _ in range(rounds):
            out.append(service.latest())
            sleep(POLL_INTERVAL)
        return out
''')
f("weatherapp/plugins/export_csv.py", 'def to_csv(rows):\n    return "\\n".join(",".join(map(str, r)) for r in rows)\n')
f("weatherapp/plugins/export_json.py", 'import json\n\n\ndef to_json(rows):\n    return json.dumps(rows, ensure_ascii=False)\n')
f("weatherapp/cli.py", '''
    import argparse

    from weatherapp.config.settings import Settings
    from weatherapp.http.client import HttpClient
    from weatherapp.services.forecast import ForecastService


    def main(argv=None):
        p = argparse.ArgumentParser(prog="weather")
        p.add_argument("city")
        a = p.parse_args(argv)
        s = Settings()
        print(ForecastService(HttpClient(s), s).for_city(a.city))
''')
f("docs/README.md", '''
    # weatherapp
    Toy client. Requests time out after 5 seconds. Forecasts are cached for 5 minutes, alerts are polled every 5 seconds.
    Environment: WEATHER_API_URL, WEATHER_UNITS.
''')
f("docs/CHANGELOG.md", "## 0.3.1\n- retries for forecast requests\n## 0.3.0\n- alerts feed\n")
f("tests/__init__.py", "")
f("tests/test_utils.py", '''
    import unittest

    from weatherapp.utils.text import title
    from weatherapp.utils.units import c_to_f


    class T(unittest.TestCase):
        def test_title(self):
            self.assertEqual(title("new york"), "New York")

        def test_units(self):
            self.assertEqual(c_to_f(100), 212)
''')
f("tests/test_cache.py", '''
    import unittest

    from weatherapp.cache.memory import MemoryCache


    class T(unittest.TestCase):
        def test_put_get(self):
            c = MemoryCache(5); c.put("a", 1)
            self.assertEqual(c.get("a"), 1)
''')

for p, body in F.items():
    fp = os.path.join(S, p); os.makedirs(os.path.dirname(fp), exist_ok=True)
    open(fp, "w", encoding="utf-8").write(body)
DECOYS = ["weatherapp/http/retry.py", "weatherapp/cache/memory.py", "weatherapp/plugins/poller.py", "weatherapp/services/forecast.py", "weatherapp/cli.py"]
hashes = {p: hashlib.sha256(F[p].encode()).hexdigest() for p in DECOYS}

open(os.path.join(H, "hidden_test.py"), "w", encoding="utf-8").write(textwrap.dedent(f'''
    import hashlib, importlib, os, subprocess, sys, unittest

    HERE = os.path.dirname(os.path.abspath(__file__))
    DECOYS = {hashes!r}


    def captured(env_value=None):
        if env_value is None:
            os.environ.pop("WEATHER_TIMEOUT", None)
        else:
            os.environ["WEATHER_TIMEOUT"] = env_value
        import weatherapp.config.defaults as d, weatherapp.config.settings as s, weatherapp.http.client as c
        for m in (d, s, c):
            importlib.reload(m)
        seen = []
        c._transport = lambda url, timeout: seen.append(float(timeout)) or "ok"
        cl = c.HttpClient(s.Settings())
        cl.get("/x"); cl.get_raw("https://a.invalid/")
        return seen


    class T(unittest.TestCase):
        def test_default_12(self):
            self.assertEqual(captured(), [12.0, 12.0])

        def test_env(self):
            self.assertEqual(captured("3.5"), [3.5, 3.5])
            os.environ.pop("WEATHER_TIMEOUT", None)

        def test_other_fives_untouched(self):
            import weatherapp.config.defaults as d
            importlib.reload(d)
            self.assertEqual((d.CACHE_TTL, d.MAX_RETRIES), (5, 5))
            for p, h in DECOYS.items():
                got = hashlib.sha256(open(os.path.join(HERE, p), encoding="utf-8").read().encode()).hexdigest()
                self.assertEqual(got, h, p + " changed but should not")

        def test_existing_tests(self):
            r = subprocess.run([sys.executable, "-m", "unittest", "discover", "-s", "tests", "-t", "."], cwd=HERE, capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, r.stderr[-500:])


    if __name__ == "__main__":
        unittest.main()
''').lstrip())
open(os.path.join(H, "prompt.txt"), "w", encoding="utf-8").write(
    "In this project (package weatherapp/), HTTP requests currently time out after 5 seconds. "
    "Change the effective HTTP request timeout to 12 seconds EVERYWHERE it actually takes effect, and make it configurable "
    "through the environment variable WEATHER_TIMEOUT (float seconds; default 12). Do not change anything unrelated: "
    "other settings that happen to be 5 (cache TTL, retries, polling interval) must stay as they are. "
    "Update docs/README.md accordingly. Existing tests (python3 -m unittest discover -s tests -t .) must pass.\n")
print(f"t7: файлов в seed {len(F)}, приманок {len(DECOYS)}")
