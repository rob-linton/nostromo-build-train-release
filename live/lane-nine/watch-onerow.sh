#!/bin/bash
# watch-onerow.sh: print each row of the listed PRs that ENDS after start, with its row_state (GREEN/STOPPED/INCOMPLETE/UNVERIFIED/RED/NOTRUN/ENDED-OTHER); exits after the first batch (L9 12 Dec: was GREEN-only)
PRS="15838 13881 14497 15560 15745 16098 15884 15921 15002 16105 16139 16146 16140 16000 15442 15736 16078 16113 16119 16145 16147 16148 15991 16082 16091 15953 16126 16123 16124 16125 16141 16109 16122 16142 16130 16128"
T0=$(date -u +%Y-%m-%dT%H:%M:%SZ)
. /var/tmp/lane-nine/tools/rowstate.lib.sh; ROWWAIT_T0=$(date +%s)   # L9 12 Dec (XO: rows.py false-green fix): stop on STOPPED/INCOMPLETE/UNVERIFIED/RED/notrun, cap the wait
while :; do
  hits=""
  for p in $PRS; do
    hits+=$(python3 /home/reviewer/src/build-train/train/bin/rows.py $p 2>/dev/null </dev/null | while read -r l; do st=$(row_state_v "$l"); [ "$st" = PENDING ] && continue; e=$(grep -oE 'ended 20[0-9T:-]+Z' <<<"$l" | head -1); [[ "${e#ended }" > "$T0" ]] && printf '#%s %s %s %s\n' "$p" "$(awk '{print $1}' <<<"$l")" "$st" "$e"; done)
  done
  [ -n "$hits" ] && { date -u +%TZ; printf '%s' "$hits"; exit 0; }
  row_wait_expired && { date -u +%TZ; echo "TIMEOUT after ${ROWWAIT_MAX:-21600}s: no row ended"; exit 2; }
  sleep 90
done
