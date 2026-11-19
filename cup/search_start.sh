#!/bin/bash
# Private settings and environment live on D:, independently of the CUP environment.
set -eu
ROOT=${FUJION_SEARX_ROOT:-/mnt/d/FUJION/SearXNG}
if curl -sf -m 2 http://127.0.0.1:8137/ >/dev/null; then exit 0; fi
[ -x "$ROOT/.venv/bin/python" ] || { echo "SearXNG missing: $ROOT" >&2; exit 1; }
ROOT="$ROOT" "$ROOT/.venv/bin/python" - <<'PY'
import os, secrets
from pathlib import Path
import yaml
r = Path(os.environ['ROOT'])
p = r / 'fujion-settings.yml'
if not p.exists():
    p.write_text(yaml.safe_dump({'use_default_settings': {'engines': {'keep_only': ['bing', 'duckduckgo', 'brave']}},
        'engines': [{'name': 'bing', 'disabled': False}, {'name': 'duckduckgo', 'disabled': True}, {'name': 'brave', 'disabled': True}],
        'server': {'bind_address': '127.0.0.1', 'port': 8137, 'secret_key': secrets.token_hex(32), 'limiter': False, 'image_proxy': False},
        'search': {'formats': ['html', 'json']}, 'outgoing': {'request_timeout': 8.0},
        'ui': {'static_use_hash': True}}, sort_keys=False))
PY
export SEARXNG_SETTINGS_PATH="$ROOT/fujion-settings.yml"
cd "$ROOT"
exec "$ROOT/.venv/bin/python" -m searx.webapp
