#!/bin/bash
cd ~/src
echo "===== hermes: pyproject scripts / python"; grep -nE '^\[project\.scripts\]' -A6 hermes-agent/pyproject.toml; grep -nE 'requires-python' hermes-agent/pyproject.toml
echo "--- cli-config (провайдер):"; grep -nE 'base_url|provider|model:|api_key' hermes-agent/cli-config.yaml.example | head -12 | cut -c1-150
echo "--- неинтерактивный запуск:"; grep -rnoE 'hermes (chat|-q|--query|run|exec)[^`"]{0,40}' hermes-agent/README.md hermes-agent/docs 2>/dev/null | head -5 | cut -c1-150
echo "===== kimi: engines / bin / провайдер"; grep -nE '"(bin|packageManager|engines)"' -A3 kimi-code/package.json | head -12
ls kimi-code/apps kimi-code/packages 2>/dev/null | tr '\n' ' '; echo
grep -rnoE '(base_url|baseUrl|base-url|OPENAI_BASE_URL|KIMI_BASE_URL|MOONSHOT_BASE_URL)[^,;]{0,60}' kimi-code/docs 2>/dev/null | head -6 | cut -c1-160
echo "===== prime: провайдер"; grep -rnoE '(base_url|OPENAI_BASE_URL|api_base|--base-url)[^,;]{0,60}' prime-agent/README.md prime-agent/docs 2>/dev/null | head -5 | cut -c1-160
echo "===== bun/node/pnpm/cargo в WSL:"; for c in bun node pnpm npm cargo uv; do printf '%s: ' $c; (command -v $c || ls ~/.bun/bin/$c 2>/dev/null || echo нет) | head -1; done
