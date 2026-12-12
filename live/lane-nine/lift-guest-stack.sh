#!/bin/bash
# L9 12 Dec: lift the hold-int line of each Guest-stack PR when the PR before it MERGES (gh state MERGED). One line per lift, at a signer gap.
cd /var/tmp/lane-nine; RR=/var/tmp/example-lane/rr
lift() { local p=$1 pred=$2
  until [ "$(gh pr view $pred -R ExampleOrg/sample_project --json state -q .state 2>/dev/null)" = MERGED ]; do sleep 60; done
  for i in $(seq 1 600); do pgrep -f '^python3 .*autosign-l9.py --sign' >/dev/null || break; sleep 3; done
  TS=$(date -u +%Y%m%dT%H%M%SZ); n=$(grep -cE "^$p " $RR/hold-int.txt)
  [ "$n" = 1 ] || { echo "$(date -u +%H:%M:%SZ) #$p hold lines=$n (expected 1): not touched"; return 1; }
  cp -p $RR/hold-int.txt $RR/hold-int.txt.bak-l9-lift$p-$TS && grep -vE "^$p " $RR/hold-int.txt > $RR/hold-int.txt.new.$$ && chmod --reference=$RR/hold-int.txt $RR/hold-int.txt.new.$$ && mv $RR/hold-int.txt.new.$$ $RR/hold-int.txt
  echo "$(date -u +%Y-%m-%dT%H:%M:%SZ) L9 hold-int LIFT #$p (#$pred MERGED; XO Guest-stack order); bak hold-int.txt.bak-l9-lift$p-$TS" >> CHANGES.md
  echo "$(date -u +%H:%M:%SZ) LIFTED #$p after #$pred merged"; }
lift 15238 15228 && lift 15255 15238
