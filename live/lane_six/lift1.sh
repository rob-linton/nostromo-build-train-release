#!/bin/bash
# L6 24 Dec: lift1.sh <PR> <head8> "<why>": lift a hold by hand (docs only, or an expected-red pair): head read back, file to retired/, label off.
[ $# = 3 ] && [ ${#3} -ge 25 ] || { echo "REFUSED: exactly 3 arguments, the reason in 25 characters or more (24 Dec: a trial call with reason x lifted #89436, which merged)"; exit 2; }
cd /home/reviewer/src/sample_project6; RR=/var/tmp/example-lane/rr; p=$1; h=$(gh pr view $p -R ExampleOrg/sample_project --json headRefOid -q .headRefOid); [ "${h:0:8}" = "$2" ] || { echo "HEAD-MOVED $p ${h:0:8}"; exit 1; }
grep -qP "^$p\t$h\tCLEAN\t" /var/tmp/lane-nine/review-verdicts.tsv || { echo "NO-CLEAN $p $2"; exit 1; }
echo "$(date -u +%FT%TZ) L6 LIFTED by hand at $2: $3" >> $RR/HOLD-$p.txt; mv -n $RR/HOLD-$p.txt $RR/retired/HOLD-$p.lifted-$(date -u +%Y%m%dT%H%M%SZ).txt; gh pr edit $p -R ExampleOrg/sample_project --remove-label hold >/dev/null && echo "LIFTED $p $2"
[ "$(gh pr view $p -R ExampleOrg/sample_project --json isDraft,baseRefName -q "\"\(.isDraft) \(.baseRefName)\"")" = "true main" ] && gh pr ready $p -R ExampleOrg/sample_project 2>&1 | tail -1 | cut -c1-90
