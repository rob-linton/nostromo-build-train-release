#!/bin/bash
# test-upick.sh: XO/Captain 07:50 fixture. A union row never queues behind a running holder while any slot is empty on
# either host. Runs union-check.sh's upick() against a stub host-load reader and a stub slotpick (empty slot scores 0).
set -u; UC=${UC:-/var/tmp/lane-nine/union-check.sh}; T=$(mktemp -d); trap 'rm -rf "$T"' EXIT; pass=0; fail=0
ok() { pass=$((pass+1)); echo "PASS $1"; }; no() { fail=$((fail+1)); echo "FAIL $1"; }
mkdir -p $T/rr; for s in a b c j k; do echo 'source env-worker_a.sh' > $T/rr/slot$s-q.sh; done
for s in 2e 9 v; do echo 'source env-worker_b.sh' > $T/rr/slot$s-q.sh; done
# stub slotpick: prints the first offered slot that is empty in $T/held (as the real one: empty scores 0, list order breaks ties),
# else the first offered; records what it was offered and whether it was asked for heavy slots only
cat > $T/rr/slotpick.sh <<'SP'
echo "OFFER $* HEAVY=${SLOTPICK_HEAVY:-}" >> $(dirname $0)/../offers; for s in "$@"; do grep -qx "$s" $(dirname $0)/../held || { echo $s; exit 0; }; done; echo $1
SP
cat > $T/bh.sh <<'BH'
grep "^$1 " $(dirname $0)/loads | awk '{print "LOAD", $2, 96}'; grep -q "^$1 " $(dirname $0)/loads && echo "AVAIL 6000"
grep "^$1 " $(dirname $0)/tgts 2>/dev/null | awk '{print "TGT", $2, $3}'
BH
printf 'HEAVY=(${SLOTPICK_HEAVY_SLOTS:-a})\nHEAVY_OK=(${SLOTPICK_HEAVY_OK:-})\n' >> $T/rr/slotpick.sh
eval "$(sed -nE '/^upick\(\) \{/,/UPICK (order|host)=/p' $UC)"
type upick >/dev/null 2>&1 || { echo "FAIL upick not found"; exit 1; }
cr=${cr:-x}; run() { UPICK_RR=$T/rr UPICK_BH=$T/bh.sh upick 2>/dev/null </dev/null; }
printf 'worker_a a 0\nworker_a b 0\nworker_a c 0\nworker_a j 0\nworker_a k 0\nworker_b 2e 0\nworker_b 9 0\nworker_b v 0\n' > $T/tgts
# 1. worker_a is the lower-load host but every slot there is held; worker_b has an empty slot -> the worker_b empty slot
printf 'worker_a 40\nworker_b 90\n' > $T/loads; printf '%s\n' a b c j k 2e v > $T/held
[ "$(run)" = 9 ] && ok "lower-load host full, other host has empty 9 -> 9" || no "picked $(run), want 9"
# 2. both hosts have empties -> the lower-load host's empty slot
printf '%s\n' a b j k > $T/held; [ "$(run)" = c ] && ok "both have empties -> the lower-load host's (c)" || no "picked $(run), want c"
printf 'worker_a 160\nworker_b 30\n' > $T/loads; printf '%s\n' 2e > $T/held; [ "$(run)" = 9 ] && ok "worker_b lower load -> its empty 9" || no "picked $(run), want 9"
# 3. light pick: every slot of both hosts offered, never the heavy-only list
: > $T/offers; run >/dev/null; o=$(tail -n 1 $T/offers)
[ "$(echo $o | tr ' ' '\n' | grep -cxE '[a-z0-9]{1,2}')" = 8 ] && grep -q 'HEAVY=0' <<< "$o" && ok "all 8 slots offered as a light pick ($o)" || no "offer: $o"
# 4. an avoided host is never offered; an unreadable host's slots come last
echo worker_a > $T/rr/SLOTPICK-AVOID; : > $T/offers; run >/dev/null; grep -qE 'OFFER .*\b(a|b|c|j|k)\b' $T/offers && no "hard-avoided host offered" || ok "SLOTPICK-AVOID (every row) host not offered"
rm $T/rr/SLOTPICK-AVOID; mkdir -p $T/rr/SLOTPICK-AVOID-DB.d; echo worker_a > $T/rr/SLOTPICK-AVOID-DB.d/rampg-worker_a; : > $T/offers; run >/dev/null; grep -qE 'OFFER .*\b(a|b|c|j|k)\b' $T/offers && ok "DB-only SLOTPICK-AVOID-DB.d host still offered to a union (no DB step)" || no "DB-only avoid blocked a union"
rm -r $T/rr/SLOTPICK-AVOID-DB.d; printf 'worker_b 30\n' > $T/loads; : > $T/offers; run >/dev/null; o=$(tail -n 1 $T/offers)
[[ "$o" =~ ^OFFER\ (2e|9|v)\  ]] && ok "unreadable host's slots last ($o)" || no "unreadable order: $o"
# 6. M3 (data rule): an __ALL__ union takes a LIGHT slot only with free >= measured peak 5G + margin 10G (slot cap 175G - target)
rm -f $T/rr/SLOTPICK-AVOID; printf 'worker_a 40\nworker_b 90\n' > $T/loads; sed -i 's/^worker_a c .*/worker_a c 170/' $T/tgts
printf '%s\n' a b j k 2e v > $T/held; cr=__ALL__; [ "$(run)" = 9 ] && ok "__ALL__: light c (free 5G < 15G) skipped -> worker_b's 9" || no "__ALL__ picked $(run), want 9"
printf '%s\n' b j k 2e v > $T/held; [ "$(run)" = a ] && ok "__ALL__: heavy-list slot a stays allowed" || no "__ALL__ heavy picked $(run), want a"
printf '%s\n' a b j k 2e v > $T/held; cr=x; [ "$(run)" = c ] && ok "light union: c allowed (rule is __ALL__ only)" || no "light picked $(run), want c"
sed -i 's/^worker_a c .*/worker_a c 150/' $T/tgts; cr=__ALL__; [ "$(run)" = c ] && ok "__ALL__: c with free 25G >= 15G allowed" || no "__ALL__ free picked $(run), want c"; cr=x
# 5. under UNION_QUEUE (tests) union-check does no live pick
grep -q '\[ -n "${UNION_QUEUE:-}" \] || us=$(upick' $UC && ok "no live pick under UNION_QUEUE" || no "UNION_QUEUE guard missing"
echo "test-upick: $pass passed, $fail failed"; [ $fail = 0 ]
