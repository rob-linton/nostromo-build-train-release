# wait1.sh <seconds>: returns early when a verdict line, a landing or a row end appears
S=/var/tmp/lane-nine/review-verdicts.tsv; L=/var/tmp/example-lane/rr/loop-logs/train-merge-main.out; a=$(wc -l <$S); l=$(grep -c AUTOMERGED $L); e=$(( $(date +%s)+$1 ))
while [ $(date +%s) -lt $e ]; do read -t 15 <> <(:) ; [ $(wc -l <$S) != $a ] || [ $(grep -c AUTOMERGED $L) != $l ] && { read -t 20 <> <(:); break; }; done
date -u +%T; tail -n +$((a+1)) $S | cut -c1-330; grep -a AUTOMERGED $L | tail -n +$((l+1)) | cut -c1-120
