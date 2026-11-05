#!/bin/bash
# N4: uv (официальный установщик astral.sh) + hermes-agent из зеркала в ~/venvs/hermes.
set -e
command -v uv >/dev/null || [ -x ~/.local/bin/uv ] || curl -LsSf https://astral.sh/uv/install.sh | sh >/tmp/uv_install.log 2>&1
export PATH=~/.local/bin:$PATH; uv --version
[ -d ~/venvs/hermes ] || uv venv -q ~/venvs/hermes --python 3.12
t0=$(date +%s); VIRTUAL_ENV=~/venvs/hermes uv pip install -q -e ~/src/hermes-agent > /tmp/hermes_install.log 2>&1 || { tail -15 /tmp/hermes_install.log; exit 1; }
echo "hermes поставлен за $(( $(date +%s)-t0 )) с, venv $(du -sh ~/venvs/hermes | cut -f1)"
~/venvs/hermes/bin/hermes --help 2>&1 | head -30
