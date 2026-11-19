"""Task assessment: optional local GTX 960 server, then the working model, then an explicit skip."""
import time
from urllib.parse import urlsplit

from steps import triage


def local_server(url):
    if not isinstance(url, str):
        return False
    try:
        p = urlsplit(url)
        return (p.scheme in ("http", "https") and p.hostname in ("127.0.0.1", "localhost", "::1")
                and not p.username and not p.password and not p.query and not p.fragment and p.path in ("", "/"))
    except (TypeError, ValueError):
        return False


async def assess(client, upstream, model, user, prev=None, project=None, timeout=120,
                 preferred=None, fallback_self=True, allow_self=True, skip_reason=None):
    preferred = preferred if isinstance(preferred, dict) else {}
    elapsed, failed = 0, None
    if preferred.get("url"):
        if local_server(preferred["url"]) and isinstance(preferred.get("model"), str) and preferred["model"].strip():
            t0 = time.monotonic()
            try:
                budget = min(10, max(0.1, float(preferred.get("timeout_s", 2))))
                j, ms, failed = await triage(client, preferred["url"].rstrip("/"), preferred["model"], user, prev, project, budget)
                elapsed += ms
                if j:
                    return j, "gtx960:" + preferred["model"], elapsed, None
            except Exception as e:
                elapsed += round((time.monotonic() - t0) * 1000)
                failed = type(e).__name__
        else:
            failed = "некорректные настройки локальной вспомогательной модели"
    if not fallback_self or not allow_self or not model:
        reason = skip_reason or ("пропущена: оценка рабочей моделью отключена" if not fallback_self else "пропущена: рабочая модель недоступна")
        return None, None, elapsed, reason
    j, ms, err = await triage(client, upstream, model, user, prev, project, timeout)
    if not j and failed:
        err = f"вспомогательная модель: {failed}; рабочая модель: {err}"
    return j, model, elapsed + ms, err
