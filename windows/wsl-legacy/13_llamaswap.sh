#!/bin/bash
# A4 (root): llama-swap v260 (sha256 = дайджест GitHub и checksums.txt), конфиг, служба (не автозапуск: сначала models-up).
set -e
S="/mnt/e/Documents/Claude Code/_outside/wsl/llama-swap"; V=260; D=/tmp/ls; mkdir -p $D; cd $D
F=llama-swap_${V}_linux_amd64.tar.gz; U=https://github.com/mostlygeek/llama-swap/releases/download/v$V
curl -fsSL -o $F $U/$F; curl -fsSL -o sums.txt $U/llama-swap_${V}_checksums.txt
echo "d856a908507560cbdc253300bcf49092c7ead3c85098687428b0c9d4832ff46d  $F" | sha256sum -c -
grep " $F" sums.txt | sha256sum -c -
tar xzf $F llama-swap && install -m 755 llama-swap /usr/local/bin/llama-swap && /usr/local/bin/llama-swap --version 2>&1 | head -1
install -d -o phoenix -g phoenix /home/phoenix/.config/llama-swap
install -m 644 -o phoenix -g phoenix "$S/config.yaml" /home/phoenix/.config/llama-swap/config.yaml
install -m 644 "$S/llama-swap.service" /etc/systemd/system/llama-swap.service
sed -i 's/\r$//' /home/phoenix/.config/llama-swap/config.yaml /etc/systemd/system/llama-swap.service
systemctl daemon-reload
echo 'phoenix ALL=(root) NOPASSWD: /usr/bin/systemctl start llama-swap, /usr/bin/systemctl stop llama-swap, /usr/bin/systemctl restart llama-swap' > /etc/sudoers.d/llama-swap; chmod 440 /etc/sudoers.d/llama-swap
echo "установлено"
