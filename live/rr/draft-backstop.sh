#!/bin/bash
# PURPOSE: READY-ON-PUSH backstop (XO/observer 23 Dec, install first): flip an open DRAFT to READY when its head is green,
# it is not stacked (base main), not held (rr/HOLD-<PR>.txt or a "hold" label), and not labelled wip. Kind a/b/c changes
# waiting on the observer's YES are READY + HOLD-<PR>.txt (option ii), so the hold check covers them.
# Green = at least one row at the head (state.db rows.sha = head40) and every such row ended with rc 0 (a queued,
# running, notrun or red row = not green). One log line per decision in rr/draft-backstop.log.
# Switches: rr/DRAFT-BACKSTOP-OFF = do nothing; rr/DRAFT-BACKSTOP-LIVE absent = DRY (logs WOULD-FLIP, flips nothing).
set -u; RR=/var/tmp/example-lane/rr; G=/home/reviewer/src/sample_project6; LOG=$RR/draft-backstop.log
now=$(date -u +%FT%TZ); [ -e $RR/DRAFT-BACKSTOP-OFF ] && { echo "$now OFF" >> $LOG; exit 0; }
live=0; [ -e $RR/DRAFT-BACKSTOP-LIVE ] && live=1
J=$(cd $G && timeout 60 gh pr list --state open --search 'draft:true' --limit 300 \
  --json number,headRefOid,baseRefName,labels,isDraft 2>/dev/null) || { echo "$now GH-ERROR list failed; nothing done" >> $LOG; exit 0; }
python3 -I - "$J" <<'PY' | while IFS=$'\t' read -r p h base labs; do
import json, sys
for x in json.loads(sys.argv[1]):
    if not x.get('isDraft'): continue
    print(x['number'], x['headRefOid'], x['baseRefName'], ','.join(l['name'] for l in x.get('labels', [])) or '-', sep='\t')
PY
  h8=${h:0:8}; why=
  [ "$base" = main ] || why="stacked on $base"
  [ -z "$why" ] && [ -e "$RR/HOLD-$p.txt" ] && why="held (rr/HOLD-$p.txt)"
  [ -z "$why" ] && [[ ",$labs," == *",hold,"* ]] && why="held (label hold)"
  [ -z "$why" ] && [[ ",${labs,,}," == *",wip,"* ]] && why="labelled wip"
  if [ -z "$why" ]; then
    g=$(python3 -I -c "
import sqlite3,sys; c=sqlite3.connect('file:/home/reviewer/train-v3/state.db?mode=ro',uri=True)
r=c.execute('select state,rc from rows where sha=?',(sys.argv[1],)).fetchall()
if not r: print('no row at the head')
elif any(s!='ended' for s,_ in r): print('%d of %d rows not ended' % (sum(s!='ended' for s,_ in r), len(r)))
elif any(rc!=0 for _,rc in r): print('%d of %d rows red' % (sum(rc!=0 for _,rc in r), len(r)))
else: print('GREEN %d rows' % len(r))" "$h" 2>/dev/null) || g="state.db unreadable"
    [[ "$g" == GREEN* ]] || why="not green: $g"
  fi
  if [ -n "$why" ]; then echo "$now KEEP #$p $h8 $why" >> $LOG; continue; fi
  if [ $live = 0 ]; then echo "$now WOULD-FLIP #$p $h8 ($g; base main; no hold; no wip) DRY" >> $LOG; continue; fi
  cur=$(cd $G && timeout 30 gh pr view $p --json headRefOid,isDraft -q '.headRefOid+" "+(.isDraft|tostring)' 2>/dev/null)
  [ "$cur" = "$h true" ] || { echo "$now KEEP #$p $h8 moved or flipped since the list ($cur)" >> $LOG; continue; }
  # XO 27 Dec 20:01 (#91486): a PR that somebody MADE a draft stays one, whatever its rows say; only its author sets it ready again.
  # The last draft/ready event decides; no such event = opened as a draft (this backstop's own case); unreadable = KEEP.
  ev=$(cd $G && timeout 60 gh api --paginate "repos/ExampleOrg/sample_project/issues/$p/timeline?per_page=100" -q '.[]|select(.event=="convert_to_draft" or .event=="ready_for_review")|.event' 2>/dev/null; echo "rc=$?")
  [ "${ev##*rc=}" = 0 ] || { echo "$now KEEP #$p $h8 timeline unreadable" >> $LOG; continue; }
  [ "$(grep -v '^rc=' <<< "$ev" | tail -n 1)" = convert_to_draft ] && { echo "$now KEEP #$p $h8 made a draft by hand (XO 27 Dec)" >> $LOG; continue; }
  if (cd $G && timeout 30 gh pr ready $p >/dev/null 2>&1); then echo "$now FLIPPED #$p $h8 READY ($g; base main; no hold; no wip)" >> $LOG
  else echo "$now FLIP-FAILED #$p $h8 gh pr ready rc!=0" >> $LOG; fi
done
exit 0
