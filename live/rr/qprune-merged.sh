#!/bin/bash
# qprune-merged.sh <queue-file>: L6 3 Dec (XO GO (b)). Drop every queue line whose PR GitHub reports MERGED or CLOSED. Run by
# automerge-loop2.sh at the top of EVERY round, before the hold checks: under HOLD-MAIN the loop processes no line, so a PR merged
# by hand kept its line and L9's chain read it the moment the hold lifted (#85534's line -> #85378's union credit, 22:4xZ).
# One state read per line; a read that fails or prints anything but MERGED/CLOSED keeps the line. Fixture hook: QPRUNE_GH.
Q=${1:?queue}; GH=${QPRUNE_GH:-gh}
grep -vE '^[[:space:]]*(#|$)' "$Q" | while read -r p h t; do
  s=$(cd /home/reviewer/src/sample_project6 2>/dev/null; timeout 30 $GH pr view "$p" --json state -q .state 2>/dev/null | head -n 1)
  case "$s" in MERGED|CLOSED) python3 /var/tmp/lane-nine/qedit.py "$Q" drop "$p" "$h" >/dev/null 2>&1 && echo "$(date -u +%TZ) DROPPED-$s #$p ${h:0:8} (not open: line left the queue before any union read it)";; esac
done
