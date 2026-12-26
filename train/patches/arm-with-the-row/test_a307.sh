#!/bin/bash
# runs the real lines (rowshas and the per-head hold tests) of the file given over five heads and a scratch state.db. Nothing is started. test_a307.sh <autoarm.sh>
f=$1; T=$(mktemp -d); A=$T/a RR=$T/rr; mkdir -p $A $RR; export AA_STATE=$T/state.db
h(){ printf "$1%.0s" $(seq 40); }
python3 -I - $AA_STATE $(h a) $(h b) $(h c) $(h d) <<'P'
import sqlite3,sys,time
c=sqlite3.connect(sys.argv[1]); c.execute('create table rows(sha,state,started_at)'); n=time.time()
c.executemany('insert into rows values(?,?,?)',[(sys.argv[2],'running',n-60),(sys.argv[3],'queued',None),(sys.argv[4],'ended',n-9*86400),(sys.argv[5],'ended',n-600)]); c.commit()
P
touch $RR/HOLD-5.txt; echo 6 > $A/held-by-name.txt
say(){ echo "      $*"; }
{ sed -n '/^rowshas=; /,/^print.*rowshas\|2>\/dev\/null) "$/p' $f; echo 'while read -r p H lb; do h8=${H:0:8}'; sed -n '/^  \[ -e "\$RR\/HOLD-\$p.txt" \] && say/,/^  \[\[ \$p =~/p' $f | sed '$d'; echo 'echo "ARM $p"; done'; } > $T/part.sh
run(){ . $T/part.sh <<< "1 $(h a) ,hold,
2 $(h b) ,hold,
3 $(h c) ,hold,
4 $(h e) ,x,
5 $(h f) ,hold,
6 $(h d) ,hold,"; }
got=$(run | grep ^ARM | tr '\n' ' '); echo "  as is: $got"
touch $A/HELD-ROW-ARM-OFF; off=$(run | grep ^ARM | tr '\n' ' '); rm $A/HELD-ROW-ARM-OFF; echo "  switched off: $off"
mv $AA_STATE $T/gone; un=$(run | grep ^ARM | tr '\n' ' '); echo "  state.db not readable: $un"; rm -rf "${T:?}"
[ "$got" = "ARM 1 ARM 4 ARM 5 " ] && [ "$off" = "ARM 4 ARM 5 " ] && [ "$un" = "ARM 4 ARM 5 " ] && echo OK || echo "NOT the new rule"
