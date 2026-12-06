#!/bin/bash
# test-autocover-idle.sh: both halves of autocover-idle.sh. A dummy "pass" (bash <path>) must read BUSY; a caller whose own
# command line merely mentions the path (the 22:23Z self-match) must read IDLE; --wait returns IDLE once the pass ends.
T=$(mktemp -d); bad=0; P=$T/autocover.sh; printf 'sleep 60\n' > $P; H=$(dirname "$0")/autocover-idle.sh
ok() { if eval "$2"; then echo "PASS $1"; else echo "FAIL $1"; bad=$((bad+1)); fi; }
o=$(bash -c "echo $P >/dev/null; AUTOCOVER_IDLE_PATH=$P bash $H"); ok "self-mention in the caller's own command line is IDLE" '[ "$o" = IDLE ]'
bash $P & pid=$!; sleep 0.5
o=$(AUTOCOVER_IDLE_PATH=$P bash $H); ok "a running pass (bash <path>) is BUSY with its pid" '[ "$o" = "BUSY $pid" ]'
o=$(AUTOCOVER_IDLE_PATH=$P bash $H --wait 1); ok "--wait shorter than the pass still says BUSY" '[ "${o%% *}" = BUSY ]'
( sleep 2; kill $pid ) & o=$(AUTOCOVER_IDLE_PATH=$P bash $H --wait 15); ok "--wait returns IDLE once the pass ends" '[ "$o" = IDLE ]'
wait $pid 2>/dev/null; rm -rf $T; echo "TEST-AUTOCOVER-IDLE $([ $bad = 0 ] && echo PASS || echo "FAIL ($bad)")"; exit $bad
