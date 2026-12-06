#!/bin/bash
# tl-release3.sh (L6 7 Dec 18:0xZ; observer ruling 04:58 via XO): re-queue /tmp/lane_six/tl-release3.list in order. METERING: an item is released
# only while (live tl waiters in the ordered table + tl rows running on both hosts, lanes' own included) < 10 and both load5 < 90. Each release
# runs its gate() in the background (it waits in the ordered queue with the class it was queued with); 90 s between releases so the new waiter
# is counted. Rule 3 (a tl waiter at the head with both hosts at 5): ALERT line; L6 takes it out by hand (literal pid). No picker/cap/class change.
# Pause: touch /tmp/lane_six/tl-release.pause. Done -> /tmp/lane_six/tl-release3.done; per-item output -> /tmp/lane_six/tl3/<tag>.out.
eval "$(sed -n 5,27p /tmp/lane_six/postcut-rows-541.sh)"
L=/tmp/lane_six/tl-release3.list; D=/tmp/lane_six/tl-release3.done; touch $D; W=$RR/slotpick-waiters.tsv; mkdir -p /tmp/lane_six/tl3
log() { echo "$(date -u +%TZ) $*"; }
tlc() { timeout 40 bash /var/tmp/lane-fleet/bh.sh $1 run 'n=0; for f in $(find ~/review_lane/detached -maxdepth 1 -name "*.sh" -mmin -300 2>/dev/null); do grep -q check-tests-lane $f || continue; grep -q DETACHED-END ${f%.sh}.log 2>/dev/null || n=$((n+1)); done; echo $n $(cut -d" " -f2 /proc/loadavg)' </dev/null 2>/dev/null; }
tlwait() { grep -E 'check-tests-lane|gf384|tl[0-9]{5}' $W 2>/dev/null | grep -v -E 'tlg[0-9]|tl[0-9]{5}g ' | awk -F'\t' '{print $1}' | sort -u | while read l; do p=${l##*|}; [[ "$p" =~ ^[0-9]+$ ]] && ps -p $p >/dev/null 2>&1 && echo "$l"; done; }
rel() { local p=$1 h=$2 t=$3 o; o=$(gate $p $h $t 1 "scripts/check-tests-lane.sh" </dev/null); echo "$(date -u +%TZ) $o" >> /tmp/lane_six/tl3/$t.out; echo "$o" | grep -q DETACHED-LAUNCH && log "STARTED $t: $o" || log "NOT-STARTED $t: $o"; }
log "TL-RELEASE3 START items=$(grep -c -v '^#' $L)"
grep -v '^#' $L | { while IFS=$'\t' read n k p h t s; do
  grep -qx "$t" $D && continue
  okhead $p $h $t </dev/null || { echo "$t" >> $D; log "SKIP-MOVED $t"; continue; }
  for i in $(seq 1 3000); do
    [ -e /tmp/lane_six/tl-release.pause ] && { sleep 60; continue; }
    w=$(tlwait | wc -l); a=$(tlc worker_a); b=$(tlc worker_b); set -- $a; t1=${1:-99} l1=${2:-0}; set -- $b; t2=${1:-99} l2=${2:-0}
    tot=$((w+t1+t2))
    [ $t1 -ge 5 ] && [ $t2 -ge 5 ] && [ $w -gt 0 ] && log "ALERT both hosts at 5 tl with $w tl waiting: check the head (rule 3)"
    if [ $tot -lt 10 ] && awk -v a="$l1" -v b="$l2" 'BEGIN{exit !(a<90 && b<90)}'; then break; fi
    [ $((i % 10)) = 1 ] && log "WAIT $t: waiting=$w i1 run=$t1 load5=$l1 i2 run=$t2 load5=$l2 total=$tot (release at <10)"; sleep 60
  done
  log "RELEASE $n $t #$p ${h:0:8} (waiting=$w i1=$t1 i2=$t2 total=$tot)"; echo "$t" >> $D
  rel $p $h $t &
  sleep 90
done
log "TL-RELEASE3 ALL-RELEASED; waiting for the last launches"; wait; }; log "TL-RELEASE3-END"
