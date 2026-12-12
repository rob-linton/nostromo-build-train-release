#!/bin/bash
# L9 13 Dec: merge CLEAN oracle. Usage: mcheck.sh <merge-commit> [<base-for-net-diff>]
# Prints: parents; files differing from git's auto merge; files taken whole from the other side whose own-side change was
# NOT digit-only; conflict markers; per hand-resolved file, own/other added lines missing (digits stripped);
# new duplicate fn definitions in touched .rs vs parent 2; migrations added vs parent 2.
set -u
export GIT_OPTIONAL_LOCKS=0
cd /var/tmp/lane-nine/dryG.git || exit 2
M=$(git rev-parse "$1^{commit}") || exit 2
P1=$(git rev-parse "$M^1"); P2=$(git rev-parse "$M^2"); MB=$(git merge-base $P1 $P2)
AUTO=$(git merge-tree --write-tree $P1 $P2 2>/dev/null | head -1)
echo "M=${M:0:10} P1=${P1:0:10} P2=${P2:0:10} MB=${MB:0:10} AUTO=${AUTO:0:10}"
mapfile -t D < <(git diff --name-only $AUTO $M)
echo "differs-from-auto: ${#D[@]}"
same() { [ "$(git rev-parse -q --verify $1:$3 2>/dev/null)" = "$(git rev-parse -q --verify $2:$3 2>/dev/null)" ]; }
nd=0; taken=0; hand=()
for f in "${D[@]}"; do
  for pair in "$P1 $P2" "$P2 $P1"; do set -- $pair; S=$1; O=$2
    if same $M $O "$f" && ! same $S $O "$f"; then taken=$((taken+1))
      a=$(git show $MB:"$f" 2>/dev/null | tr -d '0-9' | md5sum); b=$(git show $S:"$f" 2>/dev/null | tr -d '0-9' | md5sum)
      [ "$a" != "$b" ] && { nd=$((nd+1)); echo "  NONDIGIT-DROP side=${S:0:8} $f"; }
      continue 2
    fi
  done
  hand+=("$f")
done
echo "taken-whole=$taken nondigit-drops=$nd hand-resolved=${#hand[@]}"
for f in "${hand[@]}"; do
  mk=$(git show $M:"$f" 2>/dev/null | grep -c -E '^(<<<<<<<|>>>>>>>) ')
  for S in $P1 $P2; do
    git diff -U0 $MB $S -- "$f" | grep '^+[^+]' | sed 's/^+//;s/^[[:space:]]*//' | tr -d '0-9' | grep -v -E '^.{0,3}$' | sort -u |
      while IFS= read -r l; do git show $M:"$f" 2>/dev/null | sed 's/^[[:space:]]*//' | tr -d '0-9' | grep -qxF -- "$l" || echo "  MISS ${S:0:8} $f: ${l:0:150}"; done
  done
  [ "$mk" -gt 0 ] && echo "  MARKERS $f: $mk"
  echo "  hand: $f"
done
for f in $(git diff --name-only $P2 $M -- '*.rs'); do
  a=$(git show $P2:"$f" 2>/dev/null | grep -o -E '^\s*(pub(\([a-z]+\))? )?(async )?fn [a-z_0-9]+' | sed -E 's/.*fn //' | sort | uniq -c)
  b=$(git show $M:"$f" | grep -o -E '^\s*(pub(\([a-z]+\))? )?(async )?fn [a-z_0-9]+' | sed -E 's/.*fn //' | sort | uniq -c)
  diff <(echo "$a") <(echo "$b") | grep '^>' | awk '$2>1' | sed "s|^|  DUPDEF $f |"
done
echo "migrations added vs P2: $(git diff --name-only --diff-filter=A $P2 $M -- backend/migrations | tr '\n' ' ')"
