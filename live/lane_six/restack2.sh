#!/bin/bash
# L6 24 Dec: restack2.sh <PR> <head> <base PR head in it> <new main>: as restack.sh, when the branch ALSO took main in: old base = clean merge of the base PR head and the newest main it holds.
cd /home/reviewer/src/sample_project6; H=$(git rev-parse $2) P=$(git rev-parse $3) N=$(git rev-parse $4); Q=$(git merge-base $H $N)
b=$(git merge-tree --write-tree $P $Q) || { echo "#$1 base merge not clean"; echo "$b" | grep CONFLICT; exit 1; }
O=$(git commit-tree $(echo "$b" | head -1) -p $P -p $Q -m base); echo "old base = ${P:0:8} + main ${Q:0:8}"; echo "own files: $(git diff --name-only $O $H | wc -l)"
bash /tmp/lane_six/restack.sh $1 $H $O $N "main ${N:0:8}"
