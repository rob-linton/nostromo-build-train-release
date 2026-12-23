#!/bin/bash
# rs-sweep.sh: standing order (b) sweep (XO 23 Dec ~22:25Z, PR-hour cut), run by the user timer l6-restack.timer every 10 min.
# Lists candidates with rs-sweep.py and hands each to rs-one.sh, at most RESTACK_MAX_PUSH (6) pushes per run.
# Off switch: touch rr/RESTACK-OFF. Skips per PR: rr/restack-skip.txt. Log: rr/restack-log.tsv. Lane notices: rr/restack-notices.txt.
# RESTACK_DRY=1: decisions only, nothing pushed (rs-one.sh honours it).
set -u; RR=/var/tmp/example-lane/rr; MAXP=${RESTACK_MAX_PUSH:-6}
export PATH=$(dirname $(command -v gh)):/usr/local/bin:/usr/bin:/bin:$PATH
[ -e $RR/RESTACK-OFF ] && { echo "$(date -u +%FT%TZ) RESTACK-OFF present: nothing done"; exit 0; }
M=$(timeout 30 git -C /home/reviewer/src/sample_project6 ls-remote origin refs/heads/main | cut -f1)
[[ "$M" =~ ^[0-9a-f]{40}$ ]] || { echo "$(date -u +%FT%TZ) MAIN-READ-FAIL"; exit 0; }
C=$(mktemp /var/tmp/l6rd/rs-cand.XXXXXX); timeout 600 python3 $RR/rs-sweep.py $M > $C 2> $C.err; cat $C.err
echo "$(date -u +%FT%TZ) main=${M:0:8} candidates=$(grep -c . $C)${RESTACK_DRY:+ DRY}"
p=0
while IFS=$'\t' read -r n cu tag; do
  [ $p -ge $MAXP ] && { echo "MAX-PUSH $MAXP reached: #$n and later wait for the next run"; break; }
  out=$(timeout 600 bash $RR/rs-one.sh $n $M "$cu" </dev/null 2>&1); echo "$out  (red row $tag)"
  printf '%s\n' "$out" | grep -q "^#$n PUSHED" && p=$((p+1))
done < $C
rm -f $C $C.err
echo "$(date -u +%FT%TZ) done pushes=$p"
