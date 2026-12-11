#!/bin/bash
# test-autocover-bg.sh <autocover.sh> [lp.sh] (L6 5 Dec, XO): (a) a partial cover gets retried; (b) a cover gets a slot while a launcher
# holds picks. Stubs in a temp RR; coversplit emulates slotdefault: a "busy" file = HOLD; SLOTPICK_HOLD_WAIT_S>0 waits for it to clear.
AC=$1; LP=${2:-}; T=$(mktemp -d); bad=0; P=99901; H=cc61c6f5$(printf '0%.0s' $(seq 32)); h8=${H:0:8}
mkdir -p $T/rr/launch $T/ha; cp /var/tmp/example-lane/rr/tlhold-int.sh $T/rr/
printf '%s\n' 'print("scripts/check-a.sh scripts/check-b.sh")' > $T/rr/armcover-list.py
cat > $T/rr/queue-X-coversplit.sh <<'S'
D=$(dirname "$0"); P=$1; H=$2; for g in $3; do k=$(printf '%s' "$g" | md5sum | cut -c1-4)
  w=0; while [ -e "$D/busy" ] && [ $w -lt "${SLOTPICK_HOLD_WAIT_S:-0}" ]; do sleep 1; w=$((w+1)); done
  [ "$g" = scripts/check-b.sh ] && [ -e "$D/die-before-b" ] && kill -9 0   # the launch job dies hard (its OWN process group) before gate b
  if [ -e "$D/busy" ]; then echo "COVERSPLIT #$P ${H:0:8} $g -> NO LAUNCH LINE"; continue; fi
  n=$(ls "$D"/launch/ | wc -l); t=cover${P}g$k-${H:0:8}-x$n; printf '{"tag": "%s", "sha": "%s", "args": "%s %s %s "}' $t $H $H cover${P}g$k $g > "$D/launch/$t.json"
  echo "COVERSPLIT #$P ${H:0:8} $g -> $t DETACHED-LAUNCH rc=0 tag=$t"; done
