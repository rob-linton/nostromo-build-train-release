#!/bin/bash
# watch-90: emit END for my rows launched since 23:31Z 11 Dec (launchers 2778-2799)
seen=/tmp/lane_six/watch-90.seen; touch $seen
while :; do
python3 - "$seen" <<'P' 2>/dev/null
import sqlite3,sys
c=sqlite3.connect('file:/home/reviewer/train-v3/state.db?mode=ro',uri=True)
seen=set(open(sys.argv[1]).read().split())
out=open(sys.argv[1],'a')
for t,h,s,rc,st in c.execute("select tag,host,slot,rc,steps from rows where launched_at>=1797032000-600 and state='ended' and (tag like 'l6nr%' or tag like 'gatedw%' or tag like 'l6gw%' or tag like 'l6gt%' or tag like 'l6cv%' or tag like 'l6mv%' or tag like 'l6mu%' or tag like 'l6pf%')"):
  if t in seen: continue
  print(f"END {t} {h}/{s} rc={rc} steps={st}",flush=True); out.write(t+"\n")
P
sleep 60; done
