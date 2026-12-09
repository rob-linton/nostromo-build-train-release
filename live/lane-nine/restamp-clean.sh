#!/usr/bin/env bash
# CLEAN read for a re-stamp head. Read-only on peers: fetches FROM their worktree into dryG.
# usage: restamp-clean.sh <PR> <new40> <lease40> <worktree-glob-prefix> [old_stamp new_stamp ...]
set -u
P=$1 N=$2 L=$3 WG=$4; shift 4
G=/var/tmp/lane-nine/dryG.git
W=; for d in /var/tmp/${WG}*; do h=$(git -C "$d" rev-parse HEAD 2>/dev/null); [ "$h" = "$N" ] && { W=$d; break; }; done
echo "=== #$P ${N:0:8} wt=${W:-NOT-FOUND}"
[ -n "$W" ] && git --git-dir=$G fetch -q "$W" "$N"
git --git-dir=$G cat-file -e "$N" || { echo "MISSING $N"; exit 1; }
gh_head=$(gh pr view "$P" -R ExampleOrg/sample_project --json headRefOid -q .headRefOid); echo "gh head ${gh_head:0:8} (lease ${L:0:8}) $([ "$gh_head" = "$L" ] && echo MATCH || echo MISMATCH)"
git --git-dir=$G cat-file -e "$L" 2>/dev/null || git --git-dir=$G fetch -q origin "pull/$P/head"
git --git-dir=$G merge-base --is-ancestor "$L" "$N" && echo FF || echo "NOT-FF"
git --git-dir=$G fetch -q origin integration/ExampleOrg-agents; T=$(git --git-dir=$G rev-parse origin/integration/ExampleOrg-agents)
echo "int tip ${T:0:8}"
git --git-dir=$G log --first-parent --format='%h %p %s' "$L..$N" | cut -c1-120
bad=0; for c in $(git --git-dir=$G rev-list --first-parent "$L..$N"); do
  x=$(git --git-dir=$G log -1 --format=%B "$c" | grep -ciE 'co-authored-by|generated with|anthropic|\b(close[sd]?|fix(e[sd])?|resolve[sd]?):? #[0-9]+'); bad=$((bad+x)); done
echo "attribution/closing lines: $bad"
OD=$(mktemp -d /var/tmp/lane-nine/mt-XXXX); export GIT_OBJECT_DIRECTORY=$OD GIT_ALTERNATE_OBJECT_DIRECTORIES=$G/objects
for c in $(git --git-dir=$G rev-list --first-parent --merges "$L..$N"); do
  p1=$(git --git-dir=$G rev-parse "$c^1"); p2=$(git --git-dir=$G rev-parse "$c^2")
  s=$(git --git-dir=$G merge-tree --write-tree "$p1" "$p2" 2>/dev/null | head -1); a=$(git --git-dir=$G rev-parse "$c^{tree}")
  if [ "$s" = "$a" ]; then echo "merge ${c:0:8}: PLAIN (tree = sim)"; else echo "merge ${c:0:8}: HAND-RESOLVED, files differing from sim:"; git --git-dir=$G diff --name-only "$s" "$a" 2>/dev/null | sed 's/^/    /' | head -12; fi
done
git --git-dir=$G merge-tree --write-tree "$T" "$N" > /tmp/rsc-$P.out; echo "merge-tree onto tip rc=$? conflicts=$(grep -c CONFLICT /tmp/rsc-$P.out)"
unset GIT_OBJECT_DIRECTORY GIT_ALTERNATE_OBJECT_DIRECTORIES; rm -rf "$OD"
MO_GIT=$G bash /var/tmp/lane-nine/check-migration-order.sh "$N" "$T" 2>&1 | tail -1
GIT_DIR=$G bash /var/tmp/lane-nine/mig-dup-check.sh "$N" 2>&1 | tail -1
echo "renames lease->new:"; git --git-dir=$G diff -M --name-status "$L" "$N" -- backend/migrations | grep -E '^R' | sed 's/^/    /'
while [ $# -ge 2 ]; do o=$1 n=$2; shift 2
  left=$(git --git-dir=$G grep -l "$o" "$N" -- . ':!Documentation/verification/site/public' 2>/dev/null | wc -l)
  echo "old stamp $o: files still citing it at head = $left"
done
