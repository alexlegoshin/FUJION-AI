#!/bin/bash
# Какие служебные «сообщения пользователя» подкладывают сами агенты (исходники/бинарники). Только чтение.
cd ~/fujion/agents 2>/dev/null
echo "################ OPENCODE (исходник)"
O=$(ls -d opencode/packages/opencode/src 2>/dev/null | head -1)
echo "src: $O"
grep -rn --include=*.ts --include=*.tsx -E "synthetic: *true|synthetic:true" "$O" 2>/dev/null | head -20
echo "--- тексты рядом (message-v2 / prompt / compaction / plan):"
grep -rn --include=*.ts --include=*.txt -E "Attached media|Continue if you have next steps|The following tool was executed by the user|Summarize|<system-reminder>|plan_enter|Plan mode|build-switch|max-steps|MAX_STEPS|maximum number of steps|interrupted" "$O" 2>/dev/null | cut -c1-220 | head -30

echo
echo "################ HERMES (исходник)"
H=hermes-agent
grep -rn --include=*.py -E '"role": *"user", *"content": *(f?"|\()' $H/agent $H/*.py 2>/dev/null | cut -c1-230 | head -30
echo "--- явные служебные тексты:"
grep -rn --include=*.py -E "maximum number of tool-calling|\[System note|\[SYSTEM|Review the conversation above|You are a summarization agent|iteration|Continue from where|context checkpoint|nudge" $H/agent $H/*.py 2>/dev/null | grep -E "role|content|\"\"\"|f\"|'" | cut -c1-220 | head -25

echo
echo "################ KIMI (бинарник)"
K=$(readlink -f ~/.kimi-code/bin/kimi)
echo "бинарник: $K ($(du -h $K | cut -f1))"
for pat in '<system>[^<]{0,80}' '<system-reminder>' '<steer>|Steer[^"`]{0,60}' 'Request interrupted[^"`]{0,50}' 'interrupted[^"`]{0,60}' 'The user (sent|interrupted|has)[^"`]{0,80}' 'Continue (with|from|the)[^"`]{0,60}' '<notification>[^<]{0,40}' 'background task[^"`]{0,60}' 'system[ -]reminder[^"`]{0,60}'; do
  c=$(grep -a -o -E "$pat" "$K" 2>/dev/null | sort | uniq -c | sort -rn | head -4); [ -n "$c" ] && { echo "--- $pat"; echo "$c" | cut -c1-200; }
done

echo
echo "################ PRIME (python-пакет)"
P=$(ls -d ~/.prime/agent/lib/python*/site-packages 2>/dev/null | head -1); [ -z "$P" ] && P=$(find ~/.prime/agent -maxdepth 4 -name site-packages -type d 2>/dev/null | head -1)
echo "site-packages: $P"
grep -rIn --include=*.py -E '"role": *"user"' "$P"/prime* 2>/dev/null | cut -c1-220 | head -15
ls ~/.local/bin/prime-agent -la 2>/dev/null
file -L ~/.local/bin/prime-agent 2>/dev/null | cut -c1-120
B=$(readlink -f ~/.local/bin/prime-agent); echo "бинарник: $B ($(du -h $B | cut -f1))"
for pat in 'Request interrupted[^"`]{0,50}' '<system-reminder>' 'system[ -]reminder[^"`]{0,60}' 'The user (sent|interrupted|has)[^"`]{0,80}' 'Continue from[^"`]{0,50}'; do
  c=$(grep -a -o -E "$pat" "$B" 2>/dev/null | sort | uniq -c | sort -rn | head -3); [ -n "$c" ] && { echo "--- $pat"; echo "$c" | cut -c1-200; }
done
