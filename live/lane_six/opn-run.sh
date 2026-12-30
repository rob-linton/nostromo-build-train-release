#!/bin/bash
# Archived incomplete variant. Its final else has no matching if.
# Fail closed until the intended dispatch condition can be established.
printf "%s\n" "This historical helper is disabled." >&2
exit 2
# L6 25 Dec: op.sh <head40> <branch> "<title>" <body> "<hold words, end reader: Lx>" [draft]: clean the body, joincheck, push the branch, open the PR on hold
set -u; cd /home/reviewer/src/sample_project6; H=$1 B=$2 T=$3 F=$4 W=$5; [ ${#H} = 40 ] || exit 2
bash /tmp/lane_six/joincheck.sh $H refs/l2sim/main-now > /tmp/lane_six/op-$$.txt 2>&1 || { echo "JOIN-REFUSED ${H:0:8} $(tail -3 /tmp/lane_six/op-$$.txt|tr '\n' ' ')"; exit 1; }
git log --format=%B refs/l2sim/main-now..$H | grep -qiE 'co-authored-by: *claude|generated with|noreply@anthropic' && { echo "AI-LINE ${H:0:8}"; exit 1; }
[ -s "$F" ] || { echo "NO-BODY ${H:0:8} $F"; exit 1; }; O=/tmp/lane_six/opb-${H:0:8}.md
python3 -I - "$F" "$O" "$T" <<'P'
import sys,re
s=open(sys.argv[1]).read();t=sys.argv[3]
l=s.split('\n');k=0
while k<len(l) and not l[k].strip():k+=1
if k<len(l) and re.sub(r'^#+\s*','',l[k]).strip().lower()==t.lower(): l=l[k+1:]
s='\n'.join(l).lstrip('\n');s=s.replace(' — ',': ').replace('—','-').replace(' – ',': ')
s=re.sub(r'(?i)\b(close[sd]?|fix(?:e[sd])?|resolve[sd]?)(\W{0,4})#(\d+)',r'see #\3',s)
open(sys.argv[2],'w').write(s)
P
if [ "${OKNAMES:-}" = 1 ]; then pat='co-authored|generated (with|by)|assisted by|claude code'; else pat='claude|anthropic'; fi  # OKNAMES=1: product text of #90401 only (the operator's order), attribution still refused
grep -viE '\.claude/' $O | grep -qiE "$pat" && { echo "NAMES-AI in body $O"; exit 1; }
r=$(git ls-remote origin refs/heads/$B | cut -f1); if [ -z "$r" ]; then git push -q --no-verify origin $H:refs/heads/$B 2>&1 | tail -2; elif [ "$r" != $H ]; then echo "BRANCH-EXISTS $B at ${r:0:8}"; exit 1; fi
N=$(gh api repos/ExampleOrg/sample_project/pulls -f title="$T" -f head=$B -f base=main -F body=@$O -q .number) && echo "OPEN-NOHOLD ${H:0:8}=$N"; exit
echo "HOLD #$N at ${H:0:8} ($(date -u +%FT%TZ), L6): $W" > /var/tmp/example-lane/rr/HOLD-$N.txt; gh api $R/issues/$N/labels -f 'labels[]=hold' -q '.[].name' | tr '\n' ' '; echo "OPEN-DRAFT ${H:0:8}=$N"
# Unmatched branch in the original snapshot
# else bash /tmp/lane_six/openr.sh $H $B "$T" $O "$W"; fi
