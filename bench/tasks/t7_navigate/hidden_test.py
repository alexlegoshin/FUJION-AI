import hashlib, importlib, os, subprocess, sys, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
DECOYS = {'weatherapp/http/retry.py': '02ed6540c23080093382790081fa09e42fc94c398d5045e20ca8e87bdf532152', 'weatherapp/cache/memory.py': 'a5a56ef2add62969833780e4fbe93064381ea68a43b3edc21738cb9717a5f1c3', 'weatherapp/plugins/poller.py': 'c39a080d922a5031b2d39a895627975032330be5506b60ca3bae941304cade23', 'weatherapp/services/forecast.py': 'd3f48b5dac4ea0359404cbc8b36ed0525189ccb0b1165041f166214fa99cb3d2', 'weatherapp/cli.py': '02b558d51e102fdb6811718a3952a9ecca8f1e567b24bd5e18f7d67c3b688e41'}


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
