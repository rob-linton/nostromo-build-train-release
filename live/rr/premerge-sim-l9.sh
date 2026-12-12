#!/bin/bash
# L9 copy (handover 2 Dec 13:36Z): L9 clone, l9-ps worktrees, refs/l9/. Source: premerge-sim.sh
# L6 1 Dec: premerge-sim.sh <PR> <head40> <base-branch>: merge-tree vs base tip, check-anchors on the merge result vs on base tip, gated rows list.
set -uo pipefail; cd /home/reviewer/src/sample_project
p=$1; h=$2; br=$3
git fetch -q origin +pull/$p/head:refs/l9/pr$p "+refs/heads/$br:refs/l9/base-$p" || { hb=$(gh pr view $p -R ExampleOrg/sample_project --json headRefName -q .headRefName 2>/dev/null); [ -n "$hb" ] && git fetch -q origin "+refs/heads/$hb:refs/l9/pr$p" "+refs/heads/$br:refs/l9/base-$p" && echo "FETCH-FALLBACK head branch $hb (pull/$p/head missing on GitHub; L9 3 Dec)"; } || { echo "FETCH-FAIL"; exit 2; }
[ "$(git rev-parse refs/l9/pr$p)" = "$h" ] || { echo "HEAD-MOVED $(git rev-parse refs/l9/pr$p)"; exit 3; }
b=$(git rev-parse refs/l9/base-$p); echo "base $br ${b:0:12}"
t=$(git merge-tree --write-tree $b $h); rc=$?; echo "merge-tree rc=$rc"; [ $rc = 0 ] || exit 4
c=$(git commit-tree ${t%%$'\n'*} -p $b -m sim)
# L9 12 Dec (Captain 09:06:40Z "stop committing generated pages in PRs, generate them at the cut"; both branches; port of L6 main
# premerge-sim.sh a1780aeb): check-anchors and regenerate --check run at the cut, not per PR, unless the net change touches the
# anchor/regen tooling below. Prints "check-anchors <c8> MOVED-TO-CUT" / "regen <c8> MOVED-TO-CUT", which automerge-l9.sh accepts.
# PREMERGE_ANCHORS_ALWAYS=1 restores the old behaviour for one call.
GX="Documentation/verification/check-anchors.py Documentation/verification/site/regenerate.sh Documentation/verification/site/build.py"
AT="Documentation/verification/check-anchors.py Documentation/verification/fix-anchors.py Documentation/verification/ambiguous-citations-baseline.tsv $GX"
atc=$(git diff --name-only $b $c -- $AT | tr "\n" " ")
if [ -z "${PREMERGE_ANCHORS_ALWAYS:-}" ] && [ -z "$atc" ]; then
  echo "ANCHORS-AT-CUT #$p: no anchor/regen tooling change; check-anchors and regenerate --check run at the cut (Captain 12 Dec)"
  echo "check-anchors ${c:0:8} MOVED-TO-CUT"; echo "regen ${c:0:8} MOVED-TO-CUT"
else
[ -n "$atc" ] && echo "ANCHOR-TOOLING #$p changes: $atc; anchors and regen run here"
for r in $b $c; do W=/var/tmp/l9-ps-$p-${r:0:8}; rm -rf $W; git worktree add -q --detach $W $r
 (cd $W && python3 Documentation/verification/check-anchors.py > /tmp/l9-ps-$p-${r:0:8}.txt 2>&1; echo "check-anchors ${r:0:8} rc=$? $(grep -E 'FAILED  ' /tmp/l9-ps-$p-${r:0:8}.txt | tr -s ' ')"; timeout 600 bash Documentation/verification/site/regenerate.sh --check > /tmp/l6-rg-$p-${r:0:8}.txt 2>&1; echo "regen ${r:0:8} rc=$? $(grep -cE ' differ$' /tmp/l6-rg-$p-${r:0:8}.txt) pages: $(grep -E ' differ$' /tmp/l6-rg-$p-${r:0:8}.txt | sed -E 's#.*/public/##; s/ differ//' | sort -u | md5sum | cut -c1-8)"); git worktree remove --force $W; done
grep -A3 'Drifted anchors' /tmp/l9-ps-$p-${c:0:8}.txt | grep -v '^$' | head -n 6
fi
echo "gated rows: $(python3 /var/tmp/example-lane/rr/gated-rows.py /home/reviewer/src/sample_project $b $h | wc -l); gated-ok: $(head -c 120 /var/tmp/example-lane/gated-ok/$h 2>/dev/null || echo none)"
