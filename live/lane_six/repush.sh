#!/bin/bash
# repush.sh <PR> <in8> <msgfile> <bodyfile> [mergebase40] : remake the change as one commit on main and push it onto the open PR (lease), automatic row
cd /home/reviewer/src/sample_project6; T=/tmp/lane_six; M=refs/l6o/mainnow; p=$1 s=$2
git fetch -q --no-write-fetch-head origin +refs/heads/main:$M 2>/dev/null; git update-ref refs/l2sim/main-now $M
WASDRAFT=$(gh pr view $p --json isDraft -q .isDraft)
H=$(git rev-parse refs/l6o/in-$s) || exit 1; MB=${5:-$(git merge-base $M $H)}
G=$(git diff --name-only $MB $H | grep -E 'EndpointReference.md$|SchemaDesign.md$' | head -1); git diff --name-only $MB $H | grep -q '^docs/nda-pack' && { echo NDA-PACK; exit 1; }
bash $T/one.sh $M $MB $H $3 refs/l6o/f-$s $G | grep -E 'NEW|added|CLASH|CONFL'
N=$(git rev-parse refs/l6o/f-$s) || exit 1; O=$(gh api repos/ExampleOrg/sample_project/pulls/$p -q .head.sha)
grep -vE 'PILOT_REVIEW|^Review MED/LOW|^Review, one pass|^One review pass|TRAIN2-TESTS|^TITLE:|^## MINOR' $4 > $T/b-$s.md
git bundle create -q $T/f-$s.bundle refs/l6o/f-$s ^$M; timeout 100 bash $T/push-existing.sh $p $N $O $T/f-$s.bundle $T/b-$s.md 2>&1 | grep -E 'PUSHED|REFUSE|FAIL|NAMES|bad'
[ "$(gh pr view $p --json isDraft -q .isDraft)" = true ] && [ "$WASDRAFT" != true ] && gh pr ready $p 2>&1 | tail -1 | cut -c1-60
gh api -X PATCH repos/ExampleOrg/sample_project/pulls/$p -f title="$(head -1 $3)" -q .number; echo "#$p $N"; (cd /var/tmp/example-lane/rr; timeout 50 bash auto-one.sh $p $N main 2>&1 | tail -1 | cut -c1-100)
