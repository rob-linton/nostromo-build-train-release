#!/bin/bash
# test.sh <script>: the limiter's promises, in a scratch folder (RUSTC_SEM_BASE), never the live locks.
S=$(readlink -f "$1"); W=$(mktemp -d); export RUSTC_SEM_BASE=$W/locks RUSTC_SEM_MIN_GB=0 RUSTC_SEM_N=4; mkdir $RUSTC_SEM_BASE; bad=0
ok(){ if [ "$2" = "$3" ]; then echo "ok   $1 ($2)"; else echo "FAIL $1: got $2, want $3"; bad=1; fi; }
cat > $W/job <<'J'
#!/bin/bash
exec 8>>"$1/n"; flock 8; echo "+ $(date +%s%N)" >&8; exec 8>&-; sleep "$2"; exec 8>>"$1/n"; flock 8; echo "- $(date +%s%N)" >&8
J
chmod +x $W/job
t0=$(date +%s%N); for i in $(seq 24); do bash $S $W/job $W 0.5 & done; wait; t=$(( ($(date +%s%N) - t0) / 1000000 ))
ok "all 24 jobs ran" "$(grep -c + $W/n)" 24; ok "never over 4 at once, and 4 reached" "$(awk '$1=="+"{n++} $1=="-"{n--} n>m{m=n} END{print m}' $W/n)" 4; echo "     24 jobs of 0.5 s on 4 places: $t ms (3000 at best)"
ok "a version probe passes when all is taken" "$(RUSTC_SEM_MIN_GB=99999 timeout 3 bash $S bash -c 'echo ran' --version)" ran
RUSTC_SEM_MIN_GB=99999 timeout 2 bash $S echo ran > $W/o 2> $W/e; ok "under the memory floor nothing starts" "$(cat $W/o)" ""; ok "and it says so once" "$(grep -c 'holding this compile' $W/e)" 1
echo 99999 > $RUSTC_SEM_BASE/rustc-sem.min; (unset RUSTC_SEM_MIN_GB; timeout 2 bash $S echo ran) > $W/o 2>/dev/null; ok "the floor file is read" "$(cat $W/o)" ""; rm $RUSTC_SEM_BASE/rustc-sem.min
for i in 0 1 2 3; do ( exec 7>>$RUSTC_SEM_BASE/rustc-sem/t$i; flock 7; exec sleep 60 ) & P[$i]=$!; done; sleep 0.5
ok "all taken: a compile waits" "$(timeout 3 bash $S echo ran)" ""
echo 2w > $RUSTC_SEM_BASE/rustc-sem.first; ok "a slot in the first list does not wait" "$(CARGO_TARGET_DIR=/home/builduser/review_lane-2w/remote-target-l6 timeout 3 bash $S echo ran)" ran
ok "another slot still waits" "$(CARGO_TARGET_DIR=/home/builduser/review_lane-2/remote-target-l6 timeout 3 bash $S echo ran)" ""
( timeout 20 bash $S date +%s%N > $W/d ) & w=$!; sleep 1.5; k=$(date +%s%N); kill -9 ${P[2]}; wait $w; d=$(( ($(cat $W/d) - k) / 1000000 )); ok "a killed compile's place is taken within 2.5 s ($d ms)" "$([ $d -lt 2500 ] && echo yes)" yes
( exec 7>>$RUSTC_SEM_BASE/rustc-sem/t2; flock 7; exec sleep 60 ) & P[2]=$!; sleep 0.3
export RUSTC_SEM_N=4; TIMEFORMAT='     one waiter for 10 s: user %U s, system %S s'; time timeout 10 bash $S echo ran
kill ${P[@]} 2>/dev/null; wait 2>/dev/null; rm -rf "${W:?}"; [ $bad = 0 ] && echo PASS || echo FAILED; exit $bad
