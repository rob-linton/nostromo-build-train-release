#!/bin/bash
# burst-lift-read.sh (L6 15 Dec): at the #86447 burst lift, read: burst picks, LIFT line, load-hold minutes for #86447 asks,
# ordinary waits during the burst (start_waits.py.burst, window 14:05:50Z-14:35:50Z), #86447 rows running/waiting.
RR=/var/tmp/example-lane/rr; S=1797258950; T0=$((S-1800))
echo "== burst log"; grep -c BURST-PICK $RR/crit-window-burst.log; grep -E 'BURST-(START|LIFT)' $RR/crit-window-burst.log | cut -c1-200
echo "== #86447 asks held by load (distinct minutes, answers log, window)"
awk -v a=$T0 -v b=$S '$1>=a && $1<=b && /#86447/ && /HOLD/ {m[int($1/60)]=1; n++} END {print "hold-answers", n+0, "distinct-minutes", length(m)}' $RR/slotpick-answers.log
echo "== start_waits.py.burst 30 min to lift"
cd /home/reviewer/src/build-train && SW_NOW=$S python3 /var/tmp/bt-narrow-stage/burst-on-de5f/start_waits.py.burst 30 2>&1 | tail -12
echo "== #86447 waiters now"; grep -c '#86447' $RR/slotpick-waiters.tsv
echo "== #86447 rows at 4e3b512f"; python3 /home/reviewer/src/build-train/train/bin/rows.py 4e3b512f 2>&1 | awk '/ RUNNING| running|started/ && !/ended/ {r++} /ended/ {e++} END {print "running", r+0, "ended", e+0}'
