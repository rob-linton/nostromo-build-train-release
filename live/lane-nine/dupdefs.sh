#!/bin/bash
# dupdefs.sh <merge-commit>: for every .rs file BOTH parents changed since their merge base, list top-level
# fn/mod/type/struct/enum/const/static/trait names defined more than once in the merge's copy (E0428 risk).
export GIT_OPTIONAL_LOCKS=0; G=${DUP_GIT:-/var/tmp/lane-nine/dryG.git}; M=$1
P1=$(git -C $G rev-parse $M^1) P2=$(git -C $G rev-parse $M^2); B=$(git -C $G merge-base $P1 $P2)
both=$(comm -12 <(git -C $G diff --name-only $B $P1 | sort) <(git -C $G diff --name-only $B $P2 | sort) | grep '\.rs$')
n=0; for f in $both; do
  d=$(git -C $G show $M:$f 2>/dev/null | grep -oE '^(pub(\([a-z]+\))? )?(async )?(fn|mod|type|struct|enum|const|static|trait) [A-Za-z0-9_]+' | awk '{print $NF" "$(NF-1)}' | sort | uniq -d)
  [ -n "$d" ] && { echo "DUP $f: $(echo $d | tr '\n' ' ')"; n=$((n+1)); }
done; echo "dupdefs: $(echo "$both" | grep -c .) both-changed .rs files, $n with duplicates"
