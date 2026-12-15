#!/bin/bash
# window-arm-note.sh cut|head <PR> <head40>: L6 15 Dec (agreed with L9 for the signer's window arm; observer YES 15 Dec).
# Appends "cut <head40> <utc>" or "head <head40> <utc>" to window-arm-<PR>.txt in BOTH rr dirs the signer reads
# (autosign-l9.py SYNC1_HOLD_DIRS: /var/tmp/example-lane/rr and /home/reviewer/src/build-train/live/rr). Idempotent: a
# "<kind> <head40>" already in a dir's file is not written again there. Atomic per dir: under ONE flock per PR, held for both
# dirs, on /var/tmp/example-lane/rr/.locks/window-arm-<PR>.lock (coordinator 15 Dec: no lock file in the git-synced live/rr,
# where only window-arm-<PR>.txt may appear), the old file plus the new line go to a temp file in the same dir, then mv.
# A missing dir is a failure for that dir (never created).
# Prints one line per dir: NOTED / ALREADY / FAILED. Exit 0 when every dir is NOTED or ALREADY, 1 otherwise, 2 on bad usage.
# In plain English: the signer learns the window's cut head and each later head from one small file, the same in both places.
# Test hooks (fixture only): WAN_DIRS (space-separated), WAN_LOCKDIR, WAN_NOW (epoch).
set -uo pipefail
K=${1:-}; P=${2:-}; H=${3:-}
case "$K" in cut|head) ;; *) echo "usage: window-arm-note.sh cut|head <PR> <head40>"; exit 2;; esac
[[ "$P" =~ ^[0-9]{4,6}$ ]] && [[ "$H" =~ ^[0-9a-f]{40}$ ]] || { echo "usage: window-arm-note.sh cut|head <PR 4-6 digits> <head40>"; exit 2; }
ts=$(date -u -d "@${WAN_NOW:-$(date -u +%s)}" +%Y-%m-%dT%H:%M:%SZ); rc=0
LD=${WAN_LOCKDIR:-/var/tmp/example-lane/rr/.locks}
mkdir -p "$LD" && exec 8>>"$LD/window-arm-$P.lock" && flock -w 30 8 || { echo "WINDOW-ARM-NOTE FAILED: lock $LD/window-arm-$P.lock"; exit 1; }
for d in ${WAN_DIRS:-/var/tmp/example-lane/rr /home/reviewer/src/build-train/live/rr}; do
  f=$d/window-arm-$P.txt
  [ -d "$d" ] || { echo "WINDOW-ARM-NOTE FAILED $f: no such dir"; rc=1; continue; }
  (
    if [ -e "$f" ] && grep -q "^$K $H " "$f"; then echo "WINDOW-ARM-NOTE ALREADY $f: $K ${H:0:8}"; exit 0; fi
    t=$(mktemp "$f.tmp.XXXXXX") || { echo "WINDOW-ARM-NOTE FAILED $f: temp"; exit 1; }
    { [ ! -e "$f" ] || cat "$f"; echo "$K $H $ts"; } > "$t" && chmod 0644 "$t" && mv -f "$t" "$f" \
      || { rm -f "$t"; echo "WINDOW-ARM-NOTE FAILED $f: write"; exit 1; }
    echo "WINDOW-ARM-NOTE NOTED $f: $K ${H:0:8} $ts"
  ) || rc=1
done
exit $rc
