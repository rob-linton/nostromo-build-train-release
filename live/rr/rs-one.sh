#!/bin/bash
# rs-one.sh <PR> <main40> <cures>: standing order (b) (XO 23 Dec ~22:25Z, a PR-hour cut). Merge main into ONE PR head whose red
# step a merged main-red cure fixes, push it, re-ready it, append the hold line, place its rows, log it, leave a lane notice.
# <cures> = comma list of "<stem>#<curePR>@<cure merge commit40>" (rs-sweep.py builds it from /var/tmp/lane-nine/main-red-cures.tsv).
# In plain English: when main has already fixed the test that is red on a PR, this brings main into that PR (a merge commit,
# never a rebase) so its rows can go green, instead of waiting hours for the PR's lane to do the same merge.
# Skips (each logged to rr/restack-log.tsv): rr/RESTACK-OFF; PR not OPEN; draft; base not main; PR listed in rr/restack-skip.txt
# (an in-flight lane FF); the HOLD file's last line says an FF is in flight; restacked at this head in the last 30 min (stamp
# rr/launch/.restack-<PR>-<old8>); the head already holds every cure; git merge-tree not clean (rc != 0 OR a CONFLICT line).
# RESTACK_DRY=1: decide and log DRY-WOULD-MERGE, touch nothing. Lane messages cannot be sent from a script: one line per push
# goes to rr/restack-notices.txt and the L6 session relays it.
set -u; n=$1; M=$2; CUS=$3; R=/home/reviewer/src/sample_project6; RR=/var/tmp/example-lane/rr; LOG=$RR/restack-log.tsv
NOTE=$RR/restack-notices.txt; DRY=${RESTACK_DRY:-}; O=; CU=-
[ -e $LOG ] || printf 'utc\tpr\told\tnew\tcures\tmain8\tresult\n' > $LOG
lg(){ printf '%s\t%s\t%s\t%s\t%s\t%s\t%s\n' "$(date -u +%FT%TZ)" "$n" "${O:0:8}" "${1:0:8}" "$CU" "${M:0:8}" "$2${DRY:+ (dry)}" >> $LOG; echo "#$n $2 ${O:0:8}->${1:0:8} cures=$CU${DRY:+ DRY}"; }
cd $R || exit 2
[ -e $RR/RESTACK-OFF ] && { lg - SKIP-off; exit 0; }
i=$(timeout 30 gh pr view $n -R ExampleOrg/sample_project --json headRefName,headRefOid,isDraft,baseRefName,state -q '[.headRefName,.headRefOid,(.isDraft|tostring),.baseRefName,.state]|@tsv' 2>/dev/null)
IFS=$'\t' read -r BR O D B ST <<< "$i"
[ -n "${O:-}" ] || { lg - SKIP-gh-read-fail; exit 0; }
[ "$ST" = OPEN ] || { lg - "SKIP-state-$ST"; exit 0; }
[ "$D" = false ] || { lg - SKIP-draft; exit 0; }
[ "$B" = main ] || { lg - "SKIP-base-$B"; exit 0; }
grep -qE "^$n([[:space:]]|$)" $RR/restack-skip.txt 2>/dev/null && { lg - "SKIP-skiplist $(grep -E "^$n([[:space:]]|$)" $RR/restack-skip.txt | head -n1 | cut -c1-80)"; exit 0; }
H=$RR/HOLD-$n.txt
[ -e $H ] && tail -n 1 $H | grep -qiE 'FF in flight|waits L[0-9]+ FF|FF coming' && { lg - SKIP-hold-ff-in-flight; exit 0; }
# the older auto-restack pass (rr/auto-restack.sh, l6-auto-restack.timer at :00/10) restacked it in the last 30 min: skip
ar=$(grep -aE "^[^ ]+ RESTACK #$n( |$)" $RR/auto-restack.log 2>/dev/null | tail -n 1 | cut -d" " -f1)
[ -n "$ar" ] && [ $(( $(date +%s) - $(date -d "$ar" +%s 2>/dev/null || echo 0) )) -lt 1800 ] && { lg - SKIP-auto-restack-30min; exit 0; }
S=$RR/launch/.restack-$n-${O:0:8}
[ -e $S ] && [ $(( $(date +%s) - $(stat -c %Y $S) )) -lt 1800 ] && { lg - SKIP-stamp-30min; exit 0; }
git fetch -q --no-write-fetch-head origin +refs/pull/$n/head:refs/l2sim/pr$n 2>/dev/null
[ "$(git rev-parse -q --verify refs/l2sim/pr$n 2>/dev/null)" = "$O" ] || { lg - SKIP-prref-mismatch; exit 0; }
git cat-file -e $M 2>/dev/null || git fetch -q --no-write-fetch-head origin +$M:refs/l2sim/main-rs 2>/dev/null
git cat-file -e $M 2>/dev/null || { lg - SKIP-main-object-missing; exit 0; }
# which cures the head lacks (a cure whose merge commit is missing locally is fetched with main, which contains it)
lack=; for c in ${CUS//,/ }; do mc=${c##*@}; sc=${c%@*}; git cat-file -e $mc 2>/dev/null || continue
  git merge-base --is-ancestor $mc $O || lack="${lack:+$lack+}$sc"; done
CU=${lack:--}; [ -n "$lack" ] || { lg - SKIP-has-cures; exit 0; }
mt=$(git merge-tree --write-tree $O $M 2>&1); mrc=$?
if [ $mrc != 0 ] || printf '%s\n' "$mt" | grep -q 'CONFLICT'; then lg - "SKIP-unclean mt-rc=$mrc conflicts=$(printf '%s\n' "$mt" | grep -c CONFLICT)"; exit 0; fi
T=$(printf '%s\n' "$mt" | head -n 1)
[ -n "$DRY" ] && { lg - "DRY-WOULD-MERGE tree=${T:0:8}"; exit 0; }
touch $S
W=/var/tmp/l6-rs-$n; [ -e $W ] && { lg - SKIP-worktree-exists; exit 0; }
git worktree add -q --detach $W $O 2>/dev/null || { lg - SKIP-worktree-fail; exit 0; }
msg="merge: main ${M:0:8} into $BR (standing order (b); cures: $CU)"
if ! git -C $W -c user.name=L6 -c user.email="$(git config user.email)" merge -q --no-ff --no-edit -m "$msg" $M >/dev/null 2>&1; then
  git -C $W merge --abort 2>/dev/null; git worktree remove --force $W; lg - SKIP-merge-failed; exit 0; fi
N=$(git -C $W rev-parse HEAD); git worktree remove --force $W
[ "$(git rev-parse $N^{tree})" = "$T" ] || { lg $N SKIP-tree-not-merge-tree; exit 0; }
git log -1 --format=%B $N | grep -qiE 'co-authored|anthropic|claude' && { lg $N SKIP-ai-in-msg; exit 0; }
Bd=/var/tmp/l6rd/rs-$n-${N:0:8}.bundle; rm -f $Bd; git update-ref refs/l2sim/rs-$n $N
git bundle create -q $Bd refs/l2sim/rs-$n ^$O 2>/dev/null
git bundle list-heads $Bd 2>/dev/null | grep -q "^$N " || { lg $N SKIP-bundle-fail; exit 0; }
out=$(timeout 290 bash /tmp/lane_six/push-existing.sh $n $N $O $Bd 2>&1); echo "$out" | grep -E 'CONFLICT=|PUSHED|PC1-FAIL|AI-TRAILER|PUSH-NOT' | sed "s/^/  #$n /"
echo "$out" | grep -q "PUSHED #$n" || { lg $N "NOT-PUSHED $(echo "$out" | grep -oE 'PC1-FAIL|AI-TRAILER|PUSH-NOT-SEEN|HEAD-MISMATCH|FETCH-FAIL|LEASE' | head -n1)"; exit 0; }
gh pr ready $n -R ExampleOrg/sample_project >/dev/null 2>&1; d2=$(gh pr view $n -R ExampleOrg/sample_project --json isDraft -q .isDraft 2>/dev/null)
rd=; if [ -e $H ]; then rd=$(grep -oE 'reader: L[0-9]+' $H | tail -n1); echo "$(date -u +%FT%TZ) L6 restack: main merge ${O:0:8} -> ${N:0:8} by standing order (b), cure $CU; clean merge carries YES. ${rd:-reader: L9}" >> $H; fi
cd $RR; PATH=$(dirname $(command -v gh)):$PATH timeout 200 bash auto-one.sh $n $N main </dev/null >/dev/null 2>&1
pl=$(grep -a "#$n ${N:0:8}" auto-one.log | grep -aoE 'PLACED|SKIP [A-Z-]+|MIGRATION-ORDER-BAD' | sort -u | tr '\n' ' ')
# owner: rr/restack-owners.tsv override, branch PR/l<N>-..., the HOLD file's first "(L<N>" or crit-prs.txt's second field; else XO
ow=$(awk -F'\t' -v n=$n '$1==n{print $2}' $RR/restack-owners.tsv 2>/dev/null | head -n1)
[ -n "$ow" ] || ow=$(printf '%s' "$BR" | grep -oiE '^PR/l[0-9]+-' | grep -oE '[0-9]+' | sed 's/^/L/')
[ -n "$ow" ] || ow=$( [ -e $H ] && grep -oE '\(L[0-9]+[ ,:;)]' $H | head -n1 | grep -oE 'L[0-9]+')
[ -n "$ow" ] || ow=$(awk -v n=$n '$1==n{print $2}' $RR/crit-prs.txt 2>/dev/null | grep -oE '^L[0-9]+$' | head -n1)
echo "$(date -u +%FT%TZ) TO ${ow:-XO}: L6: merged main ${M:0:8} into #$n (${O:0:8} -> ${N:0:8}, standing order (b), cures $CU): fetch before your next commit" >> $NOTE
lg $N "PUSHED draft=$d2 owner=${ow:-XO?} rows:${pl:-none}"
