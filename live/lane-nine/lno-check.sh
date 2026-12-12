#!/bin/bash
# lno-check.sh <src-gitdir> <old40> <new40> <base-ref40>: CLEAN read for a line-number-only restore commit (read-only in dryG)
set -u; D=/var/tmp/lane-nine/dryG.git; S=$1; O=$2; N=$3; B=$4
git -C $D fetch -q $S $N:refs/l9/lno/$N 2>/dev/null; git -C $D cat-file -e $O 2>/dev/null || git -C $D fetch -q $S $O:refs/l9/lno/$O 2>/dev/null
git -C $D cat-file -e $N || { echo "COULD-NOT-LOOK $N"; exit 2; }
P=$(git -C $D rev-list --parents -n1 $N); np=$(echo $P | wc -w); echo "parents: $(echo $P | cut -c1-90)"
tr=$(git -C $D log --format=%B $O..$N | grep -ciE 'co-authored|generated with'); echo "trailers=$tr commits=$(git -C $D rev-list --count $O..$N)"
fl=$(git -C $D diff --name-only $O $N); nf=$(echo "$fl" | grep -c .); nd=$(echo "$fl" | grep -cvE '^Documentation/.+\.md$|(^|/)LiveDeployments\.md$')
echo "files=$nf non-doc=$nd"
mb=$(git -C $D merge-base $N $B)
nondigit=0; noteq=0
while read -r f; do [ -n "$f" ] || continue
  a=$(git -C $D show $O:$f 2>/dev/null | sed 's/[0-9]\+/#/g' | md5sum); b=$(git -C $D show $N:$f 2>/dev/null | sed 's/[0-9]\+/#/g' | md5sum)
  [ "$a" = "$b" ] || { nondigit=$((nondigit+1)); echo "  NON-DIGIT $f"; }
  hn=$(git -C $D rev-parse -q --verify $N:$f 2>/dev/null); hm=$(git -C $D rev-parse -q --verify $mb:$f 2>/dev/null); hb=$(git -C $D rev-parse -q --verify $B:$f 2>/dev/null)
  [ "$hn" = "$hm" ] || [ "$hn" = "$hb" ] || { noteq=$((noteq+1)); echo "  NOT-BASE $f"; }
done <<< "$fl"
git -C $D merge-tree --write-tree $B $N >/dev/null 2>&1; mt=$?
echo "RESULT non-digit=$nondigit not-equal-to-mb-or-base=$noteq merge-tree-rc=$mt mb=${mb:0:8}"
