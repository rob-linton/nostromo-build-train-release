#!/bin/bash
cd /var/tmp/lane-nine; G=$PWD/dryG.git; timeout 100 git --git-dir=$G fetch -q origin integration/ExampleOrg-agents:refs/l9/int 2>&1|tail -1; N=$(git --git-dir=$G rev-parse refs/l9/int); MAIN=$(git --git-dir=$G rev-parse refs/l9/main); echo "int ${N:0:8}"
for x in 14993:7384ab369315b91e9603e5ae96cc7b689419e8d1 14943:7ac40c9ce81fa04e2f720992bf8f677e1b7fb184; do
  p=${x%:*}; H=${x#*:}; git --git-dir=$G cat-file -e $H 2>/dev/null || timeout 100 git --git-dir=$G fetch -q $( [ $p = 14993 ] && echo /var/tmp/l4-rs14993 || echo /var/tmp/l4-r14943/wt ) $H:refs/l9/rs5-$p-${H:0:8} 2>&1 | tail -1
  echo "######## #$p ${H:0:8}"
  MC=$(git --git-dir=$G log --merges -1 --format=%H $H); FT=$(git --git-dir=$G merge-tree --write-tree --name-only $(git --git-dir=$G log -1 --format=%P $MC) | head -1)
  echo "merge ${MC:0:8} vs fresh non-doc: $(git --git-dir=$G diff --name-only $FT $MC | grep -vE '^Documentation/|\.md$|\.html$' | tr '\n' ' ')"
  echo "after-merge commits non-doc: $(git --git-dir=$G diff --name-only $MC $H | grep -vE '^Documentation/|\.md$|\.html$' | tr '\n' ' ')"
  git --git-dir=$G merge-tree --write-tree $N $H >/dev/null 2>&1; echo "mt=$?"; MO_GIT=$G bash check-migration-order.sh $H $N 2>&1 | tail -1 | cut -c1-110
  W=wt-rc4-$p; [ -d $W ] || git --git-dir=$G worktree add -q --detach $W $H; (cd $W && git checkout -q --detach $H && timeout 200 python3 Documentation/verification/check-anchors.py 2>&1 | tail -1 | cut -c1-60; timeout 60 python3 scripts/build-api-catalogue.py --check 2>&1 | tail -1 | cut -c1-45)
  git --git-dir=$G worktree remove --force $W >/dev/null 2>&1   # XO 12 Dec disk: never left behind
  o=$(timeout 200 bash /var/tmp/example-lane/rr/premerge-preview-hold.sh --git-dir $G --base $N --head $H --pr $p --subject recheck --main $MAIN 2>&1); echo "premerge rc=$? $(echo "$o"|tail -1|cut -c1-80)"
  echo "trailers $(git --git-dir=$G log --format=%B $N..$H | grep -ciE '^(co-authored-by|🤖 generated)')"
done
f=backend/crates/sample_project-db/tests/pr_2026_12_08_notification_type_check_upgrade_order_tests.rs
echo RECHECK5-DONE
