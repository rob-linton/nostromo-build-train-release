#!/bin/bash
# L6 25 Dec: squashrs.sh <PR> <head40> <base-PR head40 that landed as a squash> "<words>": mechanical restack on main when the stacked base landed as a squash (merge base = that head). Prints 0 when the change's own lines are the same. Bundle in l6-share.
cd /home/reviewer/src/sample_project6; O=$2 B=$3; git merge-base --is-ancestor $B $O || { echo "BASE NOT INSIDE"; exit 1; }
git fetch -q --no-write-fetch-head origin +refs/heads/main:refs/l2sim/main-now; M=$(git rev-parse refs/l2sim/main-now); T=$(git merge-tree --write-tree --merge-base=$B $M $O) || { echo "CONFLICT"; exit 1; }
own(){ git diff $1 $2 | grep -E '^[+-]' | grep -vE '^(\+\+\+|---)'; }
b0=$(git merge-tree --write-tree $B $(git merge-base $M $O) | head -1)   # main that O already holds is not O's own
C=$(git commit-tree $T -p $O -p $M -m "Merge main ${M:0:8} into #$1: $4; no hand part"); echo "NEW $C main ${M:0:8} own-lines-differ=$(diff <(own $b0 $O^{tree}) <(own $M $C) | wc -l)"
git update-ref refs/heads/l6-rs-$1 $C; git bundle create -q /var/tmp/l6-share/l6-rs-$1-${C:0:8}.bundle $M..refs/heads/l6-rs-$1; git update-ref -d refs/heads/l6-rs-$1; git update-ref refs/l2sim/l6-rs-$1 $C; echo /var/tmp/l6-share/l6-rs-$1-${C:0:8}.bundle
