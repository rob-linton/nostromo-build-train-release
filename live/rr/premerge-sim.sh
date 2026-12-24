#!/bin/bash
# L6 1 Dec: premerge-sim.sh <PR> <head40> <base-branch>: merge-tree vs base tip, check-anchors on the merge result vs on base tip, gated rows list.
# L8 5 Dec (observer 11:30 GUEST ROUTE (a)): no file a guest authored is ever executed on the fleet box. For a PR that
# rr/guest_gate.py does not call FLEET (a guest's, one a guest pushed to, or no answer: fail closed), the sim (1) refuses (GUEST-TOOLING-CHANGED, exit 5) unless every
# file it executes is byte-identical at the merge result and the base tip, (2) checks out into a throwaway shared clone, never a
# fleet worktree (a guest branch is read by ref only), and (3) runs with env -i and PYTHONSAFEPATH=1, so a guest .py beside the
# checker cannot shadow an import. A fleet PR runs exactly as before. Test: rr/stage-guest-l8/test-guest-premerge.sh.
set -uo pipefail; cd ${PREMERGE_SIM_REPO:-/home/reviewer/src/sample_project6}
p=$1; h=$2; br=$3
git fetch -q origin +pull/$p/head:refs/l6/pr$p "+refs/heads/$br:refs/l6/base-$p" || { hb=$(gh pr view $p -R ExampleOrg/sample_project --json headRefName -q .headRefName 2>/dev/null); [ -n "$hb" ] && git fetch -q origin "+refs/heads/$hb:refs/l6/pr$p" "+refs/heads/$br:refs/l6/base-$p" && echo "FETCH-FALLBACK head branch $hb (pull/$p/head missing on GitHub; L6 24 Dec, as premerge-sim-l9.sh)"; } || { echo "FETCH-FAIL"; exit 2; }
# L6 24 Dec: GitHub's refs/pull/N/head can lag the branch (#88992: branch + API 3d6eacb9, pull ref 3481d06e for 40 min). On a mismatch ask the
# API for the PR's head; only when it IS $h, fetch the head branch and go on. A real move still prints HEAD-MOVED (the loop then drops the line).
if [ "$(git rev-parse refs/l6/pr$p)" != "$h" ]; then
  hv=$(gh pr view $p -R ExampleOrg/sample_project --json headRefOid,headRefName,isCrossRepository -q '[.headRefOid,.headRefName,.isCrossRepository]|@tsv' 2>/dev/null)
  IFS=$'\t' read -r ho hb hx <<<"$hv"
  if [ "$ho" = "$h" ] && [ "$hx" = false ] && [ -n "$hb" ]; then git fetch -q origin "+refs/heads/$hb:refs/l6/pr$p" && echo "PULL-REF-STALE pull/$p/head lags; used head branch $hb"; fi
fi
[ "$(git rev-parse refs/l6/pr$p)" = "$h" ] || { echo "HEAD-MOVED $(git rev-parse refs/l6/pr$p)"; exit 3; }
b=$(git rev-parse refs/l6/base-$p); echo "base $br ${b:0:12}"
t=$(git merge-tree --write-tree $b $h); rc=$?; echo "merge-tree rc=$rc"; [ $rc = 0 ] || exit 4
c=$(git commit-tree ${t%%$'\n'*} -p $b -m sim)
GX="Documentation/verification/check-anchors.py Documentation/verification/site/regenerate.sh Documentation/verification/site/build.py"
# L6 12 Dec (Captain 09:06:40Z "stop committing generated pages in PRs, generate them at the cut"; XO PR-hour cut 09:2xZ): check-anchors
# and regenerate --check run at the cut (pre-cut set), not per PR. A PR whose net change touches the anchor/regen tooling below still runs both
# here, since its change must prove itself. The sim then prints "check-anchors <c8> MOVED-TO-CUT" / "regen <c8> MOVED-TO-CUT", which automerge
# accepts. PREMERGE_ANCHORS_ALWAYS=1 restores the old behaviour for one call.
AT="Documentation/verification/check-anchors.py Documentation/verification/fix-anchors.py Documentation/verification/ambiguous-citations-baseline.tsv $GX"
atc=$(git diff --name-only $b $c -- $AT | tr "\n" " ")
if [ -z "${PREMERGE_ANCHORS_ALWAYS:-}" ] && [ -z "$atc" ]; then
  echo "ANCHORS-AT-CUT #$p: no anchor/regen tooling change; check-anchors and regenerate --check run at the cut (Captain 12 Dec)"
  echo "check-anchors ${c:0:8} MOVED-TO-CUT"; echo "regen ${c:0:8} MOVED-TO-CUT"
