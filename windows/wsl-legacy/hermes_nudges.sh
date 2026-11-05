#!/bin/bash
cd ~/fujion/agents/hermes-agent/agent
echo "=== conversation_loop.py 950-995"
sed -n 950,995p conversation_loop.py | cut -c1-210
echo "=== MAX_ITERATIONS_SUMMARY_REQUEST"
grep -rn "MAX_ITERATIONS_SUMMARY_REQUEST *=" -A6 . | cut -c1-220 | head -12
echo "=== verify-on-stop nudge builder"
grep -rn "def build_verify_on_stop_nudge" -A22 . | cut -c1-210 | head -34
echo "=== kanban stop nudge builder"
grep -rn "def build_kanban_stop_nudge" -A22 . | cut -c1-210 | head -34
echo "=== прочие \"[System\" / [SYSTEM строки"
grep -rn --include=*.py -oE '"\[(System|SYSTEM|Note|NOTE)[^"]{0,70}' . | sort -u | head -25
