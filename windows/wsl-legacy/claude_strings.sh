#!/bin/bash
# Какие служебные «сообщения пользователя» claude-code вставляет сам (строки из его бинарника). Только чтение.
B=$(readlink -f ~/.local/bin/claude)
echo "бинарник: $B ($(du -h "$B" | cut -f1))"
for pat in \
  '\[Request interrupted[^"`]{0,70}' \
  'Caveat: The messages below[^"`]{0,120}' \
  '<local-command-stdout>' \
  '<local-command-stderr>' \
  '<command-name>' \
  '<command-message>' \
  'The user (doesn.t want|opened|selected|sent a new message)[^"`]{0,90}' \
  'This session is being continued from a previous conversation[^"`]{0,60}' \
  '<task-notification>' \
  '<user-prompt-submit-hook>' \
  'UserPromptSubmit hook[^"`]{0,60}' \
  'Stop hook feedback[^"`]{0,50}' \
  'Tool use rejected[^"`]{0,50}' \
  "STOP what you are doing[^\"\`]{0,60}" \
  '\[Image #[^]]{0,10}\]' \
  '<bash-input>' '<bash-stdout>' \
  'Continue from where you left off[^"`]{0,40}' \
  'background (task|shell|command)[^"`]{0,60}completed' ; do
  c=$(grep -a -o -E "$pat" "$B" 2>/dev/null | sort | uniq -c | sort -rn | head -3)
  [ -n "$c" ] && { echo "--- $pat"; echo "$c"; }
done
