#!/bin/bash
echo "== oc_run.log ($(wc -c </tmp/oc_run.log) байт):"; head -c 3000 /tmp/oc_run.log
echo; echo "== запросы к llama-server:"; grep -cE 'POST|completions' /tmp/ls_test.log; grep -E 'POST|error|warn' /tmp/ls_test.log | tail -5
echo "== логи opencode:"; L=$(ls -dt ~/.local/share/opencode/log 2>/dev/null); ls -t ~/.local/share/opencode/log 2>/dev/null | head -3
F=$(ls -t ~/.local/share/opencode/log/*.log 2>/dev/null | head -1); [ -n "$F" ] && { wc -l "$F"; grep -iE 'error|fail|timeout|fetch|install|npm|models.dev|provider' "$F" | tail -25; echo ...; tail -15 "$F"; }
echo "== кэш провайдера:"; ls ~/.cache/opencode 2>/dev/null; ls ~/.cache/opencode/node_modules 2>/dev/null | head
