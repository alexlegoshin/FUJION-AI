#!/bin/bash
# Агенты, которые ставятся официальными сборками (исходники самих программ в зеркалах либо не публикуются, либо сборка долгая).
set -e
export PATH=~/.local/bin:$PATH
# claude-code (Anthropic): ~/.local/bin/claude
command -v claude >/dev/null || curl -fsSL https://claude.ai/install.sh | bash
# kimi-code (Moonshot): ~/.kimi-code/bin/kimi
[ -x ~/.kimi-code/bin/kimi ] || curl -fsSL https://code.kimi.com/kimi-code/install.sh | bash
# prime-agent (Prime Intellect): официальный установщик виснет на загрузке Node -> ставим архив руками, сверка по SHA256SUMS
V=0.9.8; F=prime-agent-$V-linux-x64-baseline.tar.gz; U=https://pub-728493de92a943e2a9b2d17b4719f318.r2.dev/releases/v$V
if [ ! -x ~/.prime/agent/app/prime-agent ]; then
  cd /tmp && curl -fsSLO $U/$F && curl -fsSL -o SHA256SUMS.prime $U/SHA256SUMS && grep " $F" SHA256SUMS.prime | sha256sum -c -
  mkdir -p ~/.prime/agent/app && tar xzf /tmp/$F -C ~/.prime/agent/app && ln -sf ~/.prime/agent/app/prime-agent ~/.local/bin/prime-agent
fi
# 01.10: окружение ядра (единственный инструмент prime — ipython) ставится при ПЕРВОМ запуске и требует интернета.
# Без этого в песочнице (--offline, ro) каждый вызов отвечает «Failed to set up the Python kernel runtime» -> 19 прогонов
# стенда baseline-v1 измеряли сломанный инструмент. Разовый запуск онлайн вне песочницы (нужен llama-swap с omni-q4):
[ -d ~/.prime/agent/app/prime-agent-runtime ] || (cd "$(mktemp -d)" && prime-agent -p --no-session --provider fujion --model omni-q4 \
  "Use the ipython tool to compute 2+2 and print it. Then answer with the number.")
claude --version; ~/.kimi-code/bin/kimi --version; prime-agent --version
