#!/bin/bash
q() { python3 -c "
import sqlite3,sys; c=sqlite3.connect('file:/home/reviewer/train-v3/state.db?mode=ro',uri=True)
r=c.execute(\"select tag,state,rc from rows where tag like ? order by rowid desc limit 1\",(sys.argv[1]+'%',)).fetchone(); print(*(r or ('none','none','')))" "$1"; }
P=("$@")
for i in $(seq 1 170); do done_all=1; for p in "${P[@]}"; do read -r t s rc <<< "$(q $p)"; [ "$s" = ended ] || done_all=0; done; [ $done_all = 1 ] && break; sleep 20; done
for p in "${P[@]}"; do read -r t s rc <<< "$(q $p)"; echo "=== $t state=$s rc=$rc"; timeout 90 bash /var/tmp/lane-fleet/bh.sh worker_b run "grep -aE '^== rc=|^RESULT|^FAILED-SET|^EXPECT-RED|test result:|^[0-9:]+ \+[0-9]+( -[0-9]+)?: (All tests passed|Some tests failed)|\[E\]$|^ *FAIL |Summary \[' ~/review_lane/detached/$t.log | tail -n 40"; done
