#!/bin/bash
# pc.sh <bundle> <new40> <branch> <lease40|new>  -- read-only pre-check in sample_project6
B=$1; N=$2; BR=$3; L=$4; cd /home/reviewer/src/sample_project6
echo "=== $BR ${N:0:8} bundle=$(sha256sum $B | cut -c1-8)"
ref=$(git bundle list-heads $B | awk -v h=$N '$1==h{print $2}' | head -n1); [ -z "$ref" ] && { echo "NO-HEAD-IN-BUNDLE"; git bundle list-heads $B; exit 1; }
git fetch -q --no-write-fetch-head $B $ref:refs/l2sim/pc-${N:0:8} 2>&1 | tail -n1
git cat-file -e $N^{commit} || { echo NOT-FETCHED; exit 1; }
R=$(git ls-remote origin refs/heads/$BR | cut -f1); M=$(git ls-remote origin refs/heads/main | cut -f1)
if [ "$L" = new ]; then [ -z "$R" ] && echo "REMOTE-ABSENT ok" || echo "REMOTE-EXISTS $R"; BASE=$(git merge-base $M $N 2>/dev/null); else [ "$R" = "$L" ] && echo LEASE-MATCH || echo "LEASE-DIFF remote=$R"; BASE=$L; git merge-base --is-ancestor $L $N && echo FF || echo NOT-FF; fi
echo "base=${BASE:0:8} main=${M:0:8}"; git log --format='  %h %s' $BASE..$N | cut -c1-130 | head -n 8
git diff --stat $BASE $N | tail -n 1
for f in $(git diff --name-only $BASE $N); do a=$(git show $BASE:$f 2>/dev/null | grep -o '—' | wc -l); b=$(git show $N:$f 2>/dev/null | grep -o '—' | wc -l); [ "$b" -gt "$a" ] && echo "EMDASH-ADDED $f $a->$b"; done
git log --format=%B $BASE..$N | grep -niE '\b(close[sd]?|fix(e[sd])?|resolve[sd]?)\b[*_:` 	]*#[0-9]+|co-authored|anthropic' | sed 's/^/  MSG-HIT /'
echo "removed-test-lines=$(git diff $BASE $N -- '*test*' '*spec*' | grep -cE '^-\s*(expect|assert|test\(|testWidgets|#\[test)')"
if [ "$L" = new ]; then git merge-tree --write-tree $M $N >/tmp/lane_six/mt.$$ 2>&1; echo "mt-rc=$? conflicts=$(grep -c CONFLICT /tmp/lane_six/mt.$$)"; rm -f /tmp/lane_six/mt.$$; fi
