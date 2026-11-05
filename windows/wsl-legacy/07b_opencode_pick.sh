#!/bin/bash
cd ~/src/opencode/packages/opencode
grep -m1 -E '^\s*(sed|echo)' /dev/null
for b in dist/*/bin/opencode; do printf '%-55s ' "$b"; "$b" --version 2>&1 | head -1; done
B=dist/opencode-linux-x64-baseline/bin/opencode
if "$B" --version >/dev/null 2>&1; then
  mkdir -p ~/.local/bin && ln -sf "$PWD/$B" ~/.local/bin/opencode
  echo "ссылка: $(readlink -f ~/.local/bin/opencode)"; ~/.local/bin/opencode --version
  grep -c avx2 /proc/cpuinfo | sed 's/^/avx2 в cpuinfo: /'
fi
bash "/mnt/e/Documents/Claude Code/_outside/wsl/footprint.sh" "после шага 7"
