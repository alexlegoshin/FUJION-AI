#!/bin/bash
# 17 (09.10): корзина песочницы агентов — LD_PRELOAD-ловушка unlink/unlinkat/remove (sandbox/trashshim.c -> sandbox/lib/libfujiontrash.so).
# Без неё удаление из Python/Node/git в песочнице идёт мимо корзины (агент prime так удалил файл насовсем). Нужен gcc (шаг 01).
# Проверка: sandbox/test_trashshim.sh (создаёт и потом — руками в Корзину Windows — E:\Documents\Agents\_trashtest)
set -e
bash /home/phoenix/fujion/sandbox/build_trashshim.sh
