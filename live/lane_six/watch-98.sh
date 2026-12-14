#!/bin/bash
# watch-98 (L6 14 Dec 03:2xZ: + all l2*, l4* stems; + NOT-LAUNCHED why=error, the 3893 FOLD-TX miss) from watch-92 (adds the lane stems I place: l2int l3rsh l3qhre l4g l4clr l4hstats l5 wzls ad[v-z]; 12 Dec 16:3xZ) from watch-91 (L6 12 Dec 13:5xZ): END for my rows launched since 12:30Z (all my stems, not only l6%/gatedw%), plus new refused placements
seen=/tmp/lane_six/watch-91.seen; touch $seen
while :; do
python3 - "$seen" <<'P' 2>&1 | grep --line-buffered -E "END|Error|error"
import sqlite3,sys,re
c=sqlite3.connect('file:/home/reviewer/train-v3/state.db?mode=ro',uri=True)
seen=set(open(sys.argv[1]).read().split())
out=open(sys.argv[1],'a')
pat=re.compile(r'^(l6|l7|l1|l8b|l8r41c|l8alone|l1pb|l1s|l1r|gatedw|cvpin|ctlch|fullch|mainfeu|lintr|adz|ricw|wgrn|wred|mfn|mgw|mhw|wzlr|krs|kpc|lccw|redfix|rfh|clr|colgrn|cr|l2|l4|l2int|l2w|l3|ssorw|l4of|l2intreds16364|krsv|krsx|l2fold|l2mem|mcpunl|wzlt|l4wrec|l4g|l4clr|l4hstats|l5|wzls|ad[v-z]|l4pinp|l4evt|l1rn|l1hc|l2bt|l3mfb|l7l)')
for t,h,s,rc,st in c.execute("select tag,host,slot,rc,steps from rows where launched_at>=1797078600 and state='ended'"):
  if t in seen or not pat.match(t): continue
  print(f"END {t} {h}/{s} rc={rc} steps={st}",flush=True); out.write(t+"\n")
P
rs=/tmp/lane_six/watch-90.refseen; pl=/var/tmp/example-lane/rr/placements.log; grep -aF ' NOT-LAUNCHED ' $pl | grep -E ' why=(refused|error|draft-one|draft[a-z-]*)' | grep -vxFf $rs | tee -a $rs | sed -u 's/^/ROW-REFUSED (not launched: re-place it or rule it out) /'
sleep 60; done
