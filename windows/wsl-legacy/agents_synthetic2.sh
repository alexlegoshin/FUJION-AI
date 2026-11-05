#!/bin/bash
cd ~/fujion/agents
echo "######## HERMES: тексты nudge (turn_stop_gates.py)"
grep -n -E "nudge *=|NUDGE|_nudge|flag *=|synthetic" hermes-agent/agent/turn_stop_gates.py | cut -c1-200 | head -30
echo "--- сами тексты (константы со строками):"
grep -rn --include=*.py -E "^(_?[A-Z_]*NUDGE[A-Z_]*|[A-Z_]*_PROMPT|[A-Z_]*_MESSAGE) *= *(\(|f?\"|'|\"\"\")" hermes-agent/agent/turn_stop_gates.py hermes-agent/agent/conversation_loop.py hermes-agent/agent/turn_iteration_prep.py 2>/dev/null | cut -c1-260 | head -20
echo "--- length continuation:"
sed -n 905,935p hermes-agent/agent/conversation_loop.py | cut -c1-200
echo
echo "######## HERMES: прочие вставки role=user (append_message / messages.append с user)"
grep -rn --include=*.py -E "append(_message)?\((messages|self\.messages|msgs)[^)]*\"role\": *\"user\"" hermes-agent/agent | cut -c1-240 | head -20
echo
echo "######## OPENCODE: контекст синтетических user-текстов"
sed -n 440,450p opencode/packages/opencode/src/session/prompt.ts
echo
echo "######## KIMI: <notification ...> и background-task сообщения"
K=$(readlink -f ~/.kimi-code/bin/kimi)
for pat in '<notification[^>]{0,120}>' 'Background (task|command|process|agent)[^"`]{0,90}(completed|finished|exited|failed)' '<system-reminder>[^<]{0,100}' 'Tool output is empty[^"`]{0,40}' 'Steer:[^"`]{0,80}'; do
  c=$(grep -a -o -E "$pat" "$K" 2>/dev/null | sort | uniq -c | sort -rn | head -4); [ -n "$c" ] && { echo "--- $pat"; echo "$c" | cut -c1-220; }
done
echo
echo "######## PRIME: resume и вставки"
B=$(readlink -f ~/.local/bin/prime-agent)
for pat in 'Continue from the saved transcript[^"`]{0,120}' '(system|harness)[ _-]?(note|message|nudge)[^"`]{0,80}' 'You (hit|reached|have reached)[^"`]{0,80}' '\[(System|Note|SYSTEM)[^\]]{0,80}\]'; do
  c=$(grep -a -o -E "$pat" "$B" 2>/dev/null | sort | uniq -c | sort -rn | head -3); [ -n "$c" ] && { echo "--- $pat"; echo "$c" | cut -c1-240; }
done
