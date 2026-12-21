#!/bin/bash
# bset-combined.sh <main40> <head40>... : the observer's B-set release tree (XO 01:06 AEDT 22 Dec).
# Builds ONE local merge commit: main, then each head merged in the order given
# (#88215 stack top, L13 route, L11 revive, #88226, #88206). Nothing is pushed, nothing is checked out:
# git merge-tree --write-tree + commit-tree only, result in refs/l2sim/bset-combined.
# A head written pick:<sha40> brings ONLY that commit (merge-tree --merge-base=<sha>^), for a PR stacked on a pre-rebase base.
# Prints MT-RC and the conflict count for every step (merge-tree silence is not clean).
set -u; cd /home/reviewer/src/sample_project6 || exit 9
[ $# -ge 2 ] || { echo "usage: $0 <main40> <head40>..."; exit 2; }
for h0 in "$@"; do
  h=${h0#pick:}
  [[ "$h" =~ ^[0-9a-f]{40}$ ]] || { echo "NOT-A-SHA40 $h"; exit 2; }
  git cat-file -e "$h^{commit}" 2>/dev/null || { echo "MISSING $h (fetch it into refs/l2sim first)"; exit 2; }
done
main=$1; cur=$1; shift; n=0
for h0 in "$@"; do
  n=$((n+1)); h=${h0#pick:}
  if [ "$h0" != "$h" ]; then   # pick:<sha> = that ONE commit only (its own diff vs its parent), single-parent result
    out=$(git merge-tree --write-tree --name-only --merge-base="$h^" "$cur" "$h" 2>&1); rc=$?
  else
    out=$(git merge-tree --write-tree --name-only "$cur" "$h" 2>&1); rc=$?
  fi
  nc=$(printf '%s\n' "$out" | grep -c '^CONFLICT' || true)
  echo "STEP $n + ${h:0:8}: MT-RC=$rc CONFLICTS=$nc"
  if [ $rc -ne 0 ]; then printf '%s\n' "$out" | sed -n '2,20p'; echo "COMBINED-FAIL at ${h:0:8}"; exit 3; fi
  t=$(printf '%s\n' "$out" | head -n 1)
  if [ "$h0" != "$h" ]; then
    cur=$(git commit-tree "$t" -p "$cur" -m "B-set combined tree (LOCAL, never pushed): pick ${h:0:8} (own commit only)") || { echo "COMMIT-TREE-FAIL"; exit 4; }
  else
    cur=$(git commit-tree "$t" -p "$cur" -p "$h" -m "B-set combined tree (LOCAL, never pushed): + ${h:0:8}") || { echo "COMMIT-TREE-FAIL"; exit 4; }
  fi
done
git update-ref refs/l2sim/bset-combined "$cur"
echo "COMBINED $cur (main ${main:0:8} + $n heads)"
