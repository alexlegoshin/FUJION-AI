import os

from weatherapp.config import defaults


class Settings:
    def __init__(self):
        self.api_url = os.environ.get("WEATHER_API_URL", defaults.API_URL)
        self.units = os.environ.get("WEATHER_UNITS", defaults.UNITS)
        self.timeout = defaults.DEFAULT_TIMEOUT
        self.cache_ttl = defaults.CACHE_TTL
        self.max_retries = defaults.MAX_RETRIES
