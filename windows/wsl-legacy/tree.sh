#!/bin/bash
cd ~
echo "~/ (phoenix)"; ls -1A | grep -vE '^\.(bash_logout|bashrc|profile|motd_shown|sudo_as_admin_successful|gitconfig|claude\.json)$' | sed 's/^/  /'
echo; echo "~/fujion  (будущий репозиторий fujion-ai)"
find ~/fujion -maxdepth 2 -not -path '*/node_modules*' -not -path '*/.git*' -not -path '*/.venv*' | sed "s#$HOME/fujion##" | sort | awk -F/ 'NF>1{printf "%s%s%s\n", substr("                ",1,(NF-1)*2), $NF, ""}' | grep -v '^$'
echo; echo "~/fujion/bench"; find ~/fujion/bench -maxdepth 1 | sed "s#$HOME/fujion/bench/##" | sort | tail -n +2 | sed 's/^/  /'
echo; echo "~/engines"; ls ~/engines | sed 's/^/  /'
echo "~/workspaces"; ls ~/workspaces | sed 's/^/  /'
echo "~/archive/2026-09-30"; ls ~/archive/2026-09-30 | sed 's/^/  /'
echo "/mnt/models (D:)"; find /mnt/models -maxdepth 2 -not -name lost+found | sed 's#^/mnt/models##' | sort | tail -n +2 | sed 's/^/  /'
echo "~/models-c (C:, переименовать в этапе 2)"; find ~/models-c -maxdepth 2 | sed "s#$HOME/models-c##" | tail -n +2 | sed 's/^/  /'
echo "временные ссылки (убрать в этапе 2):"; for l in ~/src/llama.cpp ~/bench_ws ~/models; do [ -L "$l" ] && echo "  $l -> $(readlink $l)"; done
echo "конфиги агентов (ссылки в репозиторий):"; for l in ~/.config/opencode/opencode.json ~/.hermes/config.yaml ~/.kimi-code/config.toml ~/.prime/agent/models.json ~/.config/llama-swap/config.yaml; do echo "  $l -> $(readlink $l)"; done
echo "размеры:"; du -sh ~/fujion ~/engines ~/workspaces ~/archive 2>/dev/null | sed 's/^/  /'
