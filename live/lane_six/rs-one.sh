#!/bin/bash
# rs-one.sh <PR> <main40>: merge main into a PR head in a /var/tmp worktree, push via push-existing, re-ready, hold line, auto-one, log
set -u; n=$1; M=$2; R=/home/reviewer/src/sample_project6; RR=/var/tmp/example-lane/rr; LOG=$RR/restack-log.tsv
[ -e $LOG ] || printf 'utc\tpr\told\tnew\tcures\tmain8\tresult\n' > $LOG
cd $R || exit 2
i=$(timeout 30 gh pr view $n -R ExampleOrg/sample_project --json headRefName,headRefOid,isDraft,baseRefName,state -q '[.headRefName,.headRefOid,(.isDraft|tostring),.baseRefName,.state]|@tsv'); set -- $i; BR=$1; O=$2; D=$3; B=$4; ST=$5
lg(){ printf '%s\t%s\t%s\t%s\t%s\t%s\t%s\n' "$(date -u +%FT%TZ)" "$n" "${O:0:8}" "${1:0:8}" "$CU" "${M:0:8}" "$2" >> $LOG; echo "#$n $2 ${O:0:8}->${1:0:8}"; }
CU=""; git fetch -q --no-write-fetch-head origin +refs/pull/$n/head:refs/l2sim/pr$n 2>/dev/null
git merge-base --is-ancestor 2ac1853d $O || CU="parked#89195"; git merge-base --is-ancestor 4e08e092a99 $O || CU="${CU:+$CU+}chatreads#89180"
[ "$ST" = OPEN ] || { lg - "SKIP-state-$ST"; exit 0; }; [ "$D" = false ] || { lg - SKIP-draft; exit 0; }; [ "$B" = main ] || { lg - SKIP-stacked; exit 0; }; [ -n "$CU" ] || { lg - SKIP-has-cures; exit 0; }
[ "$(git rev-parse refs/l2sim/pr$n)" = "$O" ] || { lg - SKIP-prref-mismatch; exit 0; }
W=/var/tmp/l6-rs-$n; [ -e $W ] && { lg - SKIP-worktree-exists; exit 0; }
git worktree add -q --detach $W $O || { lg - SKIP-worktree-fail; exit 0; }
msg="merge: main ${M:0:8} into $BR (cures: $CU)"
if ! git -C $W -c user.name=L6 -c user.email=$(git config user.email) merge -q --no-ff --no-edit -m "$msg" $M >/dev/null 2>&1; then git -C $W merge --abort 2>/dev/null; git worktree remove --force $W; lg - SKIP-conflict; exit 0; fi
N=$(git -C $W rev-parse HEAD); git worktree remove --force $W
git log -1 --format=%B $N | grep -qiE 'co-authored|anthropic|claude' && { lg $N SKIP-ai-in-msg; exit 0; }
Bd=/var/tmp/l6rd/rs-$n-${N:0:8}.bundle; rm -f $Bd; git update-ref refs/l2sim/rs-$n $N; git bundle create -q $Bd refs/l2sim/rs-$n ^$O 2>/dev/null; git bundle list-heads $Bd | grep -q "^$N " || { lg $N SKIP-bundle-fail; exit 0; }
out=$(timeout 290 bash /tmp/lane_six/push-existing.sh $n $N $O $Bd 2>&1); echo "$out" | grep -E 'CONFLICT=|PUSHED|PC1-FAIL|AI-TRAILER|PUSH-NOT' | sed "s/^/  #$n /"
echo "$out" | grep -q "PUSHED #$n" || { lg $N "NOT-PUSHED $(echo "$out" | grep -oE 'PC1-FAIL|AI-TRAILER|PUSH-NOT-SEEN|HEAD-MISMATCH|FETCH-FAIL' | head -n1)"; exit 0; }
gh pr ready $n -R ExampleOrg/sample_project >/dev/null 2>&1; d2=$(gh pr view $n -R ExampleOrg/sample_project --json isDraft -q .isDraft)
H=$RR/HOLD-$n.txt; if [ -e $H ]; then rd=$(grep -oE 'reader: L[0-9]+' $H | tail -n1); echo "$(date -u +%FT%TZ) L6 fork: main merge ${O:0:8} -> ${N:0:8} on XO GO (cures: $CU), clean merge carries YES, no reader. ${rd:-reader: L9}" >> $H; fi
cd $RR; PATH=$(dirname $(command -v gh)):$PATH timeout 200 bash auto-one.sh $n $N main </dev/null >/dev/null 2>&1; pl=$(grep -a "#$n ${N:0:8}" auto-one.log | grep -aoE 'PLACED|SKIP[A-Z-]*|REFUSE[A-Z-]*|MIGRATION-ORDER-BAD' | sort -u | tr '\n' ' ')
lg $N "PUSHED draft=$d2 rows:${pl:-none}"
