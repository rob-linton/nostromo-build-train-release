#!/bin/bash
# push-existing.sh <PR> <head40> <lease40> <bundle> [bodyfile]: pc1 vs the PR's current base; undo READY; push with lease; body edit
set -u; PR=$1 H=$2 O=$3 B=$4 BODY=${5:-}
cd /home/reviewer/src/sample_project6 || exit 2
BR=$(gh pr view $PR --json headRefName -q .headRefName); BASE=$(gh pr view $PR --json baseRefName -q .baseRefName)
[ -n "$BR" ] && [ -n "$BASE" ] || { echo "NO-PR-INFO #$PR"; exit 3; }
r=$(git bundle list-heads $B | awk 'NR==1{print $2}'); git fetch -q --no-write-fetch-head $B "$r:refs/l2sim/push-$PR-${H:0:8}" || { echo "FETCH-FAIL #$PR"; exit 4; }
[ "$(git rev-parse refs/l2sim/push-$PR-${H:0:8})" = "$H" ] || { echo "HEAD-MISMATCH #$PR"; exit 5; }
echo "== #$PR $BR <- $BASE sha256=$(sha256sum $B|cut -c1-12) $(git merge-base --is-ancestor $O $H && echo FF || echo NOT-FF) $(git diff --stat $O $H | tail -1)"
out=$(timeout 250 bash /tmp/lane_six/pc1.sh $PR $H $B $O $BASE 2>&1); echo "$out" | grep -E 'merge-tree|ai=|CONFLICT=|closing|COMPILE-UN'
echo "$out" | grep -q 'merge-tree onto base rc=0' || { echo "PC1-FAIL #$PR"; exit 6; }
echo "$out" | grep -q 'ai=0' || { echo "AI-TRAILER #$PR"; exit 7; }
# L6 24 Dec (optimiser via XO): a PR that carries the hold label cannot merge, so it is not flipped to draft for the push (a launch in that gap was refused)
[ "$(gh pr view $PR --json isDraft,labels -q '(.isDraft|tostring)+" "+([.labels[].name]|index("hold")!=null|tostring)')" = "false false" ] && gh pr ready $PR --undo | tail -1
git push -q --force-with-lease=refs/heads/$BR:$O origin $H:refs/heads/$BR 2>&1 | tail -1
[ "$(git ls-remote origin refs/heads/$BR | cut -f1)" = "$H" ] && echo "PUSHED #$PR ${H:0:8}" || echo "PUSH-NOT-SEEN #$PR"
if [ -n "$BODY" ] && [ -s "$BODY" ]; then T=$(mktemp /var/tmp/l6rd/body.XXXX.md); cp "$BODY" $T
  if grep -q '—' $T; then echo EMDASH-BODY; elif grep -qE '\b(close[sd]?|fix(e[sd])?|resolve[sd]?)\b[*_: \t]*#[0-9]+' $T; then echo CLOSING-BODY; else gh pr edit $PR --body-file $T | tail -1; fi; fi
echo "$(date -u +%FT%TZ) L6 #$PR push ${H:0:8} (lease ${O:0:8}) XO GO" >> /var/tmp/example-lane/rr/CHANGES-l6.txt
