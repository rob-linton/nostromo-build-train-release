#!/bin/bash
# re-arm automerge-loop-l9.sh after each merge; stop on STOP/TREE-DIFF (2) or cap; log merges to amrun.log
exec 8>/tmp/l9-amrun.lock; flock -n 8 || { echo "$(date -u +%TZ) amrun already running (lock held)" >> /var/tmp/lane-nine/amrun.log; exit 0; }   # one runner at a time (the 10-min signer timer starts it)
RR=/var/tmp/example-lane/rr; L=/var/tmp/lane-nine/amrun.log
while grep -qE '^[0-9]' $RR/automerge-queue-int.txt; do
  bash $RR/automerge-loop-l9.sh > /tmp/l9-amloop.out 2>&1; rc=$?
  echo "$(date -u +%TZ) loop rc=$rc :: $(grep -E 'AUTOMERGED|STOP|REFUSE|TREE' /tmp/l9-amloop.out | tail -n 4 | tr '\n' ' ')" >> $L
  # timer review HIGH 2: a STOP/TREE-DIFF (rc 2) leaves AMRUN-STOPPED; the signer timer will not restart the runner until a human removes it
  [ $rc = 2 ] && echo "$(date -u +%FT%TZ) loop rc=2: $(grep -E 'STOP|TREE' /tmp/l9-amloop.out | tail -n 1 | cut -c1-200)" > /var/tmp/lane-nine/AMRUN-STOPPED
  [ $rc = 0 ] || exit $rc
done; echo "$(date -u +%TZ) queue empty" >> $L
