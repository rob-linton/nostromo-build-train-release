#!/bin/bash
# restack-check.sh <PR>: own-diff per-file compare, last L9 CLEAN head vs current head (each vs its own base tip merge-base)
set -u; P=$1; cd /home/reviewer/src/sample_project6
read H B < <(gh pr view $P -R ExampleOrg/sample_project --json headRefOid,baseRefName -q '[.headRefOid,.baseRefName]|@tsv')
O=$(awk -F'\t' -v p=$P -v h=$H '$1==p && $3=="CLEAN" && $2!=h {s=$2} END{print s}' /var/tmp/lane-nine/review-verdicts.tsv)
CUR=$(awk -F'\t' -v p=$P -v h=$H '$1==p && $2==h {print $3}' /var/tmp/lane-nine/review-verdicts.tsv | tail -n1)
[ -n "$O" ] || { echo "#$P NO-OLD-CLEAN head=${H:0:8}"; exit 0; }
BT=$(git ls-remote origin refs/heads/$B | cut -f1)
for x in $H $O $BT; do git cat-file -e $x^{commit} 2>/dev/null || git fetch -q --no-write-fetch-head origin $x:refs/l2sim/rc-$x 2>/dev/null || git fetch -q --no-write-fetch-head origin pull/$P/head:refs/l2sim/rc-$P; done
git cat-file -e $O^{commit} 2>/dev/null || { echo "#$P OLD-MISSING ${O:0:8}"; exit 0; }
MBn=$(git merge-base $BT $H); MBo=$(git merge-base $BT $O)
# old base: the base it was reviewed on = merge-base of old head with current base tip
norm(){ grep -E "^[+-]" | grep -vE "^(\+\+\+|---) " ; }
fo=$(git diff --name-only $MBo $O | sort); fn=$(git diff --name-only $MBn $H | sort)
d=0; dl=""
for f in $(printf '%s\n%s\n' "$fo" "$fn" | sort -u); do
  if ! cmp -s <(git diff $MBo $O -- "$f" | norm) <(git diff $MBn $H -- "$f" | norm); then d=$((d+1)); dl="$dl $f"; fi
done
echo "#$P restack_check from ${MBo:0:8}..${O:0:8} to $B..${H:0:8}: own=$(echo "$fo"|grep -c .) new=$(echo "$fn"|grep -c .) differ=$d${dl:+ [$dl ]} curverdict=${CUR:-none}"
