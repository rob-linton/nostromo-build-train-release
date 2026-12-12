#!/bin/bash
# gen-sets.sh <launcher-no> <p:sha-or-prefix:set:base40>...: L9 rowsets-1937 set -> launcher (named rowsr + gated + gate row with col-4 "-" scripts); refuses on head/remote mismatch or missing gate
N=$1; shift; R=/home/reviewer/src/sample_project6; D=/var/tmp/lane-nine/rowsets-1937; F=/tmp/lane_six/postcut-rows-$N.sh
{ head -n 39 /tmp/lane_six/postcut-rows-2761.sh; echo "D=$D"
for x in "$@"; do IFS=: read p h s b <<<"$x"
 h=$(git -C $R rev-parse --verify -q "$h^{commit}") || h=BAD; r=$(cd $R && gh pr view $p --json headRefOid -q .headRefOid); [ "$r" = "$h" ] || h="BAD-remote-$r"
 re=$(cut -d'|' -f1 $D/$s.gated | sed 's/^T://; s/[][]/\\&/g' | paste -sd'|')
 gs=$(sed 's/^T://' $D/$s.gaterow 2>/dev/null | while read g; do f=$(git -C $R show $h:scripts/local-gates.tsv 2>/dev/null | awk -F'\t' -v g="$g" '($1 ~ ("^scripts/(check-)?" g "\\.sh$") || $1 ~ ("^deploy/" g "\\.sh$")) && $4=="-" {print $1; exit}'); echo "${f:-MISSING-$g}"; done | paste -sd' ')
 echo "# #$p $s"; echo "H=$h; B=$b"
 echo "( mapfile -t S < \$D/$s.named; rowsr $p \$H l6nr$p 1 \"\${S[@]}\" </dev/null ) &"
 [ -n "$re" ] && echo "( gated $p \$H \$B '^T:($re)\$' w$p </dev/null ) &"
 [ -n "$gs" ] && echo "( gate $p \$H l6gw$p 1 \"$gs\" </dev/null ) &"
 echo "wait"
done; echo "echo \"$N DONE \$(date -u +%TZ)\""; } > $F
grep -cE 'BAD|MISSING' $F; grep -E '^(H=|\( gate )' $F | cut -c1-200; bash -n $F && echo SYNTAX-OK
# budget check (L6 12 Dec 00:1xZ, after 2793 was OVER-BUDGET-refused): print n vs the OVER-BUDGET-ALLOW max per PR
for x in "$@"; do p=${x%%:*}; n=$(python3 -c "import sqlite3; c=sqlite3.connect('file:/home/reviewer/train-v3/state.db?mode=ro',uri=True); r=c.execute('select launches from change_launches where pr=?',($p,)).fetchone(); print(r[0] if r else 0)"); mx=$(awk -v p=$p '$1==p{m=$2} END{print m+0}' /var/tmp/example-lane/rr/OVER-BUDGET-ALLOW); if [ "$n" -gt 40 ] && [ "$n" -ge "$mx" ]; then echo "BUDGET-STOP #$p n=$n max=$mx: needs an XO line before launch"; else echo "budget #$p n=$n max=$mx ok"; fi; done
