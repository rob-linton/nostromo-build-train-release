#!/bin/bash
# L6: one waiter for a c29dry run. Captures the chat stamp LIVE once serverdeb has passed (worktree still present),
# then on DETACHED-END runs dry-report.sh. Exits on serverdeb red, on end, or on timeout. Usage: watch-dry.sh <full sha> <slot>
H=$1; SL=$2; TAG=c29dry3-${H:0:8}-$SL; cd /var/tmp/example-lane/rr || exit 2; cap=0
for i in $(seq 1 115); do
  o=$(bash poll-detached.sh $TAG 400 2>/dev/null)
  if [ $cap = 0 ] && echo "$o" | grep -qa '^== rc=0 T:serverdeb'; then bash ../dry-stamp-capture.sh $H $SL; cap=1; echo "STAMP-CAPTURED $(date -u +%T)"; tail -n 3 ../$TAG.stamp.txt; fi
  echo "$o" | grep -aE '^== rc=' | grep -qavE '^== rc=0 ' && { echo "DRY-RED $(date -u +%T)"; echo "$o" | grep -aE '^== rc=|OUT-EXISTS|error|FAIL' | tail -n 20; [ $cap = 0 ] && bash ../dry-stamp-capture.sh $H $SL; }
  if echo "$o" | grep -qa '^DETACHED-END'; then echo "DRY-END $(date -u +%T)"; echo "$o" | grep -aE '^== rc=|NOSRC|OVERALL-GLIBC|SHA256|DETACHED-END' | tail -n 20; bash ../dry-report.sh $H $SL 2>&1 | tail -n 5; exit 0; fi
  sleep 60
done; echo TIMEOUT
