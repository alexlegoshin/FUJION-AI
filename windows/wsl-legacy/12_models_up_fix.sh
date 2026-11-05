#!/bin/bash
# models-up v2: после подключения диска systemd сам монтирует его по fstab — ждём, и только потом монтируем руками.
cat > /usr/local/bin/models-up <<'H'
#!/bin/bash
# Подключить диск моделей (/mnt/models). Нет диска в WSL — задача Windows \FUJION\Mount models (без UAC).
mountpoint -q /mnt/models && exit 0
if ! blkid -L fujion-models >/dev/null 2>&1; then
  /mnt/c/Windows/System32/schtasks.exe /run /tn "\FUJION\Mount models" >/dev/null 2>&1
  for i in $(seq 30); do blkid -L fujion-models >/dev/null 2>&1 && break; sleep 1; done
fi
for i in $(seq 10); do mountpoint -q /mnt/models && exit 0; sleep 1; done
sudo -n /usr/bin/mount /mnt/models 2>/dev/null
mountpoint -q /mnt/models
H
chmod 755 /usr/local/bin/models-up
fstrim -v /
