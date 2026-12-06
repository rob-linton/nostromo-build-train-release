#!/bin/bash
# test-gaterow-rootcwd.sh [launcher] (L6 4 Dec, XO item (3)): queue-X-gaterow.sh's step text, with q() replaced by a printer in a
# temp copy (no slotpick, no ssh, nothing launched; the copy is refused if any live slot file or picker is still sourced).
# Arms: flag unset and =0 give step text byte-identical to the live launcher; =1 runs the gate as `env -C .. <run> <gate>`
# with its wrappers and the GATEEV snippet unchanged (still from backend/). Control: the live launcher fails the =1 arms.
set -u; L=${1:-$(cd "$(dirname "$0")" && pwd)/queue-X-gaterow.sh}; LIVE=${GATEROW_REF:-/var/tmp/example-lane/rr/queue-X-gaterow.sh.bak-rootcwd}   # the pre-flag launcher (reference)
T=$(mktemp -d /tmp/l6-grc.XXXX); trap 'rm -rf "$T"' EXIT; pass=0; fail=0
chk() { if [[ "$3" == $2 ]]; then pass=$((pass + 1)); echo "PASS $1"; else fail=$((fail + 1)); echo "FAIL $1 (got: ${3:0:200})"; fi; }
printf 'P=DETACHED; q() { shift 2; printf "%%s\\n" "$@" > "$OUT"; echo "DETACHED-LAUNCH rc=0 tag=dry"; }\n' > $T/slotzz-q.sh
mk() { sed -e "s|^set -u; cd /var/tmp/example-lane/rr$|set -u; cd $T|" -e 's|^\. /var/tmp/example-lane/rr/slotdefault.sh.*|: slotdefault removed|' "$1" > "$2"
  grep -qE 'slotpick|^\. /var/tmp/example-lane/rr/slot|cd /var/tmp/example-lane/rr$' "$2" && { echo "REFUSE: $2 still reaches a live slot"; exit 3; }; }
mk "$L" $T/new.sh; mk "$LIVE" $T/live.sh
H=$(git -C /home/reviewer/src/sample_project6 rev-parse origin/main); G="scripts/check-local-gate-parity.py scripts/check-anchors.sh+--self-test+-q scripts/check-vector-wire-conformance.sh"
run() { OUT=$T/$1 L6_SLOT=zz env ${2:+L6_GATEROW_ROOT_CWD=$2} bash $T/$3 $H dryt "$G" > /dev/null 2>&1; cat $T/$1 2>/dev/null; }
live=$(run o.live "" live.sh); new=$(run o.new "" new.sh); new0=$(run o.new0 0 new.sh); new1=$(run o.new1 1 new.sh); live1=$(run o.live1 1 live.sh)
chk "launched 3 steps (sanity)"                 '3'                 "$(wc -l <<< "$live")"
chk "flag unset: step text byte-identical"      'same'              "$([ "$live" = "$new" ] && echo same || echo differ)"
chk "flag 0: step text byte-identical"          'same'              "$([ "$live" = "$new0" ] && echo same || echo differ)"
chk "flag 1: .py gate from root"                '*env -C .. python3 scripts/check-local-gate-parity.py > $o 2>&1*' "$(sed -n 1p <<< "$new1")"
chk "flag 1: gate args kept"                    '*env -C .. bash scripts/check-anchors.sh --self-test -q > $o 2>&1*' "$(sed -n 2p <<< "$new1")"
chk "flag 1: wrapper pre still first (backend)" '*env DATABASE_URL=postgresql://$SAMPLECI_TEST_PG_HOST/postgres env -C .. bash scripts/check-vector-wire-conformance.sh*' "$(sed -n 3p <<< "$new1")"
chk "flag 1: no ../ gate path left"             '0'                 "$(grep -c 'bash \.\./scripts\|python3 \.\./scripts' <<< "$new1")"
chk "flag 1: GATEEV snippet unchanged"          'same'              "$([ "$(sed 's/env -C .. \(bash\|python3\) scripts/\1 ..\/scripts/' <<< "$new1")" = "$live" ] && echo same || echo differ)"
chk "control: live launcher ignores the flag"   'same'              "$([ "$live1" = "$live" ] && echo same || echo differ)"
echo "RESULT $pass passed, $fail failed ($L)"; [ $fail = 0 ]
