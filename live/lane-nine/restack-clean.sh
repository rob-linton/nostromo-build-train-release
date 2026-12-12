#!/bin/bash
# restack-clean.sh <tag> <head40> <tip40> <srcdir> : fetch, oracle vs fresh merge of the head's parents, mt onto tip, MO, anchors (worktree), catalogue
T=$1 H=$2 TIP=$3 SRC=$4; G=/var/tmp/lane-nine/dryG.git
git --git-dir=$G cat-file -e $H 2>/dev/null || timeout 100 git --git-dir=$G fetch -q $SRC $H:refs/l9/rs-$T 2>&1 | tail -1
git --git-dir=$G cat-file -e $H || { echo NO-OBJECT; exit 2; }
P=$(git --git-dir=$G log -1 --format=%P $H); echo "parents: $P"
set -- $P; out=$(git --git-dir=$G merge-tree --write-tree --name-only $1 $2); r=$?; FT=$(echo "$out" | head -1); echo "fresh-merge rc=$r conflicts=$(echo "$out" | sed -n '2,/^$/p' | grep -c .)"
echo "-- head vs fresh merge, outside Documentation/verification:"; git --git-dir=$G diff --stat $FT $H -- . ':!Documentation/verification' | tail -15
echo "-- non-doc files differing from fresh merge:"; git --git-dir=$G diff --name-only $FT $H | grep -vE '^Documentation/|\.md$' | head
out2=$(git --git-dir=$G merge-tree --write-tree $TIP $H); r2=$?; echo "mt onto tip ${TIP:0:8} rc=$r2"
MO_GIT=$G bash /var/tmp/lane-nine/check-migration-order.sh $H $TIP 2>&1 | tail -1
W=/var/tmp/lane-nine/wt-rs-$T-$$; trap 'cd /; git --git-dir=$G worktree remove --force $W >/dev/null 2>&1; git --git-dir=$G worktree prune' EXIT; git --git-dir=$G worktree add -q --detach $W $H 2>&1 | tail -1; cd $W && git checkout -q --detach $H   # XO 12 Dec disk: removed on EXIT
timeout 200 python3 Documentation/verification/check-anchors.py > /tmp/l9rs-$T.anc 2>&1; echo "anchors rc=$? $(tail -n1 /tmp/l9rs-$T.anc | cut -c1-80)"
[ -f scripts/build-api-catalogue.py ] && timeout 60 python3 scripts/build-api-catalogue.py --check 2>&1 | tail -1
[ -f scripts/check-preview-manual-hold.sh ] && bash scripts/check-preview-manual-hold.sh 2>&1 | tail -1 | cut -c1-100
