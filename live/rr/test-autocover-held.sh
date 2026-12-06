#!/bin/bash
# test-autocover-held.sh (L6 3 Dec, XO): autocover.sh with stubs in a temp RR. A split that launches 1 of 2 gates (slotpick
# HOLD) leaves a held marker; later passes relaunch ONLY the missing gate (never the launched one) until it launches; then
# the marker is gone. A moved head drops the marker. Usage: test-autocover-held.sh [autocover.sh path]
AC=${1:-$(dirname "$0")/autocover.sh}; T=$(mktemp -d); bad=0; P=99901; H=cc61c6f5$(printf '0%.0s' $(seq 32)); h8=${H:0:8}
mkdir -p $T/rr/launch $T/ha; cp "$(dirname "$0")/tlhold-int.sh" $T/rr/
printf '%s\n' 'print("scripts/check-a.sh scripts/check-b.sh")' > $T/rr/armcover-list.py
cat > $T/rr/queue-X-coversplit.sh <<'S'
P=$1; H=$2; for g in $3; do k=$(printf '%s' "$g" | md5sum | cut -c1-4)
  if [ "$g" = scripts/check-b.sh ] && [ ! -e "$(dirname "$0")/allow-b" ]; then echo "COVERSPLIT #$P ${H:0:8} $g -> NO LAUNCH LINE"; continue; fi
  n=$(ls "$(dirname "$0")"/launch/ | wc -l); t=cover${P}g$k-${H:0:8}-x$n; echo '{}' > "$(dirname "$0")/launch/$t.json"
  echo "COVERSPLIT #$P ${H:0:8} $g -> $t DETACHED-LAUNCH rc=0 tag=$t"; done
S
printf 'ARM %s head=%s x\nARM-DONE %s\n' $P $h8 $P > $T/ha/run-$P-par.log; touch -d '10 minutes ago' $T/stamp; echo '{}' > $T/ha/l6-$P-res-x-par.json
run() { AUTOCOVER_RR=$T/rr AUTOCOVER_HA=$T/ha AUTOCOVER_STAMP=$T/stamp AUTOCOVER_LOG=$T/log AUTOCOVER_HEAD=${1:-$H} OPEN=" $P " bash "$AC" >/dev/null 2>&1; for _w in $(seq 1 60); do flock -n $T/rr/launch/.autocover-$P.lock true 2>/dev/null && break; sleep 0.5; done; }   # L6 5 Dec: covers launch in the background; wait for its per-PR lock
ok() { if eval "$2"; then echo "PASS $1"; else echo "FAIL $1"; bad=$((bad+1)); fi; }
na() { ls $T/rr/launch/ | grep -c "^cover${P}g$(printf '%s' scripts/check-a.sh | md5sum | cut -c1-4)-"; }
nb() { ls $T/rr/launch/ | grep -c "^cover${P}g$(printf '%s' scripts/check-b.sh | md5sum | cut -c1-4)-"; }
run; ok "pass 1: gate a launched, b held -> marker + HELD line" '[ $(na) = 1 ] && [ $(nb) = 0 ] && [ -e $T/rr/launch/.autocover-held-$P-$h8 ] && grep -q "HELD #$P $h8 launched 1 of 2" $T/log'
run; ok "pass 2 (arm not newer): only b retried, a NOT relaunched, marker kept" '[ $(na) = 1 ] && [ $(nb) = 0 ] && [ -e $T/rr/launch/.autocover-held-$P-$h8 ] && grep -q "gates: scripts/check-b.sh ->" $T/log'
touch $T/rr/allow-b; run; ok "pass 3: b launches, a still once, marker gone" '[ $(na) = 1 ] && [ $(nb) = 1 ] && [ ! -e $T/rr/launch/.autocover-held-$P-$h8 ]'
run; ok "pass 4: nothing more launched" '[ $(na) = 1 ] && [ $(nb) = 1 ]'
: > $T/rr/launch/.autocover-held-$P-$h8; run 99999999$(printf '0%.0s' $(seq 32)); ok "a moved head drops the marker (HELD-STALE), nothing launched" '[ ! -e $T/rr/launch/.autocover-held-$P-$h8 ] && grep -q HELD-STALE $T/log && [ $(nb) = 1 ]'
rm -rf $T; echo "TEST-AUTOCOVER-HELD $([ $bad = 0 ] && echo PASS || echo "FAIL ($bad)")"; exit $bad
