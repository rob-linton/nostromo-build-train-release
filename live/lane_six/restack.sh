#!/bin/bash
# L6 24 Dec: restack.sh <PR> <head> <old base head> <new base> <words>: own change on the new base; prints patch ids AND the remerge diff size (XO: a patch id alone hides a resolved conflict).
cd /home/reviewer/src/sample_project6; H=$(git rev-parse $2) O=$(git rev-parse $3) N=$(git rev-parse $4)
o=$(git merge-tree --write-tree --merge-base=$O $N $H); echo "$o" | grep CONFLICT && { echo "#$1 NEEDS A HAND"; exit 1; }
C=$(git commit-tree $(echo "$o" | head -1) -p $H -p $N -m "Merge $5 into #$1 (its base landed squashed); its own change is kept whole"); git update-ref refs/l2sim/l6-rs-$1 $C
echo "#$1 $C patch-id own $(git diff $O $H | git patch-id --stable | cut -c1-8) now $(git diff $N $C | git patch-id --stable | cut -c1-8); remerge: $(git show --remerge-diff --format= $C | grep -c '^remerge CONFLICT') file(s), $(git show --remerge-diff --format= $C | grep -c '^-<<<<<<<') hunk(s) resolved to this branch's side"
git bundle create -q /var/tmp/xo-handoff/l6-rs-$1-${C:0:8}.bundle refs/l2sim/l6-rs-$1 ^$H; chmod 664 /var/tmp/xo-handoff/l6-rs-$1-${C:0:8}.bundle; sha256sum /var/tmp/xo-handoff/l6-rs-$1-${C:0:8}.bundle
