#!/bin/bash
# cls-waiter-end.sh <PR> <head8> <stem>  (L9 10 Dec 08:4xZ; XO: lift class number line <PR> the moment its row ENDS, any verdict; v2 09:0xZ: matches the line by its first token, comment allowed)
P=$1; H8=$2; S=$3
R=/home/reviewer/src/build-train/train/bin/rows.py
CR=/var/tmp/example-lane/rr/class-release.txt; CH=/var/tmp/example-lane/rr/CHANGES; LOG=/var/tmp/lane-nine/cls$P-waiter.log
. /var/tmp/lane-nine/tools/rowstate.lib.sh; ROWWAIT_T0=$(date +%s)   # L9 12 Dec (XO: rows.py false-green fix): stop on STOPPED/INCOMPLETE/UNVERIFIED/RED/notrun, cap the wait
until row=$(python3 $R $P --all-heads 2>/dev/null | grep -E "^$S-$H8-" | head -1); [ "$(row_state_v "$row")" != PENDING ]; do
  row_wait_expired && { echo "$(date -u +%H:%M:%SZ) TIMEOUT after ${ROWWAIT_MAX:-21600}s: $S-$H8 still PENDING (line KEPT; report to XO)" | tee -a "$LOG"; exit 2; }; sleep 60; done
st=$(row_state_v "$row"); rt=$(awk '{print $1}' <<<"$row")
exec 9>/var/tmp/lane-nine/class-tidy/.class-release.lock; flock 9   # 10 Dec 09:03Z: two waiters wrote in the same second and one removal was lost
line=$(grep -m1 -E "^$P( |\$)" "$CR")
if [ -n "$line" ]; then
  old=$(md5sum "$CR"|cut -c1-8); cp -p "$CR" /var/tmp/lane-nine/class-tidy/class-release.bak-$(date -u +%Y%m%dT%H%M%SZ)-$P
  T=$(mktemp "$CR.XXXX"); grep -vxF -- "$line" "$CR" > "$T"; chmod --reference="$CR" "$T"; mv "$T" "$CR"; new=$(md5sum "$CR"|cut -c1-8)
  echo "$(date -u +%Y-%m-%dT%H:%M:%SZ) L9 class-release: removed '$P' (row $rt ENDED $st; XO: lift when it ends); $old -> $new" >> "$CH"
fi
flock -u 9
echo "$(date -u +%H:%M:%SZ) REMOVED $P: row $rt ENDED $st" | tee -a "$LOG"
