#!/bin/bash
echo "== llama-server: рассуждение/шаблоны"
~/src/llama.cpp/build/bin/llama-server --help 2>&1 | grep -iE 'reason|think|jinja|chat-template-kwargs|--props|slots' | head -20
echo "== opencode: skills / serve / provider"
cd ~/src/opencode 2>/dev/null && {
  grep -rlE 'SKILL\.md' packages/opencode/src 2>/dev/null | head -5
  grep -rhoE '"(serve|web|acp)"' packages/opencode/src/cli 2>/dev/null | sort -u | head
  ls packages/opencode/src/cli/cmd 2>/dev/null | tr '\n' ' '; echo
  ls packages 2>/dev/null | tr '\n' ' '; echo
}