S
arm() { printf 'ARM %s head=%s x\nARM-DONE %s\n' $P $h8 $P > $T/ha/run-$P-par.log; touch -d '10 minutes ago' $T/stamp; echo '{}' > $T/ha/l6-$P-res-x-par.json; }
run() { AUTOCOVER_RR=$T/rr AUTOCOVER_HA=$T/ha AUTOCOVER_STAMP=$T/stamp AUTOCOVER_LOG=$T/log AUTOCOVER_HEAD=$H AUTOCOVER_WAIT_S=${W:-20} OPEN=" $P " bash "$AC" >/dev/null 2>&1; }
settle() { for i in $(seq 1 40); do flock -n $T/rr/launch/.autocover-$P.lock true 2>/dev/null && return; sleep 0.5; done; }
ok() { if eval "$2"; then echo "PASS $1"; else echo "FAIL $1"; bad=$((bad+1)); fi; }
na() { ls $T/rr/launch/ | grep -c "^cover${P}g$(printf '%s' scripts/check-a.sh | md5sum | cut -c1-4)-"; }
nb() { ls $T/rr/launch/ | grep -c "^cover${P}g$(printf '%s' scripts/check-b.sh | md5sum | cut -c1-4)-"; }
reset() { rm -rf $T/rr/launch/* $T/rr/launch/.autocover-* $T/rr/busy $T/rr/die-before-b $T/log; arm; }
# (a1) the launch dies after gate a (killed mid-launch): the pre-launch marker stays, the next pass retries ONLY b
if [ -z "${SKIP_A1:-}" ]; then reset; touch $T/rr/die-before-b; run; settle
ok "(a1) killed after gate a: a launched once, held marker present" '[ $(na) = 1 ] && [ $(nb) = 0 ] && [ -e $T/rr/launch/.autocover-held-$P-$h8 ]'
rm -f $T/rr/die-before-b; settle; run; settle; ok "(a1) next pass: only b launched, a still once, marker gone" '[ $(na) = 1 ] && [ $(nb) = 1 ] && [ ! -e $T/rr/launch/.autocover-held-$P-$h8 ]'; fi
# (a2) legacy partial: a cover record for a, NO marker, a new arm: only b launches (old code: "cover already launched", b never)
reset; k=$(printf '%s' scripts/check-a.sh | md5sum | cut -c1-4); printf '{"tag": "t", "sha": "%s", "args": "%s cover%sg%s scripts/check-a.sh "}' $H $H $P $k > $T/rr/launch/cover${P}g$k-$h8-old.json
run; settle; ok "(a2) partial, no marker, new arm: only b launched" '[ $(na) = 1 ] && [ $(nb) = 1 ] && grep -q "RECHECK #$P" $T/log'
# (a3) a hand cover row naming both gates counts: nothing relaunched (no double run)
reset; printf '{"tag": "cover%sh-%s-z", "sha": "%s", "args": "%s cover%sh scripts/check-a.sh scripts/check-b.sh "}' $P $h8 $H $H $P > $T/rr/launch/cover${P}h-$h8-z.json; touch $T/rr/launch/cover${P}g0000-$h8-old.json
run; settle; ok "(a3) hand row with both gates: nothing launched, HELD-DONE" '[ $(na) = 0 ] && [ $(nb) = 0 ] && grep -q "HELD-DONE #$P" $T/log'
# (a4) a launch record whose args START with the gates (no sha/tag first): still counts, nothing relaunched
reset; printf '{"tag": "x", "sha": "%s", "args": "scripts/check-a.sh scripts/check-b.sh"}' $H > $T/rr/launch/hand${P}-$h8-z.json; touch $T/rr/launch/cover${P}g0000-$h8-old.json
run; settle; ok "(a4) args starting with the gate tokens: nothing launched, HELD-DONE" '[ $(na) = 0 ] && [ $(nb) = 0 ] && grep -q "HELD-DONE #$P" $T/log'
# (c1) a cover waits in the background (marker present, lock held, nothing launched); a SECOND pass runs BOTH loops (arm newer
# again + the held marker): it launches nothing for the PR and logs SKIP; when the slot frees, each gate launches exactly once
reset; touch $T/rr/busy; run; sleep 2; touch $T/ha/l6-$P-res-x-par.json; touch -d '10 minutes ago' $T/stamp
AUTOCOVER_RR=$T/rr AUTOCOVER_HA=$T/ha AUTOCOVER_STAMP=$T/stamp AUTOCOVER_LOG=$T/log AUTOCOVER_HEAD=$H AUTOCOVER_WAIT_S=20 OPEN=" $P " bash "$AC" >/dev/null 2>&1
ok "(c1) second pass while waiting: nothing launched, SKIP logged, one LAUNCH-BG only" '[ $(na) = 0 ] && [ $(nb) = 0 ] && grep -q "SKIP #$P another autocover run is launching it" $T/log && [ $(grep -c "LAUNCH-BG #$P" $T/log) = 1 ]'
rm -f $T/rr/busy; settle; ok "(c1) slot freed: each gate launched exactly once" '[ $(na) = 1 ] && [ $(nb) = 1 ]'
# (a5) the REAL launch-record format: a multi-gate list is shell-escaped in args ("g1\\ g2\\ g3", as queue-X-gaterow writes it)
reset; printf '%s' "{\"tag\": \"cover${P}h-$h8-z\", \"sha\": \"$H\", \"args\": \"$H cover${P}h scripts/check-a.sh\\\\ scripts/check-b.sh \"}" > $T/rr/launch/cover${P}h-$h8-z.json; touch $T/rr/launch/cover${P}g0000-$h8-old.json
run; settle; ok "(a5) escaped multi-gate hand row (real format): nothing launched, HELD-DONE" '[ $(na) = 0 ] && [ $(nb) = 0 ] && grep -q "HELD-DONE #$P" $T/log'
# (b1) a slot frees while the cover waits: the cover launches both gates in the background (old code: one try, 0 of 2)
reset; touch $T/rr/busy; run; sleep 2; ok "(b1) while busy: pass returned, nothing launched yet, NO wait file (L6 12 Dec, XO B: no launcher yield under the ordered picker)" '[ $(na) = 0 ] && [ ! -e $T/rr/launch/.autocover-wait-$P-$h8 ] && grep -q "LAUNCH-BG #$P" $T/log'
rm -f $T/rr/busy; settle; ok "(b1) slot freed: both launched, wait file and marker gone" '[ $(na) = 1 ] && [ $(nb) = 1 ] && [ ! -e $T/rr/launch/.autocover-wait-$P-$h8 ] && [ ! -e $T/rr/launch/.autocover-held-$P-$h8 ]'
# (b2) lp.sh pick yields while a fresh wait file exists (makes no slotpick call), then picks once it is gone
if [ -n "$LP" ]; then cd $T; printf '#!/bin/bash\necho call >> %s/calls; echo q\n' $T > $T/slotpick.sh; : > $T/calls
  touch $T/rr/launch/.autocover-wait-$P-$h8; ( okhead() { return 0; }; . $LP; LP_WAITDIR=$T/rr/launch LP_YIELD_S=0.2 pick tp 15759 0 > $T/picked ) & pp=$!; sleep 1.5
  ok "(b2) launcher yields: 0 slotpick calls while a cover waits" '[ $(wc -l < $T/calls) = 0 ] && [ ! -s $T/picked ]'
  rm -f $T/rr/launch/.autocover-wait-$P-$h8; wait $pp; ok "(b2) cover done: the launcher picks (1 call, slot q)" '[ $(wc -l < $T/calls) = 1 ] && [ "$(cat $T/picked)" = q ]'; cd /; fi
echo "--- log"; sed "s/^/  /" $T/log | cut -c1-160 | tail -n 4
rm -rf $T; echo "TEST-AUTOCOVER-BG $([ $bad = 0 ] && echo PASS || echo "FAIL ($bad)")"; exit $bad
