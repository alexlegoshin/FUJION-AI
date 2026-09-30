#!/bin/bash
# Самопроверка стенда: эталон проходит скрытые тесты на 100 %, исходник с багами (t3) — проваливает.
B="$(cd "$(dirname "$0")" && pwd)"
for t in t1_script t2_oop t3_bugfix; do
  W=$(mktemp -d); cp -r "$B/tasks/$t/seed/." "$W/" 2>/dev/null; cp "$B/ref/$t/"* "$W/"; cp "$B/tasks/$t/hidden_test.py" "$W/"
  r=$(cd "$W" && python3 -m unittest hidden_test 2>&1 | tail -3 | tr '\n' ' ')
  echo "эталон $t: $r"
done
W=$(mktemp -d); cp -r "$B/tasks/t3_bugfix/seed/." "$W/"; cp "$B/tasks/t3_bugfix/hidden_test.py" "$W/"
echo "исходник t3 (должен падать): $(cd "$W" && python3 -m unittest hidden_test 2>&1 | tail -1)"
