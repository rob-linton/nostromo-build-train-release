#!/bin/bash
# L9 12 Dec: DOC-CLAIMS-INHERITED evidence per PR: checker at head and at the true merge-base; PR files vs baseline/api-manual.
G=/var/tmp/lane-nine/dryG.git
for p in "$@"; do
  read H B <<<"$(gh pr view $p -R ExampleOrg/sample_project --json headRefOid,baseRefName -q '"\(.headRefOid) \(.baseRefName)"')"
  git --git-dir=$G rev-parse -q --verify $H^{commit} >/dev/null || git --git-dir=$G fetch -q origin "+refs/pull/$p/head:refs/l9/pr/$p" 2>/dev/null
  T=$(gh api repos/ExampleOrg/sample_project/commits/$B -q .sha); git --git-dir=$G rev-parse -q --verify $T^{commit} >/dev/null || git --git-dir=$G fetch -q origin "$B" 2>/dev/null
  MB=$(git --git-dir=$G merge-base $H $T)
  touch_=$(git --git-dir=$G diff --name-only $MB $H | grep -cE '^docs/api-manual/|^scripts/classification-doc-claims-baseline\.tsv$|^scripts/check-classification-doc-claims\.py$')
  out="#$p head=$H base=$B tip=${T:0:8} mb=$MB touches-baseline/api-manual/checker=$touch_"
  for x in H MB; do c=${!x}; d=/var/tmp/lane-nine/wt-dci-$p-$x; git --git-dir=$G worktree add -q -f --detach $d $c 2>/dev/null
    v=$(cd $d && timeout 150 python3 scripts/check-classification-doc-claims.py 2>&1 | grep -E 'BASELINE GREW|VERDICT' | sed -E 's/checked=[0-9]+ //' | tr '\n' ' ' | cut -c1-400)
    git --git-dir=$G worktree remove --force $d; out="$out
  $x: $v"; done
  echo "$out"
done
