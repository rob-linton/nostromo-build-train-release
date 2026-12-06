#!/bin/bash
# held-dropped-check.sh <PR> <head40> <target> (XO 3 Dec, after #85241 merged although a queue drop meant to hold it): run by
# automerge-l9.sh JUST BEFORE its merge step. Re-reads the queue file and the hold file. The PR's exact "<PR> <head40>" line must still
# be in the queue, and an integration PR must not be listed in rr/hold-int.txt (a listed one also has its queue line dropped).
# Prints "OK" and exits 0, or "HELD/DROPPED while waiting: <why>" and exits 1. Seams: HDC_QUEUE, HDC_HOLD, HDC_QEDIT.
set -u; P=${1:?pr}; H=${2:?head}; T=${3:-integration/ExampleOrg-agents}; RR=/var/tmp/example-lane/rr
Q=${HDC_QUEUE:-$RR/automerge-queue-int.txt}; [ "$T" = main ] && Q=${HDC_QUEUE:-$RR/automerge-queue.txt}
HI=${HDC_HOLD:-$RR/hold-int.txt}; QE=${HDC_QEDIT:-/var/tmp/lane-nine/qedit.py}
awk -v p="$P" -v h="$H" '$1 == p && $2 == h {f=1} END {exit !f}' "$Q" 2>/dev/null || { echo "HELD/DROPPED while waiting: its queue line ($P ${H:0:8}) is no longer in ${Q##*/}"; exit 1; }
if [ "$T" != main ] && awk -v p="$P" '$1 == p {f=1} END {exit !f}' "$HI" 2>/dev/null; then
  python3 "$QE" "$Q" drop "$P" "$H" >/dev/null 2>&1
  echo "HELD/DROPPED while waiting: #$P is listed in ${HI##*/} (queue line dropped)"; exit 1; fi
echo OK
