#!/bin/bash
# w-green.sh <tag-prefix>...: wait until each row ends, then grade per STEP (row rc=0 can hide step reds)
q(){ python3 -c "
import sqlite3,sys; c=sqlite3.connect('file:/home/reviewer/train-v3/state.db?mode=ro',uri=True)
r=c.execute(\"select tag,state from rows where tag like ? order by rowid desc limit 1\",(sys.argv[1]+'%',)).fetchone(); print(*(r or ('none','none')))" "$1"; }
P=("$@")
for i in $(seq 1 540); do all=1; for p in "${P[@]}"; do read -r t s <<< "$(q $p)"; [ "$s" = ended ] || all=0; done; [ $all = 1 ] && break; sleep 20; done
for p in "${P[@]}"; do read -r t s <<< "$(q $p)"; echo "=== $t $s"
  timeout 90 bash /var/tmp/lane-fleet/bh.sh worker_b run "grep -aE '^== rc=|^RAN=|^PASSED=|BAR-MISS|EXPECT-RED|FAILED-SET|Some tests failed|No tests ran' ~/review_lane/detached/$t.log | tail -n 40"
done
