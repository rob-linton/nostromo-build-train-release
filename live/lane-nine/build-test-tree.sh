#!/bin/bash
# build-test-tree.sh <base40> <pr:head40>... : L9's test-tree builder (XO MAJOR 3 Dec, after 7f1c1169 shipped conflict markers).
# Merges each head onto the running tree (--no-ff, in order) with git merge-tree --write-tree and REFUSES (exit 1, no commit
# printed) when any merge conflicts: merge-tree rc != 0, a conflicted-file list, OR any conflict marker in the result
# (^<<<<<<< / ^======= alone / ^>>>>>>> lines in files the merge touched, plus git diff --check). Prints "TREE <commit40>" on success.
# Never pushes; the caller pushes only a TREE line. Seam: BT_GIT (repo, default ~/src/sample_project6).
set -uo pipefail; G=${BT_GIT:-/home/reviewer/src/sample_project6}; B=${1:?base40}; shift; [ $# -ge 1 ] || { echo "REFUSE usage"; exit 2; }
export GIT_AUTHOR_NAME=L9 GIT_AUTHOR_EMAIL=l9@local GIT_COMMITTER_NAME=L9 GIT_COMMITTER_EMAIL=l9@local
C=$(git -C "$G" rev-parse --verify -q "$B^{commit}") || { echo "REFUSE base $B unreadable"; exit 2; }
for x in "$@"; do p=${x%%:*}; h=${x#*:}
  git -C "$G" cat-file -e "$h^{commit}" 2>/dev/null || { echo "REFUSE #$p head ${h:0:8} not in $G"; exit 2; }
  out=$(git -C "$G" merge-tree --write-tree --name-only "$C" "$h" 2>&1); r=$?
  t=$(printf '%s\n' "$out" | head -n 1)
  if [ $r != 0 ] || ! [[ "$t" =~ ^[0-9a-f]{40}$ ]]; then
    echo "REFUSE #$p ${h:0:8} conflicts on ${C:0:8} (merge-tree rc=$r): $(printf '%s\n' "$out" | sed -n '2,6p' | tr '\n' ' ' | cut -c1-200)"; exit 1; fi
  files=$(git -C "$G" diff --name-only "$C" "$t" 2>/dev/null) || { echo "REFUSE #$p cannot diff result"; exit 2; }
  mk=$(for f in $files; do git -C "$G" cat-file -p "$t:$f" 2>/dev/null | grep -nE '^(<<<<<<<|>>>>>>>)( |$)' | head -n 1 | sed "s#^#$f:#"; done)
  [ -z "$mk" ] || { echo "REFUSE #$p ${h:0:8}: conflict markers in the result: $(echo $mk | cut -c1-200)"; exit 1; }
  C=$(git -C "$G" commit-tree "$t" -p "$C" -p "$h" -m "Merge #$p ${h:0:8} (L9 test tree; never merged)") || { echo "REFUSE commit-tree failed"; exit 2; }
  git -C "$G" diff --check "${C}^1" "$C" >/dev/null 2>&1 || { [ -n "$(git -C "$G" diff --check "${C}^1" "$C" 2>/dev/null | grep -E 'leftover conflict marker')" ] && { echo "REFUSE #$p ${h:0:8}: git diff --check reports a leftover conflict marker"; exit 1; }; }
done
echo "TREE $C"
