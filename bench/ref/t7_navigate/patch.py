"""Эталон t7: правит копию seed на месте (cwd = рабочая папка)."""
import re

p = "weatherapp/config/defaults.py"
s = open(p).read().replace("DEFAULT_TIMEOUT = 5.0      # seconds for HTTP requests", "DEFAULT_TIMEOUT = 12.0     # seconds for HTTP requests (env WEATHER_TIMEOUT)")
open(p, "w").write(s)
p = "weatherapp/config/settings.py"
s = open(p).read().replace("self.timeout = defaults.DEFAULT_TIMEOUT", 'self.timeout = float(os.environ.get("WEATHER_TIMEOUT", defaults.DEFAULT_TIMEOUT))')
open(p, "w").write(s)
p = "weatherapp/http/client.py"
s = open(p).read().replace("return _transport(url, timeout=5)", "return _transport(url, timeout=self.timeout)")
open(p, "w").write(s)
p = "docs/README.md"
s = open(p).read().replace("Requests time out after 5 seconds.", "Requests time out after 12 seconds (WEATHER_TIMEOUT).")
open(p, "w").write(s)
