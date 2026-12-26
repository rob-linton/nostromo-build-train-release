#!/bin/bash
# Both files together: autoarm's real loop (from "rowshas=" to its end) with a stand-in for systemd-run that RUNS the arm script's real file with the
# environment autoarm gave it. The arm itself, gh and the load are stand-ins. test_both.sh <autoarm.sh> <arm-first-seq-noc.sh>
F=$(readlink -f $1); Q=$(readlink -f $2); T=$(mktemp -d); export T Q
A=$T/a RR=$T/rr HA=$T/ha X=$T/x LG=$T/log live= nact=0 free=8 n=0 a=0 s=0 g=0 gused= ARM_PER_HOST=8; mkdir -p $A $RR $HA $X $T/lock $T/out; export AA_STATE=$T/state.db
h(){ printf "$1%.0s" $(seq 40); }
python3 -I - $AA_STATE $(h a) $(h b) $(h d) <<'P'
import sqlite3,sys,time
c=sqlite3.connect(sys.argv[1]); c.execute('create table rows(sha,state,started_at)'); n=time.time()
c.executemany('insert into rows values(?,?,?)',[(sys.argv[2],'running',n-60),(sys.argv[3],'notrun',n-60),(sys.argv[4],'ended',n-600)]); c.commit()
P
touch $RR/HOLD-5.txt; echo 6 > $A/held-by-name.txt; ln -s $Q $X/arm-first-seq-noc.sh
J="1 $(h a) x ,hold,
2 $(h b) x ,hold,
4 $(h e) x ,x,
5 $(h f) x ,hold,
6 $(h d) x ,hold,"; export J
say(){ echo "$*" >> $T/said; }
cat > $T/gh.sh <<'G'
echo "$J" | awk -v p=$1 '$1==p{print $2" "$4}'
G
export ARM_LOCKDIR=$T/lock ARM_AVOID=/dev/null ARM_LOAD_CMD="echo 10" ARM_GH_CMD="bash $T/gh.sh" ARM_RUN_CMD="echo RAN" ARM_OUTDIR=$T/out ARM_RR=$RR
systemd-run(){ local e=(); while [ $# -gt 0 ]; do case "$1" in -E) e+=("$2"); shift 2;; --unit|-p) shift 2;; --user|-q|--collect) shift;; *) break;; esac; done; env "${e[@]}" "$@"; }
{ sed -n '/^rowshas=; /,$p' $F; } > $T/part.sh; . $T/part.sh > $T/o1 2>&1 < /dev/null
got=$(for p in 1 2 4 5 6; do o=$(cat $X/arm-$p-aa*.out 2>/dev/null); grep -q "FS-ARM #$p" <<< "$o" && echo -n "$p:RAN "; grep -q FS-SKIP <<< "$o" && echo -n "$p:started,skipped "; done); echo "  $got"; tail -1 $T/said
rm -rf "${T:?}"; [ "$got" = "1:RAN 4:RAN 5:RAN " ] && echo OK || echo "NOT OK"
