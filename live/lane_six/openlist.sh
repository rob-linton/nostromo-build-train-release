#!/bin/bash
# openlist.sh <in8> <branch> <msgfile> <bodyfile> "<hold words>" : one commit on main, open on hold, automatic row
cd /home/reviewer/src/sample_project6; T=/tmp/lane_six; M=refs/l6o/mainnow; s=$1
git fetch -q --no-write-fetch-head origin +refs/heads/main:$M 2>/dev/null; git update-ref refs/l2sim/main-now $M
H=$(git rev-parse refs/l6o/in-$s); G=$(git diff --name-only ${6:-$(git merge-base $M $H)} $H | grep -E 'EndpointReference.md$|SchemaDesign.md$' | head -1)
git diff --name-only ${6:-$(git merge-base $M $H)} $H | grep -q '^docs/nda-pack' && { echo "$s NDA-PACK stop"; exit 1; }
if [ -n "$G" ]; then bash $T/one.sh $M ${6:-$(git merge-base $M $H)} $H $3 refs/l6o/f-$s $G; else bash $T/one.sh $M ${6:-$(git merge-base $M $H)} $H $3 refs/l6o/f-$s; fi | grep -E 'NEW|added|strip'
N=$(git rev-parse refs/l6o/f-$s); grep -vE 'PILOT_REVIEW|^Review MED/LOW|^Review, one pass|^One review pass|TRAIN2-TESTS|^TITLE:|^## MINOR' $4 > $T/b-$s.md
timeout 80 bash $T/op.sh $N $2 "$(head -1 $3)" $T/b-$s.md "$5 reader: L9" | tail -1
P=$(gh pr list --head $2 --json number -q '.[0].number'); echo "$s #$P $N"; (cd /var/tmp/example-lane/rr; timeout 50 bash auto-one.sh $P $N main 2>&1 | tail -1 | cut -c1-100)
