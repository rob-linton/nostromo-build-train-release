#!/bin/bash
# L6: w-lift-gen.sh <PR> <head40> "<tag-prefix>@<sha8> ..." "<note>": lift HOLD-<PR> when every listed row (newest of each prefix at its sha) has ended with all steps rc 0 AND the PR head is still <head40>. Red: report, no lift.
set -u; RR=/var/tmp/example-lane/rr; P=$1 H=$2 SPEC=$3 NOTE=$4
for i in $(seq 1 540); do
  r=$(SPEC="$SPEC" python3 - <<'PY'
import sqlite3,json,os
c=sqlite3.connect('file:/home/reviewer/train-v3/state.db?mode=ro',uri=True)
out=[];bad=[];wait=[]
for it in os.environ['SPEC'].split():
    pre,s8=it.split('@')
    r=c.execute("select tag,state,steps from rows where tag like ? and sha like ? order by launched_at desc limit 1",(pre+'%',s8+'%')).fetchone()
    if not r: wait.append(it); continue
    if r[1]!='ended': wait.append(r[0]); continue
    out.append(r[0]); bad+= [f'{r[0]}:{b}={a}' for a,b in json.loads(r[2] or '[]') if a!=0]
if wait: print('WAIT '+' '.join(wait))
elif bad: print('RED '+' '.join(bad))
else: print('GREEN '+' '.join(out))
PY
)
  case "$r" in RED*) echo "NO-LIFT #$P $r"; exit 1;; GREEN*)
    h=$(gh pr view $P -R ExampleOrg/sample_project --json headRefOid --jq .headRefOid); [ "$h" = "$H" ] || { echo "NO-LIFT #$P head moved to ${h:0:8}; $r"; exit 2; }
    [ -f $RR/HOLD-$P.txt ] || { echo "#$P HOLD gone already; $r"; exit 0; }
    ts=$(date -u +%Y%m%dT%H%M%SZ); printf '%s L6 watcher LIFTED: %s; rows %s\n' "$(date -u +%FT%TZ)" "$NOTE" "$r" >> $RR/HOLD-$P.txt; mv $RR/HOLD-$P.txt $RR/retired/HOLD-$P.lifted-$ts.txt; echo "$(date -u +%FT%TZ) L6 watcher lifted HOLD-$P ($NOTE; $r)" >> $RR/CHANGES-l6.txt; echo "LIFTED #$P $r"; exit 0;; esac
  sleep 30; done; echo "TIMEOUT #$P $r"
