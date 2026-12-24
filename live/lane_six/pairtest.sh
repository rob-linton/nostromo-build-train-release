#!/bin/bash
# L6 25 Dec: pairtest.sh <first> <second>: trial squash of <first> on main, then <second> merged onto that (XO's standing way); nothing pushed
cd /home/reviewer/src/sample_project6; M=$(git ls-remote origin refs/heads/main | cut -f1); git fetch -q origin $M; T=$(git merge-tree --write-tree $M $1 | head -1); C=$(git commit-tree $T -p $M -m trial); git merge-tree --write-tree --name-only $C $2 > /tmp/lane_six/pt.$$; echo "main ${M:0:8} $1 then $2 rc=$? $(grep CONFLICT /tmp/lane_six/pt.$$ | cut -c1-150)"; rm -f /tmp/lane_six/pt.$$
