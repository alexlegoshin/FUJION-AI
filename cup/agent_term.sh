#!/bin/bash
# 07.10: окно агента (ЦУП «Запустить в окне терминала» / «Продолжить»): агент в песочнице — внутри tmux (сокет fujion, сессия = rid).
# Человек видит и печатает как раньше, а пульт может «напечатать» в окно (/api/agent/say) и прочитать экран (/api/agent/screen).
# agent_term.sh <rid> <агент> <проект> [флаги cup agent …]
rid="$1"; shift
agent="$1"
inner="python3 ~/fujion/cup/cup.py agent $(printf '%q ' "$@"); echo; read -p 'Агент завершён — Enter, чтобы закрыть окно'"
if command -v tmux >/dev/null && ! tmux -L fujion has-session -t "=$rid" 2>/dev/null; then
  exec python3 ~/fujion/cup/terminal_activity.py "$agent" "$rid" -- tmux -L fujion -f ~/fujion/cup/agent-tmux.conf new-session -s "$rid" bash -lc "$inner"
fi
exec python3 ~/fujion/cup/terminal_activity.py "$agent" "$rid" -- bash -lc "$inner"
