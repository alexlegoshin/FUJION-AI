#!/bin/bash
# A2 (root): диск моделей по метке -> /mnt/models через fstab (монтирует сам Linux при старте), помощник models-up.
set -e
mkdir -p /mnt/models
grep -q 'LABEL=fujion-models' /etc/fstab || echo 'LABEL=fujion-models /mnt/models ext4 defaults,noatime,nofail 0 2' >> /etc/fstab
cat > /usr/local/bin/models-up <<'H'
#!/bin/bash
# Подключить диск моделей: примонтировать; если диск не подключён к WSL — попросить задачу Windows (без UAC) и подождать.
mountpoint -q /mnt/models && exit 0
if ! blkid -L fujion-models >/dev/null 2>&1; then
  /mnt/c/Windows/System32/schtasks.exe /run /tn "\FUJION\Mount models" >/dev/null 2>&1
  for i in $(seq 30); do blkid -L fujion-models >/dev/null 2>&1 && break; sleep 1; done
fi
sudo -n mount /mnt/models 2>/dev/null || mount /mnt/models
mountpoint -q /mnt/models
H
chmod 755 /usr/local/bin/models-up
echo 'phoenix ALL=(root) NOPASSWD: /usr/bin/mount /mnt/models' > /etc/sudoers.d/models-up; chmod 440 /etc/sudoers.d/models-up
mountpoint -q /mnt/models || mount /mnt/models
chown phoenix:phoenix /mnt/models; mkdir -p /mnt/models/{llm,image,audio}; chown -R phoenix:phoenix /mnt/models
df -h /mnt/models | tail -1; ls /mnt/models
