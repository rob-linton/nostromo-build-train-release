#!/bin/bash
# test-autocover-tlnofix.sh (L6 3 Dec, XO GO 22:2xZ): autocover.sh with stubs in a temp RR. Both halves:
#  STOP half: a TL-NOFIX refusal is logged, leaves NO held marker and is never retried; a held marker of a PR that is not OPEN is dropped.
#  KEEP half: a real HOLD (NO LAUNCH LINE) still leaves a marker and is retried each pass; an unreadable open list keeps the marker.
# Usage: test-autocover-tlnofix.sh [autocover.sh path]
AC=${1:-$(dirname "$0")/autocover.sh}; T=$(mktemp -d); bad=0; P=99901; H=cc61c6f5$(printf '0%.0s' $(seq 32)); h8=${H:0:8}
mkdir -p $T/rr/launch $T/ha $T/bin; cp "$(dirname "$0")/tlhold-int.sh" $T/rr/
cat > $T/rr/queue-X-coversplit.sh <<'S'
P=$1; H=$2; D=$(dirname "$0"); for g in $3; do k=$(printf '%s' "$g" | md5sum | cut -c1-4); echo x >> $D/calls
  case "$(cat $D/mode-$(basename $g) 2>/dev/null)" in
    tlnofix) echo "COVERSPLIT #$P ${H:0:8} $g db=1 -> TL-NOFIX-NOT-LAUNCHED $g";;
    hold) echo "COVERSPLIT #$P ${H:0:8} $g db=1 -> NO LAUNCH LINE";;
    *) t=cover${P}g$k-${H:0:8}-x; echo '{}' > "$D/launch/$t.json"; echo "COVERSPLIT #$P ${H:0:8} $g -> $t DETACHED-LAUNCH rc=0 tag=$t";; esac; done
S
printf '#!/bin/bash\ncat %s/open 2>/dev/null; [ -e %s/open ]\n' $T $T > $T/bin/gh; chmod +x $T/bin/gh
arm() { printf 'ARM %s head=%s x\nARM-DONE %s\n' $P $h8 $P > $T/ha/run-$P-par.log; touch -d '10 minutes ago' $T/stamp; echo '{}' > $T/ha/l6-$P-res-x-par.json; }
reset() { rm -rf $T/rr/launch/* $T/rr/launch/.autocover-* $T/rr/calls $T/rr/mode-* $T/log; : > $T/log; echo $P > $T/open; }
run() { PATH=$T/bin:$PATH AUTOCOVER_RR=$T/rr AUTOCOVER_HA=$T/ha AUTOCOVER_STAMP=$T/stamp AUTOCOVER_LOG=$T/log AUTOCOVER_HEAD=$H bash "$AC" >/dev/null 2>&1; for _w in $(seq 1 60); do flock -n $T/rr/launch/.autocover-$P.lock true 2>/dev/null && break; sleep 0.5; done; }   # L6 5 Dec: covers launch in the background; wait for its per-PR lock
ok() { if eval "$2"; then echo "PASS $1"; else echo "FAIL $1"; bad=$((bad+1)); fi; }
calls() { wc -l < $T/rr/calls 2>/dev/null || echo 0; }; hm=$T/rr/launch/.autocover-held-$P-$h8
# STOP 1: one gate, TL-NOFIX
reset; printf '%s\n' 'print("scripts/check-tests-lane.sh")' > $T/rr/armcover-list.py; echo tlnofix > $T/rr/mode-check-tests-lane.sh; arm
run; ok "STOP: TL-NOFIX gate -> no held marker, one TL-NOFIX line naming the rebase" '[ ! -e $hm ] && [ $(grep -c "TL-NOFIX #$P $h8: .*needs a rebase onto main" $T/log) = 1 ] && ! grep -q "HELD #" $T/log'
c=$(calls); run; run; ok "STOP: two more passes never retry it (coversplit not called again, still one line)" '[ $(calls) = $c ] && [ $(grep -c "TL-NOFIX #" $T/log) = 1 ]'
# STOP 2: mixed, gate a launches + tests-lane TL-NOFIX -> settled, no marker
reset; printf '%s\n' 'print("scripts/check-a.sh scripts/check-tests-lane.sh")' > $T/rr/armcover-list.py; echo tlnofix > $T/rr/mode-check-tests-lane.sh; arm
run; ok "STOP: launched gate + TL-NOFIX gate -> no marker, a launched once" '[ ! -e $hm ] && [ $(ls $T/rr/launch | grep -c "^cover") = 1 ]'
# KEEP 1: a real HOLD still leaves the marker and is retried every pass
reset; printf '%s\n' 'print("scripts/check-b.sh")' > $T/rr/armcover-list.py; echo hold > $T/rr/mode-check-b.sh; arm
run; ok "KEEP: real HOLD -> marker + HELD line" '[ -e $hm ] && grep -q "HELD #$P $h8 launched 0 of 1" $T/log'
c=$(calls); run; run; ok "KEEP: the HOLD is retried on each later pass" '[ $(calls) = $((c+2)) ] && [ -e $hm ]'
rm $T/rr/mode-check-b.sh; run; ok "KEEP: when the hold lifts the gate launches and the marker goes" '[ ! -e $hm ] && [ $(ls $T/rr/launch | grep -c "^cover") = 1 ]'
# STOP 3 / KEEP 2: held marker of a PR that is not open; and an unreadable open list
reset; echo hold > $T/rr/mode-check-b.sh; arm; run; echo 11111 > $T/open; c=$(calls)
run; ok "STOP: held PR no longer OPEN -> HELD-CLOSED, marker dropped, not retried" '[ ! -e $hm ] && grep -q "HELD-CLOSED #$P $h8" $T/log && [ $(calls) = $c ]'
reset; echo hold > $T/rr/mode-check-b.sh; arm; run; rm $T/open; c=$(calls)
run; ok "KEEP: open list unreadable -> marker kept and the retry still runs" '[ -e $hm ] && [ $(calls) = $((c+1)) ] && ! grep -q HELD-CLOSED $T/log'
rm -rf $T; echo "TEST-AUTOCOVER-TLNOFIX $([ $bad = 0 ] && echo PASS || echo "FAIL ($bad)")"; exit $bad
