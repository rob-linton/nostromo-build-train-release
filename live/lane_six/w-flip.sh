#!/bin/bash
# w-flip.sh <PR> <head40> <rowtag-prefix>: wait until a CLEAN line for PR at head is filed AND the newest row with the prefix has ended; print both
P=$1; H=$2; T=$3; V=/var/tmp/lane-nine/review-verdicts.tsv
q() { python3 -c "
import sqlite3,sys; c=sqlite3.connect('file:/home/reviewer/train-v3/state.db?mode=ro',uri=True)
r=c.execute(\"select tag,state,rc from rows where tag like ? order by rowid desc limit 1\",(sys.argv[1]+'%',)).fetchone(); print(*(r or ('none','none','')))" "$T"; }
for i in $(seq 1 175); do read t s rc <<< "$(q)"; ln=$(grep -nP "^$P\t$H\tCLEAN" $V | tail -n 1); [ "$s" = ended ] && [ -n "$ln" ] && break; sleep 20; done
echo "row=$t state=$s rc=$rc"; echo "line: ${ln:0:300}"
[ "$s" = ended ] && timeout 90 bash /var/tmp/lane-fleet/bh.sh worker_b run "grep -aE '^== rc=|All tests passed|Some tests failed|^test result:' ~/review_lane/detached/$t.log | sort -u"
