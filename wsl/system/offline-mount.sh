#!/bin/bash
# fujion-offline-mount: the closed folder of the uncensored models (OFFLINE in config/paths.env) -> /mnt/offline, READ-ONLY.
# Rule (27.09): uncensored models get no network and no write access — only list / read / search in this folder.
. /home/phoenix/fujion/config/paths.env
SRC="$OFFLINE"; DST=/mnt/offline
for i in $(seq 60); do [ -d "$SRC" ] && break; sleep 1; done
[ -d "$SRC" ] || { echo "no $SRC"; exit 1; }
mkdir -p $DST
mountpoint -q $DST || mount --bind "$SRC" $DST
mount -o remount,bind,ro $DST
touch $DST/.rw_test 2>/dev/null && { echo "ERROR: $DST is writable"; rm -f $DST/.rw_test; umount $DST; exit 1; }
echo "$DST: read-only, $(ls $DST | wc -l) entries"
