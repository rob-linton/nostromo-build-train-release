#!/bin/bash
# crall-when-settled3.sh <cut40> (L6 9 Dec 02:3xZ; observer ruling 13:23 AEDT via XO: crall on EITHER host, the cap of 5 stays).
# A copy of crall-when-settled2.sh (72ad8da4) with two changes:
# (1) It polls BOTH hosts every 60 s. A host QUALIFIES only under the observer's STEADY test (13:3x AEDT via XO): its 5-minute
#     load has been under 85 for ten minutes (the last 10 of this script's own 60 s samples, none missing, all < 85) AND its
#     starts are not rising (observer revision via XO, no picker throttling): starts in the last 25 min <= 1.5 x starts in the
#     25 min before that, AND that earlier count >= 5 (not coming out of a lull). Starts = LAUNCHED lines for that host's IP in
#     rr/placements.log (L6's launches, which is what placements.log records). WAY OUT: 30 min after this script starts (the
#     XO's GO), a host whose latest load5 < 85 qualifies anyway, and the launch line says WAYOUT. With one qualifying host, slotpick gets that host's heavy letters.
#     With both, it gets the host running FEWER whole-suite rows at that second (tie: lower load5). The count is slotpick's own
#     rule: row scripts under ~/review_lane/detached from the last 300 min with no DETACHED-END whose script names check-tests-lane.
# (2) SLOTPICK_KIND=tests-lane, so slotpick's TL-CAP (whole-suite cap, rr/TL-CAP) applies to crall too. The old hint
#     "crall-<8> <sha>" did not match the TL-KIND test.
# The launch line is unchanged from v2: L6_SLOT=$s bash queue-X-gaterow.sh $S crall scripts/check-tests-lane.sh+--all
set -u; S=${1:?cut40}; [ ${#S} = 40 ] || { echo NEED-FULL-SHA; exit 2; }; cd /var/tmp/example-lane/rr; end=$(( $(date +%s) + 6900 ))
declare -A LET=([worker_a]="g a c b d h i p x" [worker_b]="0 1 n 2c 2g") IP=([worker_a]=198.51.100.66 [worker_b]=198.51.100.15) HIST=()
starts25() { local c; c=$(date -u -d "25 min ago" +%FT%TZ); awk -v c="$c" -v ip="$1" '$1>=c && $2=="LAUNCHED" && $4==ip' placements.log | wc -l; }
startsprev() { local a b; a=$(date -u -d "50 min ago" +%FT%TZ); b=$(date -u -d "25 min ago" +%FT%TZ); awk -v a="$a" -v b="$b" -v ip="$1" '$1>=a && $1<b && $2=="LAUNCHED" && $4==ip' placements.log | wc -l; }
t0=$(date +%s); WAY=
RD='l=$(cut -d" " -f2 /proc/loadavg); n=0; cd ~/review_lane/detached 2>/dev/null && for f in $(find . -maxdepth 1 -name "*.sh" -mmin -300); do grep -q "^DETACHED-END" "${f%.sh}.log" 2>/dev/null && continue; grep -q check-tests-lane "$f" && n=$((n+1)); done; echo "$l $n"'
while [ $(date +%s) -lt $end ]; do
  declare -A L5=() TC=() ST=() WH=(); el=(); WAY=""
  for h in worker_a worker_b; do o=$(timeout 60 bash /var/tmp/lane-fleet/bh.sh $h run "$RD" </dev/null 2>/dev/null | tail -n 1)
    L5[$h]=${o%% *}; TC[$h]=${o##* }
    v=${L5[$h]}; awk -v l="$v" 'BEGIN{exit !(l+0>0)}' || v=X; HIST[$h]=$(echo ${HIST[$h]:-} $v | awk '{for(i=(NF>10?NF-9:1);i<=NF;i++) printf "%s ", $i}')
    st=$(starts25 ${IP[$h]}); sp=$(startsprev ${IP[$h]}); ST[$h]="$st/$sp"
    if echo "${HIST[$h]}" | awk '{if (NF<10) exit 1; for(i=1;i<=NF;i++) if ($i=="X" || $i+0>=85) exit 1}' && [ "$sp" -ge 5 ] && awk -v a="$st" -v b="$sp" 'BEGIN{exit !(a <= 1.5*b)}' && [[ "${TC[$h]}" =~ ^[0-9]+$ ]]; then el+=($h)
    elif [ $(( $(date +%s) - t0 )) -ge 1800 ] && [ "$v" != X ] && awk -v l="$v" 'BEGIN{exit !(l+0<85)}' && [[ "${TC[$h]}" =~ ^[0-9]+$ ]]; then el+=($h); WH[$h]=1; fi; done
  if [ ${#el[@]} -eq 0 ]; then echo "$(date -u +%TZ) wait: no STEADY host (i1 load5 ${L5[worker_a]:-?} starts25 ${ST[worker_a]:-?} tl ${TC[worker_a]:-?} hist[${HIST[worker_a]:-}]; i2 load5 ${L5[worker_b]:-?} starts25 ${ST[worker_b]:-?} tl ${TC[worker_b]:-?} hist[${HIST[worker_b]:-}])"; sleep 60; continue; fi
  H=${el[0]}
  if [ ${#el[@]} -eq 2 ]; then
    if [ "${TC[worker_b]}" -lt "${TC[worker_a]}" ]; then H=worker_b
    elif [ "${TC[worker_b]}" -eq "${TC[worker_a]}" ] && awk -v a="${L5[worker_b]}" -v b="${L5[worker_a]}" 'BEGIN{exit !(a+0<b+0)}'; then H=worker_b
    else H=worker_a; fi; fi
  [ -n "${WH[$H]:-}" ] && WAY="WAYOUT(30 min, load5<85, STEADY not passed) "
  s=$(SLOTPICK_KIND=tests-lane SLOTPICK_HOLD_OK=1 SLOTPICK_TAGHINT="crall-${S:0:8} $S" bash slotpick.sh ${LET[$H]} </dev/null 2>/dev/null)
  if [ -n "$s" ] && [ "$s" != HOLD ]; then echo "$(date -u +%TZ) ${WAY}PICK $s $H load5=${L5[$H]} tl=${TC[$H]} (i1 ${L5[worker_a]}/${TC[worker_a]} i2 ${L5[worker_b]}/${TC[worker_b]})"
    L6_SLOT=$s bash queue-X-gaterow.sh $S crall scripts/check-tests-lane.sh+--all 2>&1 | grep -E 'DETACHED-LAUNCH|ERROR|could not|TIMEOUT' | cut -c1-160
    echo "$(date -u +%FT%TZ) L6 launched crall-${S:0:8}-$s ${WAY}(39 cut --all, $H load5 ${L5[$H]} starts25 ${ST[$H]} tl ${TC[$H]}, either-host STEADY rule, observer 13:23/13:3x AEDT)" >> CHANGES.md; exit 0; fi
  echo "$(date -u +%TZ) wait: slotpick HOLD on $H (load5 ${L5[$H]} tl ${TC[$H]})"; sleep 60; done; echo "CRALL-WAIT-END no launch"
