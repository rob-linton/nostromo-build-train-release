#!/bin/bash
# L6 1 Dec: try each line of rr/automerge-queue.txt ("<PR> <head40> <target>") in order every 120 s with automerge.sh.
# L6 1 Dec 11:57Z: a STOP on "mergeable UNKNOWN" (right after the base moved) retries next round, not exit 2.
# Exits 0 after ONE merge (so the operator reports the sha and re-arms), 2 on any STOP/TREE-DIFF, 5 at the 115-min cap.
RR=/var/tmp/example-lane/rr; Q=$RR/automerge-queue.txt; end=$(( $(date +%s) + 6900 ))
while [ $(date +%s) -lt $end ]; do
  [ -e $RR/HOLD-ALL ] && { echo "HOLD-ALL present: $(head -c 100 $RR/HOLD-ALL)"; }
  while read -u 3 p h t; do [ -z "$p" ] && continue; case "$p" in \#*) continue;; esac
    o=$(bash $RR/automerge.sh $p $h $t 2>&1 </dev/null | tail -n 1); echo "$o"
    case "$o" in *" AUTOMERGED #"*) python3 /var/tmp/lane-nine/qedit.py $Q drop $p $h >/dev/null; exit 0;; *STOP*"mergeable UNKNOWN"*) echo "RETRY-NEXT-ROUND #$p (GitHub mergeable still computing after a base move)";; *STOP*|*TREE-DIFF*) exit 2;; esac
  done 3< $Q
  sleep 120; done; echo AUTOMERGE-LOOP-CAP; exit 5
