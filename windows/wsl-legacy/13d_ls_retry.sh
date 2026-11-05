#!/bin/bash
install -m 644 -o phoenix -g phoenix "/mnt/e/Documents/Claude Code/_outside/wsl/llama-swap/config.yaml" /home/phoenix/.config/llama-swap/config.yaml
sed -i 's/\r$//' /home/phoenix/.config/llama-swap/config.yaml
