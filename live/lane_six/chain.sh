#!/bin/bash
# chain.sh <sha>... : land the heads one after another on main as squashes, in memory only: CLEAN or the files that clash. L6 26 Dec
cd /home/reviewer/src/sample_project6; M=$(git rev-parse refs/l6o/mainnow)
for h in "$@"; do O=$(git merge-tree --write-tree $M $h); r=$?; T=$(head -1 <<<"$O"); [ $r = 0 ] && { M=$(git commit-tree $T -p $M -m x); echo "CLEAN ${h:0:8}"; } || echo "CLASH ${h:0:8}: $(grep -oE 'conflict in .*' <<<"$O" | sed 's/conflict in //' | xargs -n1 basename | tr '\n' ' ')"; done
