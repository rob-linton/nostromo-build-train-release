#!/bin/bash
# L6 25 Dec: lift1r.sh <PR> <head8> "<why>": lift1.sh through GitHub's REST half (the GraphQL half refused at 22:25 to 22:30 AEDT)
[ $# = 3 ] && [ ${#3} -ge 25 ] || { echo "REFUSED: exactly 3 arguments"; exit 2; }
R=repos/ExampleOrg/sample_project; RR=/var/tmp/example-lane/rr; p=$1; o=$(gh api $R/pulls/$p -q '"\(.head.sha) \(.draft) \(.state)"') || { echo "NO-ANSWER $p"; exit 1; }; read h d s <<<"$o"
[ "$s" = open ] && [ "${h:0:8}" = "$2" ] || { echo "HEAD-MOVED $p $o"; exit 1; }
grep -qP "^$p\t$h\tCLEAN\t" /var/tmp/lane-nine/review-verdicts.tsv || { echo "NO-CLEAN $p $2"; exit 1; }
gh api -X DELETE $R/issues/$p/labels/hold >/dev/null || { echo "LABEL-STAYS $p: hold kept"; exit 1; }
echo "$(date -u +%FT%TZ) L6 LIFTED by hand at $2: $3" >> $RR/HOLD-$p.txt; mv -n $RR/HOLD-$p.txt $RR/retired/HOLD-$p.lifted-$(date -u +%Y%m%dT%H%M%SZ).txt; echo "LIFTED $p $2 draft=$d"
[ "$d" = true ] && { gh pr ready $p -R ExampleOrg/sample_project 2>&1 | tail -1 | cut -c1-90; }; exit 0
