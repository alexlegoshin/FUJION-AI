#!/bin/bash
# Этап 2, разведка: кто ссылается на старые пути. Только чтение.
P='src/llama\.cpp|models-c|bench_ws|/home/phoenix/models/|~/models/|\$HOME/models/'
echo "== ~/fujion (без agents/)"; grep -rnE "$P" ~/fujion --exclude-dir=agents --exclude-dir=results --exclude-dir=.git 2>/dev/null | cut -c1-200
echo "== система"; grep -rlE "$P" /etc/systemd/system /usr/local/bin /usr/local/sbin /etc/profile.d /etc/sudoers.d ~/.bashrc ~/.profile ~/.config 2>/dev/null
echo "== ссылки в домашней"; find ~ -maxdepth 2 -type l -printf '  %p -> %l\n' 2>/dev/null | grep -v '/\.cache/'
echo "== RUNPATH"; readelf -d ~/engines/llama.cpp/build/bin/llama-server | grep -iE 'runpath|rpath'
echo "== сборка: шаг установки"; cat ~/fujion/wsl/install/03_llama_cpp_build.sh
echo "== git внутри репо"; find ~/fujion -name .git -maxdepth 4 -printf '  %p\n'
for d in ~/fujion/agents/* ~/fujion/skills/common; do [ -d $d/.git ] && echo "  $(basename $d): $(git -C $d remote get-url origin 2>/dev/null) $(git -C $d rev-parse --short HEAD) $(git -C $d status --porcelain | wc -l) изменений"; done
echo "== размеры (без игнора)"; du -sh ~/fujion/agents/* ~/fujion/skills/common ~/fujion/bench 2>/dev/null
echo "== крупные файлы > 5 МБ вне node_modules/.venv/.git/dist"; find ~/fujion -type f -size +5M -not -path '*/node_modules/*' -not -path '*/.venv/*' -not -path '*/.git/*' -not -path '*/dist/*' -printf '  %s %p\n' | sort -rn | head -20
echo "== ~ верхний уровень"; ls -la ~ | grep -v '^total'
