#!/bin/bash
# тест LD_PRELOAD-корзины на настоящем F: (drvfs). Запуск: bash test_trashshim.sh. Папка теста — F:\Documents\_trashtest (уберётся в Корзину Windows руками)
set -u
cd "$(dirname "$0")" && bash build_trashshim.sh >/dev/null
R=/mnt/f/Documents/_trashtest; rm -rf "$R"; mkdir -p "$R/sub" "$R/.git" && cd "$R"
S=$(mktemp); echo '{"mode": "auto", "perms": "light", "v": 2}' > "$S"
export LD_PRELOAD=/home/phoenix/fujion/sandbox/lib/libfujiontrash.so FUJION_TRASH_ROOTS="$R:/mnt/f/Documents" FUJION_TRASH_STAMP=T1 FUJION_SETTINGS="$S"
ok=0; bad=0; chk() { if eval "$2"; then echo "  ✓ $1"; ok=$((ok+1)); else echo "  ✗ $1"; bad=$((bad+1)); fi; }
echo данные > a.txt; python3 -c "import os; os.remove('a.txt')"
chk "python os.remove → корзина" "[ ! -e a.txt ] && [ -f .fujion-trash/T1/a.txt ]"
echo x > sub/b.py; echo y > sub/c.py; python3 -c "import shutil; shutil.rmtree('sub')"
chk "shutil.rmtree → файлы в корзине, папка удалена" "[ ! -e sub ] && [ -f .fujion-trash/T1/sub/b.py ] && [ -f .fujion-trash/T1/sub/c.py ]"
echo z > d.md; /bin/rm d.md 2>/dev/null
chk "coreutils rm → корзина" "[ ! -e d.md ] && [ -f .fujion-trash/T1/d.md ]"
echo 1 > a.txt; python3 -c "import os; os.unlink('$R/a.txt')"
chk "то же имя второй раз → a.txt.1" "[ -f .fujion-trash/T1/a.txt.1 ]"
echo t > x.tmp; : > empty.txt; echo g > .git/index.lock; python3 -c "import os; [os.remove(f) for f in ('x.tmp','empty.txt','.git/index.lock')]"
chk "временный, пустой, .git — удалены по-настоящему" "[ ! -e x.tmp ] && [ ! -e empty.txt ] && [ ! -e .git/index.lock ] && [ ! -e .fujion-trash/T1/x.tmp ]"
python3 -c "import os
try: os.remove('.fujion-trash/T1/d.md'); print('УДАЛИЛ')
except PermissionError: pass"
chk "внутри корзины удалять нельзя" "[ -f .fujion-trash/T1/d.md ]"
echo v > /tmp/zz; python3 -c "import os; os.remove('/tmp/zz')"
chk "вне корней (/tmp) — по-настоящему" "[ ! -e /tmp/zz ]"
echo '{"mode": "auto", "perms": "bypass", "v": 2}' > "$S"; echo w > by.txt; python3 -c "import os; os.remove('by.txt')"
chk "bypass — удаление по-настоящему" "[ ! -e by.txt ] && [ ! -e .fujion-trash/T1/by.txt ]"
echo '{"mode": "auto", "perms": "light", "v": 2}' > "$S"
git init -q g && cd g && echo q > q.txt && git add q.txt && git -c user.email=t@t -c user.name=t commit -qm q && git rm -q q.txt; cd "$R"
chk "git rm → корзина (через unlink)" "[ -f .fujion-trash/T1/g/q.txt ]"
B=$(ls /home/phoenix/.bun/bin/bun 2>/dev/null || find /home/phoenix -maxdepth 4 -name bun -type f 2>/dev/null | head -1)
if [ -n "$B" ]; then echo b > bun.txt; "$B" -e "require('fs').unlinkSync('bun.txt')" 2>/dev/null
  chk "bun fs.unlinkSync ($B) → корзина" "[ ! -e bun.txt ] && [ -f .fujion-trash/T1/bun.txt ]"; else echo "  · bun не найден — не проверял"; fi
N=$(command -v node || true)
if [ -n "$N" ]; then echo n > node.txt; node -e "require('fs').unlinkSync('node.txt')"; chk "node fs.unlinkSync → корзина" "[ -f .fujion-trash/T1/node.txt ]"; else echo "  · node не найден — не проверял"; fi
unset LD_PRELOAD; rm -f "$S"
cd /; rm -rf "$R"      # the test folder lives in the user's Documents — do not leave it behind
echo "итог: ✓ $ok  ✗ $bad"