else
[ -n "$atc" ] && echo "ANCHOR-TOOLING #$p changes: $atc; anchors and regen run here"
# the verdict for THIS head from rr/guest_gate.py (its PR author, and since close (2) who PUSHED its branch); only "FLEET <this PR>" takes the fleet path
gv=$(timeout 120 python3 ${PREMERGE_GUEST_GATE:-/var/tmp/example-lane/rr/guest_gate.py} sha "$h" 2>/dev/null </dev/null | head -n 1) || gv=""   # by the exact head simulated, not a snapshot of the PR
guest=1; case "$gv" in "FLEET $p "*) guest=0;; esac
if [ $guest = 1 ]; then
  echo "GUEST-SIM #$p gate: ${gv:-no answer}: executed tooling from the base, isolated clone, env -i"
  for f in $GX; do [ "$(git rev-parse -q --verify "$b:$f")" = "$(git rev-parse -q --verify "$c:$f")" ] || { echo "GUEST-TOOLING-CHANGED $f: a guest change may not alter a file the sim executes (a fleet author re-authors it); nothing run"; exit 5; }; done
  X=$(mktemp -d /var/tmp/l6-psg-$p.XXXXXX) || exit 6; trap 'rm -rf -- "$X"' EXIT
  git init -q "$X/r" && git rev-parse --path-format=absolute --git-path objects > "$X/r/.git/objects/info/alternates" || { echo "GUEST-SIM isolated repo failed"; exit 6; }
fi
for r in $b $c; do
 if [ $guest = 1 ]; then
  W=$X/r; git -C $W -c core.hooksPath=/dev/null checkout -q -f --detach $r || { echo "GUEST-SIM checkout ${r:0:8} failed"; exit 6; }
  RUN="env -i PATH=/usr/bin:/bin HOME=$X LC_ALL=C.UTF-8 PYTHONSAFEPATH=1 PYTHONDONTWRITEBYTECODE=1 GIT_CONFIG_NOSYSTEM=1"
 else
  W=/var/tmp/l6-ps-$p-${r:0:8}; rm -rf $W; git worktree add -q --detach $W $r; RUN=
 fi
 (cd $W && $RUN python3 Documentation/verification/check-anchors.py > /tmp/l6-ps-$p-${r:0:8}.txt 2>&1; echo "check-anchors ${r:0:8} rc=$? $(grep -E 'FAILED  ' /tmp/l6-ps-$p-${r:0:8}.txt | tr -s ' ')"; $RUN timeout 600 bash Documentation/verification/site/regenerate.sh --check > /tmp/l6-rg-$p-${r:0:8}.txt 2>&1; echo "regen ${r:0:8} rc=$? $(grep -cE ' differ$' /tmp/l6-rg-$p-${r:0:8}.txt) pages: $(grep -E ' differ$' /tmp/l6-rg-$p-${r:0:8}.txt | sed -E 's#.*/public/##; s/ differ//' | sort -u | md5sum | cut -c1-8)")
 [ $guest = 1 ] || git worktree remove --force $W
done
grep -A3 'Drifted anchors' /tmp/l6-ps-$p-${c:0:8}.txt | grep -v '^$' | head -n 6
fi
echo "gated rows: $(python3 /var/tmp/example-lane/rr/gated-rows.py ${PREMERGE_SIM_REPO:-/home/reviewer/src/sample_project6} $b $h | wc -l); gated-ok: $(head -c 120 /var/tmp/example-lane/gated-ok/$h 2>/dev/null || echo none)"
