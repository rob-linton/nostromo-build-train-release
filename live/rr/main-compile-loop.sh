#!/bin/bash
# L6 24 Dec 2026 (observer via XO: L6 places and watches the stand-in compile rows on main). Drives L9's mainloop.sh UNCHANGED.
# Waits until L9's own loop (pid $1) is gone, then takes over row $3 at tip $2 launched at epoch $4. One loop only (flock).
# Out: /tmp/lane_six/ml/loop.log. Stops on a launch failure or on node_a's own verdict; after a red it goes on when main moves.
exec 9>/tmp/lane_six/ml/lock; flock -n 9 || { echo "ALREADY RUNNING"; exit 1; }
P=$1 tip=$2 n=$3 lt=$4; D=/var/tmp/lane-nine/maintier; say(){ echo "$(date -u +%FT%TZ) L6LOOP $*"; }
while [ -d /proc/$P ] && grep -qa mainloop.sh /proc/$P/cmdline; do sleep 5; done; say "TOOK OVER after pid $P, row $n ${tip:0:12}"
while :; do
  O=$(mktemp /tmp/lane_six/ml/run.XXXX); bash $D/mainloop.sh $tip $n $lt 2>&1 9>&- | tee $O; rc=${PIPESTATUS[0]}; out=$(cat $O); rm -f $O
  l=$(grep -E ' PLACED row [0-9]+ ' <<< "$out" | tail -1); [ -n "$l" ] && { n=$(sed -E 's/.*PLACED row ([0-9]+) .*/\1/' <<< "$l"); tip=$(cat $D/tip-main); lt=$(date +%s -d "${l%% *}"); }
  case $rc in
   0) if grep -q "STOP: node_a" <<< "$out"; then   # XO 24 Dec: stop only at node_a's verdict on a main that holds the cure commit (file cure-sha: its merge commit)
        cs=$(cat /tmp/lane_six/ml/cure-sha 2>/dev/null); v=$(grep -oE '\b[0-9a-f]{8,40}\b' <<< "$(grep "STOP: node_a" <<< "$out")" | while read -r x; do [ -n "$cs" ] && git -C /home/reviewer/src/sample_project6 merge-base --is-ancestor $cs $x 2>/dev/null && echo $x; done | head -1)
        [ -n "$v" ] && { say "STOPPED: node_a gave a verdict on $v, which holds the cure"; exit 0; }; say "NODE_A VERDICT without the cure: going on"; export SEEN0=$(date +%s); fi; if grep -q "main unmoved" <<< "$out"; then :; fi;;
   5) ;;
   3) say "RED-OR-NO-VERDICT row $n ${tip:0:12}"; while :; do new=$(git -C /home/reviewer/src/sample_project6 ls-remote origin refs/heads/main | cut -f1); [ -n "$new" ] && [ "$new" != "$tip" ] && break; sleep 45; done
      n=$((n+1)); tip=$new; sf=steps-shipped.txt; [ $((n % 3)) = 0 ] && sf=steps-main.txt; ( cd $D && bash ../row.sh l9maincompile "$tip" $sf > last-launch.txt 2>&1 ) || { say "LAUNCH FAILED row $n"; exit 4; }; echo "$tip" > $D/tip-main; lt=$(date +%s); say "PLACED row $n ${tip:0:12} $sf (after a red)";;
   *) say "ENDED rc=$rc"; exit $rc;; esac
done
