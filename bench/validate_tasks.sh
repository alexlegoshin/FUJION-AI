#!/bin/bash
# Проверка задач стенда: заготовка (seed) должна ПРОВАЛИВАТЬ скрытые тесты, эталон (ref) — ПРОХОДИТЬ.
# ref/<задача>/: файлы поверх seed; patch.py — если есть, выполняется в рабочей папке.
B=~/fujion/bench; T=$(mktemp -d)
for d in $B/tasks/${1:-*}/; do
  t=$(basename $d); [ -f $d/hidden_test.py ] || continue
  run() { (cd $1 && timeout 120 python3 -m unittest hidden_test 2>&1 | tail -1); }
  rm -rf $T/s $T/r; mkdir -p $T/s $T/r
  cp -r $d/seed/. $T/s/ 2>/dev/null; cp $d/hidden_test.py $T/s/
  cp -r $d/seed/. $T/r/ 2>/dev/null; [ -d $B/ref/$t ] && cp -r $B/ref/$t/. $T/r/; cp $d/hidden_test.py $T/r/
  [ -f $T/r/patch.py ] && (cd $T/r && python3 patch.py && rm patch.py)
  s=$(run $T/s); r=$(run $T/r)
  ok="ОК"; [[ $s == OK* ]] && ok="ПЛОХО: заготовка уже проходит"; [[ $r == OK* ]] || ok="ПЛОХО: эталон не проходит"
  [ -d $B/ref/$t ] || ok="(нет эталона)"
  printf '%-14s заготовка: %-28s эталон: %-10s %s\n' $t "$s" "$r" "$ok"
done
rm -rf $T
