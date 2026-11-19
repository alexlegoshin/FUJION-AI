#!/bin/bash
# Прогон тестов Диспетчера: run.sh [модули…]. Сначала гасит хвосты прошлых прогонов (порты 18080/18090).
cd ~/fujion/dispatcher
for port in 18080 18090; do p=$(ss -ltnp 2>/dev/null | awk -v P=":$port" '$4 ~ P {print $6}' | grep -o 'pid=[0-9]*' | cut -d= -f2); [ -n "$p" ] && kill $p; done
sleep 1
sed -i 's/\r$//' *.py tests/*.py dispatcher.yaml
export DISPATCHER_POLICY=legacy   # старые тесты — на поведении до политик (01.10); test_policy включает свои
timeout ${T:-300} .venv/bin/python -m unittest -v ${@:-tests.test_b1 tests.test_b2 tests.test_b4 tests.test_b5 tests.test_b5_modes tests.test_b3 tests.test_policy tests.test_system tests.test_stage1 tests.test_manual tests.test_warmup tests.test_assessment tests.test_compaction} > /tmp/dispatcher_tests.log 2>&1
for port in 18080 18090; do p=$(ss -ltnp 2>/dev/null | awk -v P=":$port" '$4 ~ P {print $6}' | grep -o 'pid=[0-9]*' | cut -d= -f2); [ -n "$p" ] && kill $p; done   # хвосты не держат вывод
tail -${N:-40} /tmp/dispatcher_tests.log
