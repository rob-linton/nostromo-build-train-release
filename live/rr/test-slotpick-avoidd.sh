#!/bin/bash
# test-slotpick-avoidd.sh: the avoid block of slotpick.sh (SLOTPICK_FILE overrides): SLOTPICK-AVOID for every pick; SLOTPICK-AVOID-DB.d/ only for SLOTPICK_DB=1.
# Runs the block's OWN text with a fake host_of and letters (a,b on worker_a; l,m on worker_b). Exit 0 = PASS.
set -u; F=${SLOTPICK_FILE:-/var/tmp/example-lane/rr/slotpick.sh}; T=$(mktemp -d); trap 'rm -rf $T' EXIT; bad=0
blk=$(awk '/^AV=\$\(dirname "\$0"\)\/SLOTPICK-AVOID/{f=1} f{print} f&&/L=\("\$\{K\[@\]\}"\); fi/{exit}' "$F")
[ -n "$blk" ] || { echo "FAIL block not found"; echo TEST-SLOTPICK-AVOIDD: FAIL; exit 1; }
printf '%s\n' "$blk" > $T/blk.sh
pick() { (cd $T; bash -c 'host_of(){ case $1 in a|b) echo worker_a;; *) echo worker_b;; esac; }; L=(a b l m); set -- x; . ./blk.sh; echo "${L[*]}"' "$T/slotpick.sh" 2>&1 | tail -n 1); }
# the block uses $(dirname "$0"): run with $0 = $T/slotpick.sh
pick() { SLOTPICK_DB=${DB:-0} bash -c 'host_of(){ case $1 in a|b) echo worker_a;; *) echo worker_b;; esac; }; L=(a b l m); . "'$T'/blk.sh"; echo "${L[*]}"' "$T/slotpick.sh" 2>&1 | tail -n 1; }
ok() { if [ "$2" = "$3" ]; then echo "PASS $1 ($2)"; else echo "FAIL $1 (got '$2' want '$3')"; bad=1; fi; }
ok "nothing avoided" "$(pick)" "a b l m"
echo worker_b > $T/SLOTPICK-AVOID; ok "hand file avoids worker_b" "$(pick)" "a b"
rm $T/SLOTPICK-AVOID; mkdir $T/SLOTPICK-AVOID-DB.d; echo worker_b > $T/SLOTPICK-AVOID-DB.d/rampg-worker_b
ok "DB flag, a non-DB pick (union): worker_b still offered" "$(pick)" "a b l m"
ok "DB flag, a DB pick (SLOTPICK_DB=1): worker_b avoided" "$(DB=1 pick)" "a b"
echo worker_a > $T/SLOTPICK-AVOID; ok "hand worker_a + DB flag worker_b, DB pick -> nothing printed" "$(DB=1 pick)" "slotpick: every candidate host is in SLOTPICK-AVOID"
ok "hand worker_a + DB flag worker_b, non-DB pick -> worker_b only" "$(pick)" "l m"
rm -f $T/SLOTPICK-AVOID $T/SLOTPICK-AVOID-DB.d/*; ok "flags cleared -> all hosts back (DB pick)" "$(DB=1 pick)" "a b l m"
[ $bad = 0 ] && echo "TEST-SLOTPICK-AVOIDD: PASS" || echo "TEST-SLOTPICK-AVOIDD: FAIL"; exit $bad
