#!/bin/bash
# L9 copy (handover 2 Dec 13:36Z): L9 clone, l9-ps worktrees, refs/l9/. Source: premerge-sim.sh
# L6 1 Dec: premerge-sim.sh <PR> <head40> <base-branch>: merge-tree vs base tip, check-anchors on the merge result vs on base tip, gated rows list.
set -uo pipefail; cd /home/reviewer/src/sample_project
p=$1; h=$2; br=$3
git fetch -q origin +pull/$p/head:refs/l9/pr$p "+refs/heads/$br:refs/l9/base-$p" || { hb=$(gh pr view $p -R ExampleOrg/sample_project --json headRefName -q .headRefName 2>/dev/null); [ -n "$hb" ] && git fetch -q origin "+refs/heads/$hb:refs/l9/pr$p" "+refs/heads/$br:refs/l9/base-$p" && echo "FETCH-FALLBACK head branch $hb (pull/$p/head missing on GitHub; L9 3 Dec)"; } || { echo "FETCH-FAIL"; exit 2; }
[ "$(git rev-parse refs/l9/pr$p)" = "$h" ] || { echo "HEAD-MOVED $(git rev-parse refs/l9/pr$p)"; exit 3; }
b=$(git rev-parse refs/l9/base-$p); echo "base $br ${b:0:12}"
t=$(git merge-tree --write-tree $b $h); rc=$?; echo "merge-tree rc=$rc"; [ $rc = 0 ] || exit 4
c=$(git commit-tree ${t%%$'\n'*} -p $b -m sim); for r in $b $c; do W=/var/tmp/l9-ps-$p-${r:0:8}; rm -rf $W; git worktree add -q --detach $W $r
 (cd $W && python3 Documentation/verification/check-anchors.py > /tmp/l9-ps-$p-${r:0:8}.txt 2>&1; echo "check-anchors ${r:0:8} rc=$? $(grep -E 'FAILED  ' /tmp/l9-ps-$p-${r:0:8}.txt | tr -s ' ')"; timeout 600 bash Documentation/verification/site/regenerate.sh --check > /tmp/l6-rg-$p-${r:0:8}.txt 2>&1; echo "regen ${r:0:8} rc=$? $(grep -cE ' differ$' /tmp/l6-rg-$p-${r:0:8}.txt) pages: $(grep -E ' differ$' /tmp/l6-rg-$p-${r:0:8}.txt | sed -E 's#.*/public/##; s/ differ//' | sort -u | md5sum | cut -c1-8)"); git worktree remove --force $W; done
grep -A3 'Drifted anchors' /tmp/l9-ps-$p-${c:0:8}.txt | grep -v '^$' | head -n 6
echo "gated rows: $(python3 /var/tmp/example-lane/rr/gated-rows.py /home/reviewer/src/sample_project $b $h | wc -l); gated-ok: $(head -c 120 /var/tmp/example-lane/gated-ok/$h 2>/dev/null || echo none)"
