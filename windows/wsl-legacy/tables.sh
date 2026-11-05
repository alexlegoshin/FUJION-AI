#!/bin/bash
for db in ~/fujion/dispatcher/journal.db ~/fujion/cup/cup.db; do echo "== $db"; sqlite3 $db "select name from sqlite_master where type='table'" | while read t; do echo "  $t: $(sqlite3 $db "select count(*) from \"$t\"")"; done; done
ls -la ~/fujion/dispatcher/ | head -40
pgrep -fa bwrap | cut -c1-120
