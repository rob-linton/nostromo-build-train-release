#!/usr/bin/env bash
# Fleet box, every 5 min (fsched-sync.timer): put the loop script on buildnode_a, start the loop if it is not running,
# and copy its result files to /var/tmp/example-lane/rr/lintcut/state/node_d/ (where L6's grader reads them, L6 15 Dec).
set -u
S=/home/reviewer/src/build-train/train/node_d
OUT=/var/tmp/example-lane/rr/lintcut/state/node_d
H=contact-489077@example.invalid
umask 077; K=$(mktemp -d /tmp/fsched-k.XXXXXX); trap 'shred -u "$K"/* 2>/dev/null; rmdir "$K"' EXIT
/nonexistent/review/credential-helper-disabled get /example/disabled --out "$K/b1" >/dev/null 2>&1 || { echo "no buildnode_a key"; exit 1; }
O="-i $K/b1 -o IdentitiesOnly=yes -o BatchMode=yes -o StrictHostKeyChecking=yes -o UserKnownHostsFile=/var/tmp/lane-nine/offload/known_hosts -o ConnectTimeout=20"
# copy to a new file then rename, so a running loop keeps reading its own copy
scp -q $O "$S/sched-loop.sh" $H:fsched/sched-loop.sh.new || exit 1
# the step list, and lane 6's live lint generator and buildcheck step file (read by each new pass)
# (into fsched/.in/ and then moved: a source file that is read-only arrives read-only, and scp cannot overwrite it in place)
ssh $O $H 'mkdir -p ~/fsched/.in && chmod -R u+w ~/fsched/.in' || exit 1
scp -q $O "$S/steps.txt" /var/tmp/example-lane/rr/lintcut/gen-lint-steps.py /var/tmp/example-lane/rr/lintcut/buildcheck-steps.txt $H:fsched/.in/ || exit 1
ssh $O $H 'cd ~/fsched && mv sched-loop.sh.new sched-loop.sh && mv -f .in/steps.txt .in/gen-lint-steps.py .in/buildcheck-steps.txt . && if flock -n loop.lock true; then setsid nohup bash sched-loop.sh >> loop.out 2>&1 < /dev/null & echo "LOOP-STARTED $(date -u +%FT%TZ)"; fi; tail -n 2 loop.log 2>/dev/null'
mkdir -p "$OUT"; umask 022
rsync -a -e "ssh $O" $H:fsched/res/ "$OUT/"
