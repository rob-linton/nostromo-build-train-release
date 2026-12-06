#!/bin/bash
# L6 hand merge (loop stopped): handmerge.sh <PR> <expected-M> <union-tree> <step-label>
set -u; cd /home/reviewer/src/sample_project6; P=$1 M=$2 T=$3 LB=$4
touch /tmp/lane_six/guard-pause
[ "$(git ls-remote origin refs/heads/main | cut -f1)" = $M ] || { echo "#$P STOP main moved"; exit 1; }
H=$(gh pr view $P --json headRefOid --jq .headRefOid); git fetch -q origin "+pull/$P/head:refs/l6/pr$P"
t=$(git merge-tree --write-tree $M $H | head -n 1); [ "$t" = $T ] || { echo "#$P STOP tree $t != $T"; exit 1; }
v=$(timeout 200 python3 /tmp/lane_six/autosign-fullwhy.py $P 2>&1 | head -n 1); case "$v" in *" SIGN") ;; *) echo "#$P STOP sign: $v"; exit 1;; esac
[ "$(ps -eo args | grep -E "[a]utomerge\.sh $P( |$)" | grep -vc claude)" = 0 ] || { echo "#$P STOP automerge running"; exit 1; }
[ "$(git ls-remote origin refs/heads/main | cut -f1)" = $M ] || { echo "#$P STOP main moved"; exit 1; }
gh pr merge $P --squash --match-head-commit $H 2>&1 | tail -n 1
for i in $(seq 1 25); do N=$(git ls-remote origin refs/heads/main | cut -f1); [ "$N" != $M ] && break; sleep 6; done
git fetch -q origin main
if [ "$(git rev-parse $N^)" = $M ] && [ "$(git rev-parse $N^{tree})" = $T ]; then
  echo "$N #$P ${H:0:8} parent ${M:0:8} tree ${T:0:8} VERIFIED $(date -u +%FT%TZ) ($LB)" >> /var/tmp/example-lane/rr/main-tips-verified.txt
  echo "$(date -u +%FT%TZ) L6 MERGE #$P ${H:0:8} -> main ${N:0:8} (parent ${M:0:8}, tree ${T:0:8}) $LB" >> /var/tmp/example-lane/rr/CHANGES.md
  gh pr edit $P --remove-label train-hold >/dev/null 2>&1; echo "MERGED #$P ${H:0:8} -> $N VERIFIED"
else echo "#$P MISMATCH new=$N parent=$(git rev-parse $N^) tree=$(git rev-parse $N^{tree})"; exit 1; fi
