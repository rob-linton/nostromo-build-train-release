#!/bin/bash
# keep-tmp.sh <cmd...> (L6 2 Dec, XO: #85169 calibration must keep its output): run <cmd> with a private TMPDIR under /tmp and
# hard-link every regular file created there into $K/keep (poll 0.5 s), so a script's `trap rm -f "$LOG"` cannot lose it (same
# inode). The command and its rc are unchanged. Afterwards prints every evaluated= line (cat -A) and the calibration test's summary.
K=$(mktemp -d /tmp/l6keep.XXXXXX); mkdir -p -m 700 "$K/t" "$K/keep"  # L6 3 Dec: 700, sampleci-ctl refuses a group-writable ancestor (umask 002 gave 775)
( while :; do for f in "$K"/t/*; do [ -f "$f" ] && [ ! -e "$K/keep/${f##*/}" ] && ln "$f" "$K/keep/${f##*/}" 2>/dev/null; done; sleep 0.5; done ) &
P=$!
TMPDIR="$K/t" "$@"; r=$?
kill "$P" 2>/dev/null; wait "$P" 2>/dev/null
echo "KEEP-TMP dir=$K kept=$(ls "$K/keep" | wc -l) rc=$r"
for f in "$K"/keep/*; do [ -f "$f" ] || continue; grep -q 'calibration' "$f" 2>/dev/null || continue
  echo "KEEP-TMP calib-file $f lines=$(wc -l < "$f") evaluated-lines=$(grep -c 'evaluated=' "$f")"
  grep -n 'evaluated=' "$f" | head -n 12 | cat -A | cut -c1-300
  grep -nE '^test |test result|panicked|^running ' "$f" | head -n 20 | cut -c1-300
  tail -n 8 "$f" | cut -c1-300; done
exit $r
