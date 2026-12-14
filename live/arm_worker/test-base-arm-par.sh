#!/bin/bash
# test-base-arm-par.sh: both halves of base-arm-par.sh's refusals and gate pick, dry (BASEARM_DRY=1: nothing pushed, no ssh),
# plus remote-base-arm-par.sh's argument guard. Exit 0 only when every arm gives the wanted exit code AND message.
set -u; B=$(dirname "$(readlink -f "$0")"); T=$(mktemp -d); trap 'rm -rf "$T"' EXIT; f=0
S=a6cbc32e1f52218fc92a05826f13d09b6d2fb83c; s8=${S:0:8}
cat > $T/l6-111-res-worker_b-par.json <<'J'
[{"key":"scripts/a.sh","rc":0,"tail":""},{"key":"scripts/b.sh --self-test","rc":1,"tail":""},{"key":"scripts/c.sh","rc":"NOT-RUN","tail":""},
 {"key":"scripts/d.py x y","rc":2,"tail":""},{"key":"L9:check-migration-order.sh","rc":1,"tail":""},{"key":"scripts/e.sh","rc":"ARM-FAIL","tail":""}]
J
echo '[{"key":"scripts/a.sh","rc":0,"tail":""},{"key":"scripts/c.sh","rc":"NOT-RUN","tail":""}]' > $T/l6-222-res-worker_b-par.json
run(){ local want=$1 pat=$2; shift 2; local o; o=$(BASEARM_DRY=1 BASEARM_HA=$T bash $B/base-arm-par.sh "$@" 2>&1); local rc=$?
  if [ $rc = $want ] && grep -qE -- "$pat" <<< "$o"; then echo "ok   rc=$rc $pat"; else echo "FAIL rc=$rc (want $want /$pat/): $(tr '\n' '|' <<< "$o")"; f=1; fi; }
run 2 'bad host' nohost base-$s8:$S 111
run 2 'ARM-KEY-REFUSED: not base' worker_b $s8:$S 111
run 2 'ARM-KEY-REFUSED: not base' worker_b "base-$s8:$S;id" 111
run 2 'ARM-KEY-REFUSED: not base' worker_b "base-$s8:\$(id)" 111
run 2 'ARM-KEY-REFUSED: sha8 12345678' worker_b base-12345678:$S 111
run 2 "PR '1x'" worker_b base-$s8:$S 1x
run 2 'is not a commit' worker_b base-deadbeef:6ebc3748bdba94f14bbdf0da9d7d45087109829b 111
run 2 'no arm result for #333' worker_b base-$s8:$S 333
run 0 'BASE-ARM-NOTHING-RED #222' worker_b base-$s8:$S 222
o=$(BASEARM_DRY=1 BASEARM_HA=$T bash $B/base-arm-par.sh worker_b base-$s8:$S 111 2>&1); rc=$?
g=$(grep '^BASE-ARM-GATE ' <<< "$o" | cut -d' ' -f2- | tr '\n' '|')
if [ $rc = 0 ] && [ "$g" = 'scripts/b.sh --self-test|scripts/d.py x y|' ] && grep -q "BASE-ARM-PLAN base-$s8 sha=$S from=#111 .* red=2" <<< "$o" && grep -q 'BASE-ARM-DRY' <<< "$o"; then echo "ok   red gates only (b, d): rc0, NOT-RUN, ARM-FAIL and L9: rows left out"; else echo "FAIL pick: rc=$rc gates=$g"; f=1; fi
echo "base-$s8 ARM-DONE base-$s8 secs=5" > $T/run-base-$s8-par.log
run 2 'already DONE at' worker_b base-$s8:$S 111
echo "base-$s8 ARM base-$s8 head=$s8" > $T/run-base-$s8-par.log
run 0 'BASE-ARM-DRY' worker_b base-$s8:$S 111
for a in "16447 111 eA==" "base-$s8 1x eA==" "base-$s8 111 e;A" "base-ABCDEF12 111 eA=="; do
  o=$(bash $B/remote-base-arm-par.sh $a 2>&1); rc=$?; [ $rc = 2 ] && grep -q 'ARM-FAIL bad args' <<< "$o" && echo "ok   remote guard refuses '$a'" || { echo "FAIL remote guard '$a' rc=$rc"; f=1; }; done
[ $f = 0 ] && echo "TEST-BASE-ARM PASS" || echo "TEST-BASE-ARM FAIL"; exit $f
