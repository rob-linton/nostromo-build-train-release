#!/bin/bash
# test-rampg-cap.sh: XO GO F2. Runs the TEXT l6-rampg-cap-wrap.sh prints (WRAP= overrides) with a stub nextest-lanes.sh.
# Three concurrent RAM PG steps with 2 slots: two run on 127.0.0.12, the third WAITS (no timer, XO 3 Dec) and then runs on
# 127.0.0.12 when a slot frees; it goes to disk only on the guard AVOID flag or a RAM PG not answering; rc propagates; a child left running does not hold the slot; non-matching steps are unchanged. Exit 0 = PASS.
set -u; W=${WRAP:-/var/tmp/example-lane/rr/l6-rampg-cap-wrap.sh}; T=$(mktemp -d); bad=0
trap 'kill $(jobs -p) 2>/dev/null; rm -rf $T' EXIT
mkdir -p $T/scripts $T/lk
cat > $T/scripts/nextest-lanes.sh <<'S'
#!/bin/bash
echo "STUB pg=${SAMPLECI_TEST_PG_HOST:-none}"; sleep ${STUB_SECS:-3}; [ -n "${STUB_CHILD:-}" ] && { setsid sleep 30 </dev/null >/dev/null 2>&1 & echo $! > ${STUB_PIDF:-/dev/null}; }; exit ${STUB_RC:-0}
S
chmod +x $T/scripts/nextest-lanes.sh
ok() { if [ "$2" = 1 ]; then echo "PASS $1"; else echo "FAIL $1"; bad=1; fi; }
C='SAMPLECI_TEST_PG_HOST=127.0.0.12 '$T'/scripts/nextest-lanes.sh --slots 12 -- --locked -p x'
ok "a non-nextest step is unchanged" $([ "$(bash $W 'cargo test -p y')" = 'cargo test -p y' ] && echo 1 || echo 0)
ok "a --fresh off step is unchanged" $([ "$(bash $W "$C --fresh off")" = "$C --fresh off" ] && echo 1 || echo 0)
ok "a disk-PG nextest step is unchanged" $(x='SAMPLECI_TEST_PG_HOST=127.0.0.2 ../scripts/nextest-lanes.sh'; [ "$(bash $W "$x")" = "$x" ] && echo 1 || echo 0)
bash $W "$C" > $T/step.sh
export L6_CAP_HELPER=${CAP_HELPER:-/var/tmp/example-lane/rr/l6cap.sh} L6_CAP_DIR=$T/lk L6_CAP_SLEEP=1 L6_CAP_NOTE=2 L6_CAP_N=2 L6_PGREADY=true L6_RAMPG_DIR=$T/rg   # the 2-slot cases; the live default is 3
mkdir -p $T/rg
for i in 1 2; do STUB_SECS=6 bash $T/step.sh > $T/o$i 2>&1 & done; sleep 1
STUB_SECS=1 bash $T/step.sh > $T/o3 2>&1; r3=$?; wait
ok "steps 1+2 ran on the RAM PG with a slot each" $(grep -h "STUB pg=127.0.0.12" $T/o1 $T/o2 | wc -l | grep -qx 2 && grep -qh "RAMPG-CAP slot=0" $T/o1 $T/o2 && grep -qh "RAMPG-CAP slot=1" $T/o1 $T/o2 && echo 1 || echo 0)
ok "step 3 waited (no timer) and then ran on the RAM PG, never the disk PG" $(grep -qE "RAMPG-CAP slot=[01] of 2 waited=[1-9][0-9]*s" $T/o3 && grep -q "RAMPG-CAP waiting 2s" $T/o3 && grep -q "STUB pg=127.0.0.12$" $T/o3 && ! grep -q "127.0.0.2$" $T/o3 && [ $r3 = 0 ] && echo 1 || echo 0)
for i in 1 2; do STUB_SECS=5 bash $T/step.sh > $T/a$i 2>&1 & done; sleep 1; ( sleep 2; touch $T/rg/AVOID ) & STUB_SECS=0 bash $T/step.sh > $T/a3 2>&1; wait; rm -f $T/rg/AVOID
ok "waiting step goes to disk when the guard sets AVOID" $(grep -q "RAMPG-CAP guard AVOID flag set after" $T/a3 && grep -q "STUB pg=127.0.0.2$" $T/a3 && echo 1 || echo 0)
for i in 1 2; do STUB_SECS=4 bash $T/step.sh > $T/b$i 2>&1 & done; sleep 1; L6_PGREADY=false STUB_SECS=0 bash $T/step.sh > $T/b3 2>&1; wait
ok "a step goes to disk when the RAM PG is not answering" $(grep -q "RAMPG-CAP RAM PG not answering after 0s" $T/b3 && grep -q "STUB pg=127.0.0.2$" $T/b3 && echo 1 || echo 0)
ok "live default L6_CAP_N is 3 and no L6_CAP_WAIT timer remains" $(grep -q "L6_CAP_N:-3" "$L6_CAP_HELPER" && ! grep -q "L6_CAP_WAIT" "$L6_CAP_HELPER" && echo 1 || echo 0)
STUB_SECS=0 STUB_RC=7 bash $T/step.sh > $T/o4 2>&1; r4=$?
ok "the step's rc propagates (7)" $([ $r4 = 7 ] && echo 1 || echo 0)
STUB_SECS=0 STUB_CHILD=1 STUB_PIDF=$T/child.pid bash $T/step.sh > $T/o5 2>&1
STUB_SECS=4 bash $T/step.sh > $T/o6 2>&1 & STUB_SECS=4 bash $T/step.sh > $T/o7 2>&1; wait
ok "a child left running holds no slot (next two OVERLAPPING steps both get the RAM PG)" $(grep -h "STUB pg=" $T/o6 $T/o7 | grep -c "127.0.0.12$" | grep -qx 2 && echo 1 || echo 0)
[ -s $T/child.pid ] && kill "$(cat $T/child.pid)" 2>/dev/null
o8=$(L6_RAMPG_OFF=1 STUB_SECS=0 bash $T/step.sh 2>&1)
grep -q "RAMPG-CAP" $T/o8 2>/dev/null; ok "a RAMPG-OFF row goes straight to the disk PG, no wait" $(echo "$o8" | grep -q "RAMPG-CAP RAM PG off for this row" && echo "$o8" | grep -q "STUB pg=127.0.0.2$" && echo 1 || echo 0)
o9=$(L6_CAP_HELPER=/nonexistent STUB_SECS=0 bash $T/step.sh 2>&1)
ok "helper missing: the step still runs (RAM PG, uncapped) with a RAMPG-CAP line" $(echo "$o9" | grep -q "RAMPG-CAP helper missing" && echo "$o9" | grep -q "STUB pg=127.0.0.12$" && echo 1 || echo 0)
ok "the step text carries the command once" $([ "$(grep -o "nextest-lanes.sh" $T/step.sh | wc -l)" = 1 ] && echo 1 || echo 0)
[ $bad = 0 ] && echo "TEST-RAMPG-CAP: PASS" || echo "TEST-RAMPG-CAP: FAIL"; exit $bad
