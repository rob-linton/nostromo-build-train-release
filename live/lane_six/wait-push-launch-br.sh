#!/bin/bash
# wait-push-launch-br BRANCH SHA40 LAUNCHER N: when ls-remote pull/PR/head == SHA40, launch the prepared launcher once
p=$1 h=$2 L=$(readlink -f "$3") N=$4; [ -f "$L" ] || { echo "NO-LAUNCHER $3"; exit 2; }; end=$(( $(date +%s) + 1700 ))
while [ $(date +%s) -lt $end ]; do
  r=$(git -C /home/reviewer/src/sample_project6 ls-remote origin refs/heads/$p 2>/dev/null | cut -f1)
  if [ "$r" = "$h" ]; then systemd-run --user --unit=l6-launch-$N --collect -p WorkingDirectory=/var/tmp/example-lane/rr bash $L 2>&1 | tail -n1; echo "$(date -u +%TZ) PUSHED #$p ${h:0:8} -> LAUNCHED $N"; exit 0; fi
  sleep 30
done; echo "wait-push-launch window over #$p (remote=${r:0:8})"
