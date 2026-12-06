#!/bin/bash
# tl-release.sh (L6 7 Dec 17:3xZ; XO 04:27 AEDT, observer direction): re-queue the held tests-lane rows of /tmp/lane_six/tl-release.list in order.
# ONE tl waiting at a time: an item is released only when no live tl waiter is in the ordered table, and the next only after it has
# LAUNCHED (gate() returns after DETACHED-LAUNCH). RESERVE (until /tmp/lane_six/tl-release.noreserve exists): release only when EVERY host's
# TLCOUNT (slotpick's own count) is <= TL-CAP-3, so two full-suite places per host stay free for R37 tl rows after the launch lands.
# Rule 4 (a tl at the head with the cap full) and >1 waiting tl: the driver writes ALERT lines; L6 takes the waiter out by hand (literal pid).
# Pause: touch /tmp/lane_six/tl-release.pause. Done items -> /tmp/lane_six/tl-release.done. No picker/cap/load-hold change.
eval "$(sed -n 5,27p /tmp/lane_six/postcut-rows-541.sh)"
L=/tmp/lane_six/tl-release.list; D=/tmp/lane_six/tl-release.done; touch $D; W=$RR/slotpick-waiters.tsv
I1=" 1c 1d d b e z g p x r 1e j a i c k f s q h 1b y "
log() { echo "$(date -u +%TZ) $*"; }
tlc() { timeout 40 bash /var/tmp/lane-fleet/bh.sh $1 run 'n=0; for f in $(find ~/review_lane/detached -maxdepth 1 -name "*.sh" -mmin -300 2>/dev/null); do grep -q check-tests-lane $f || continue; grep -q DETACHED-END ${f%.sh}.log 2>/dev/null || n=$((n+1)); done; echo $n $(cut -d" " -f2 /proc/loadavg)' </dev/null 2>/dev/null; }
tlwait() { grep -E 'check-tests-lane|gf384|tl[0-9]{5}' $W 2>/dev/null | grep -v -E 'tlg[0-9]|tl[0-9]{5}g ' | awk -F'\t' '{print $1}' | sort -u | while read l; do p=${l##*|}; [[ "$p" =~ ^[0-9]+$ ]] && ps -p $p >/dev/null 2>&1 && echo "$l"; done; }
CAP=$(awk 'NF && $1 !~ /^#/ {print $1; exit}' $RR/TL-CAP); [[ "$CAP" =~ ^[0-9]+$ ]] || CAP=5
log "TL-RELEASE START cap=$CAP items=$(grep -c -v '^#' $L)"
grep -v '^#' $L | while IFS=$'\t' read n k p h t s; do
  grep -qx "$t" $D && continue
  okhead $p $h $t </dev/null || { echo "$t SKIP-MOVED" >> $D; continue; }
  if [ "$k" = tl ]; then
    for i in $(seq 1 2000); do
      [ -e /tmp/lane_six/tl-release.pause ] && { sleep 60; continue; }
      w=$(tlwait); [ -n "$w" ] && { [ $(echo "$w" | wc -l) -gt 1 ] && log "ALERT >1 tl waiting: $(echo "$w" | tr '\n' ';' | cut -c1-200)"; sleep 60; continue; }
      a=$(tlc worker_a); b=$(tlc worker_b); set -- $a; t1=${1:-99} l1=${2:-0}; set -- $b; t2=${1:-99} l2=${2:-0}
      lim=$((CAP-3)); [ -e /tmp/lane_six/tl-release.noreserve ] && lim=$((CAP-1))
      if [ "$t1" -le $lim ] && [ "$t2" -le $lim ] && awk -v a="$l1" -v b="$l2" 'BEGIN{exit !(a<90 && b<90)}'; then break; fi
      [ $((i % 10)) = 1 ] && log "WAIT $t: i1 tl=$t1 load5=$l1, i2 tl=$t2 load5=$l2 (release at <=$lim each)"; sleep 60
    done
    log "RELEASE $n $t #$p ${h:0:8} (i1 tl=$t1, i2 tl=$t2)"
  else log "RELEASE $n $t #$p ${h:0:8} (non-tl gate row)"; fi
  for try in 1 2 3; do
    if [ "$k" = tl ]; then o=$(gate $p $h $t 1 "scripts/check-tests-lane.sh" </dev/null)
    else o=$(L6_GATEROW_CMDLINE=1 L6_GATEROW_ROOT_CWD=1 gate $p $h $t 0 "scripts/check-bin-target-tests.sh scripts/check-integration-targets-compile.sh scripts/check-consumer-workspaces-compile.sh scripts/check-consumer-workspaces-test.sh" </dev/null); fi
    echo "$o" | grep -q 'no pick' || break; log "NO-PICK $n $t try $try: $o"
  done
  echo "$o" | grep -q DETACHED-LAUNCH && log "STARTED $n: $o" || log "NOT-STARTED $n: $o"; echo "$t" >> $D
done
log "TL-RELEASE-END"
