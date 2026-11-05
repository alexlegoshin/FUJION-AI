#!/bin/bash
# Шаг 7: opencode из приватного зеркала alexlegoshin/opencode (ветка dev), сборка под Linux x64 БЕЗ AVX2 (--baseline).
set -e
D="$(dirname "$0")"
bash "$D/footprint.sh" "до шага 7"
# 7a. Bun 1.3.14 (версия из packageManager зеркала). Установщик сам выбирает baseline-сборку, если нет AVX2.
if ! ~/.bun/bin/bun --version 2>/dev/null | grep -q '^1.3.14'; then curl -fsSL https://bun.sh/install | bash -s "bun-v1.3.14" >/tmp/bun_install.log 2>&1; fi
export PATH=~/.bun/bin:$PATH
echo "bun: $(bun --version) ($(file -L ~/.bun/bin/bun | grep -o 'x86-64' | head -1)); baseline? $(bun --revision 2>/dev/null)"
bun -e 'console.log("bun жив, AVX2 не нужен:", process.arch)'
# 7b. git в Linux берёт токен у gh.exe из Windows (токен не копируется в Linux)
git config --global credential.https://github.com.helper '!"/mnt/c/Program Files/GitHub CLI/gh.exe" auth git-credential'
git config --global user.name "Alexey Legoshin"; git config --global user.email "Legoshin.AD@phystech.edu"
mkdir -p ~/src && cd ~/src
[ -d opencode ] || git clone --depth 1 --branch dev https://github.com/alexlegoshin/opencode.git
cd opencode && echo "opencode коммит: $(git log -1 --format='%h %cd %s' --date=short | cut -c1-90)"
du -sh . | sed 's/^/исходники: /'
# 7c. зависимости и сборка только под эту платформу, baseline
t0=$(date +%s)
bun install > /tmp/oc_install.log 2>&1 || { tail -20 /tmp/oc_install.log; exit 1; }
echo "bun install: $(( $(date +%s)-t0 )) с, node_modules $(du -sh node_modules | cut -f1)"
cd packages/opencode
t0=$(date +%s)
OPENCODE_VERSION=$(grep -m1 "\"version\"" package.json | grep -oE "[0-9]+.[0-9]+.[0-9]+") OPENCODE_CHANNEL=latest bun run script/build.ts --single --baseline > /tmp/oc_build.log 2>&1 || { tail -30 /tmp/oc_build.log; exit 1; }
echo "сборка: $(( $(date +%s)-t0 )) с"; ls -la dist/*/bin/ 2>/dev/null | grep -v '^total' | awk '{print $5, $9}'
BIN=dist/opencode-linux-x64-baseline/bin/opencode; echo "бинарник: $BIN"; "$BIN" --version   # glibc без AVX2; musl в Ubuntu не запускается
mkdir -p ~/.local/bin && ln -sf "$PWD/$BIN" ~/.local/bin/opencode
bash "$D/footprint.sh" "после шага 7"
