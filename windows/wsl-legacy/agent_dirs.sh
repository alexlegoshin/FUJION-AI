#!/bin/bash
cd ~
for d in .claude .kimi-code .hermes .prime .local/share/opencode .cache/opencode .local/state/opencode; do echo "== $d"; du -sh $d/* $d/.[a-z]* 2>/dev/null | sort -rh | head -12; done
