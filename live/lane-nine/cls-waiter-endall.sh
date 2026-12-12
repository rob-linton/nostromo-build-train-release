#!/bin/bash
# cls-waiter-endall.sh <PR> <head8> <stem>...  (L9 10 Dec; XO: lift class number line <PR> when ALL its rows at <head8> have ENDED, any verdict)
P=$1; H8=$2; shift 2; STEMS="$*"
R=/home/reviewer/src/build-train/train/bin/rows.py
CR=/var/tmp/example-lane/rr/class-release.txt; CH=/var/tmp/example-lane/rr/CHANGES; LOG=/var/tmp/lane-nine/cls$P-waiter.log
. /var/tmp/lane-nine/tools/rowstate.lib.sh; ROWWAIT_T0=$(date +%s)   # L9 12 Dec (XO: rows.py false-green fix): stop on STOPPED/INCOMPLETE/UNVERIFIED/RED/notrun, cap the wait
while :; do
  out=$(python3 $R $P --all-heads 2>/dev/null); res=""; all=1
  for s in $STEMS; do row=$(grep -E "^$s-$H8-" <<<"$out" | head -1)
    st=$(row_state_v "$row"); if [ "$st" != PENDING ]; then res="$res $(awk '{print $1}' <<<"$row")=$st"; else all=0; fi; done
  [ $all = 1 ] && break
  row_wait_expired && { echo "$(date -u +%H:%M:%SZ) TIMEOUT after ${ROWWAIT_MAX:-21600}s: decided:$res; others PENDING (line KEPT; report to XO)" | tee -a "$LOG"; exit 2; }
  sleep 60
done
exec 9>/var/tmp/lane-nine/class-tidy/.class-release.lock; flock 9   # 10 Dec 09:03Z: two waiters wrote in the same second and one removal was lost
line=$(grep -m1 -E "^$P( |\$)" "$CR")
if [ -n "$line" ]; then
  old=$(md5sum "$CR"|cut -c1-8); cp -p "$CR" /var/tmp/lane-nine/class-tidy/class-release.bak-$(date -u +%Y%m%dT%H%M%SZ)-$P
  T=$(mktemp "$CR.XXXX"); grep -vxF -- "$line" "$CR" > "$T"; chmod --reference="$CR" "$T"; mv "$T" "$CR"; new=$(md5sum "$CR"|cut -c1-8)
  echo "$(date -u +%Y-%m-%dT%H:%M:%SZ) L9 class-release: removed '$P' (rows ended:$res; XO: out when all end); $old -> $new" >> "$CH"
fi
flock -u 9
echo "$(date -u +%H:%M:%SZ) REMOVED $P: rows ended:$res" | tee -a "$LOG"
