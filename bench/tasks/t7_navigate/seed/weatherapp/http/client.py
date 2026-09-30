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
