#!/bin/bash
# сборка LD_PRELOAD-корзины песочницы агентов (trashshim.c -> lib/libfujiontrash.so)
set -e
cd "$(dirname "$0")"
mkdir -p lib
gcc -O2 -Wall -Wextra -Wno-format-truncation -shared -fPIC -o lib/libfujiontrash.so trashshim.c -ldl
echo "собрано: $(pwd)/lib/libfujiontrash.so ($(stat -c %s lib/libfujiontrash.so) байт)"
