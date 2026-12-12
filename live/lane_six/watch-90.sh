#!/bin/bash
# watch-90: emit END for my rows launched since 23:31Z 11 Dec (launchers 2778-2799)
seen=/tmp/lane_six/watch-90.seen; touch $seen
while :; do
python3 - "$seen" <<'P' 2>&1 | grep --line-buffered -E "END|Error|error" | head -n 40
import sqlite3,sys
c=sqlite3.connect('file:/home/reviewer/train-v3/state.db?mode=ro',uri=True)
seen=set(open(sys.argv[1]).read().split())
out=open(sys.argv[1],'a')
for t,h,s,rc,st in c.execute("select tag,host,slot,rc,steps from rows where launched_at>=1797032000-600 and state='ended' and (tag like 'l6%' or tag like 'gatedw%')"):
  if t in seen: continue
  print(f"END {t} {h}/{s} rc={rc} steps={st}",flush=True); out.write(t+"\n")
P
rs=/tmp/lane_six/watch-90.refseen; pl=/var/tmp/example-lane/rr/placements.log; [ -e $rs ] || grep -aF ' NOT-LAUNCHED ' $pl | grep -F ' why=refused ' > $rs; grep -aF ' NOT-LAUNCHED ' $pl | grep -F ' why=refused ' | grep -vxFf $rs | tee -a $rs | sed -u 's/^/ROW-REFUSED (not launched: re-place it or rule it out) /'   # L6 12 Dec (XO order: no silent size drop): every NEW why=refused placement line, once
sleep 60; done
