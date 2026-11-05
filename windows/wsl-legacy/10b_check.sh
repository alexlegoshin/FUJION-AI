#!/bin/bash
echo "диск: $(blkid -L fujion-models || echo нет)"
mountpoint -q /mnt/models && echo "fstab смонтировал сам: ДА" || echo "fstab смонтировал сам: НЕТ"
sudo -n -l /usr/bin/mount /mnt/models >/dev/null 2>&1 && echo "sudo-правило: есть" || echo "sudo-правило: нет"
