#!/bin/bash
cd ~/src/kimi-code/docs/en/configuration
sed -n 75,82p providers.md
grep -nE '~/|default_model|^default|KIMI_SHARE|KIMI_HOME' config-files.md | head -12 | cut -c1-170
grep -rnoE 'kimi (-p|--print|--prompt|--command|exec|run) [^`]{0,50}' .. 2>/dev/null | head -4 | cut -c1-150
