#!/bin/bash
# test-gaterow-rcc.sh [launcher] (L6 5 Dec 18:0xZ, XO GO): queue-X-gaterow.sh ships the live branch-protection contexts for
# check-required-contexts-are-produced.py (the hosts have no gh). q() is replaced by a printer in a temp copy (no slotpick, no
# ssh, nothing launched), as in test-gaterow-rootcwd.sh. gh is a stub (L6_RCC_GH). Arms:
#  - other gates: step text byte-identical to the reference launcher;
#  - ship path: stub gh answers the 3 real contexts -> the step writes them to a file and runs the gate with
#    REQUIRED_CONTEXTS_JSON_FILE; the decoded payload is the same JSON; the real gate (main's script + workflows) then gives rc=0;
#  - falsifier: the same ship path with a context no workflow produces -> the real gate gives rc=1 (the shipped list is used);
#  - failed fetch (stub gh exits 1), empty answer, and an unsafe context name: nothing shipped, step byte-identical to the
#    reference, and the real gate without the file and without gh gives rc=2 (NO DATA);
#  - the gate's own --self-test.
set -u; L=${1:-$(cd "$(dirname "$0")" && pwd)/queue-X-gaterow.sh}; REF=${GATEROW_REF:-/var/tmp/example-lane/rr/queue-X-gaterow.sh.bak-rcc-1759}
T=$(mktemp -d /tmp/l6-rcc.XXXX); trap 'rm -rf "$T"' EXIT; pass=0; fail=0
chk() { if [[ "$3" == $2 ]]; then pass=$((pass + 1)); echo "PASS $1"; else fail=$((fail + 1)); echo "FAIL $1 (got: ${3:0:240})"; fi; }
printf 'P=DETACHED; q() { shift 2; printf "%%s\\n" "$@" > "$OUT"; echo "DETACHED-LAUNCH rc=0 tag=dry"; }\n' > $T/slotzz-q.sh
mk() { sed -e "s|^set -u; cd /var/tmp/example-lane/rr$|set -u; cd $T|" -e 's|^\. /var/tmp/example-lane/rr/slotdefault.sh.*|: slotdefault removed|' "$1" > "$2"
  grep -qE 'slotpick|^\. /var/tmp/example-lane/rr/slot|cd /var/tmp/example-lane/rr$' "$2" && { echo "REFUSE: $2 still reaches a live slot"; exit 3; }; }
mk "$L" $T/new.sh; mk "$REF" $T/ref.sh
mkgh() { printf '#!/bin/bash\n%s\n' "$1" > $T/gh; chmod +x $T/gh; }
R=/home/reviewer/src/sample_project6; H=$(git -C $R rev-parse origin/main)
RCC=scripts/check-required-contexts-are-produced.py; OTHER="scripts/check-local-gate-parity.py scripts/check-anchors.sh+--self-test+-q"
run() { OUT=$T/$1 L6_SLOT=zz L6_RCC_GH=$T/gh bash $T/$2 $H dryt "$3" > $T/$1.stdout 2>&1; cat $T/$1 2>/dev/null; }
# a host-like tree: main's gate script and workflows, no gh on PATH for the gate run
W=$T/wt; mkdir -p $W $T/bin; ln -s "$(command -v python3)" $T/bin/python3; git -C $R archive $H .github/workflows $RCC | tar -x -C $W
gate() { ( cd $W && env PATH=$T/bin ${1:+REQUIRED_CONTEXTS_JSON_FILE=$1} python3 -I $RCC --workflows-dir .github/workflows > /dev/null 2>&1; echo $? ); }
b64of() { grep -oE 'echo [A-Za-z0-9+/=]{8,} \| base64 -d' <<< "$1" | head -n 1 | cut -d' ' -f2; }

REAL='["Detect Rust changes", "Rustfmt", "Flutter analyze"]'
mkgh "echo '$REAL'"
chk "other gates: step text byte-identical to the reference" 'same' "$([ "$(run o1 new.sh "$OTHER")" = "$(run o1r ref.sh "$OTHER")" ] && echo same || echo differ)"
s=$(run o2 new.sh "$RCC"); sr=$(run o2r ref.sh "$RCC")
chk "ship: one step"                                   '1' "$(wc -l <<< "$s")"
chk "ship: gate runs with REQUIRED_CONTEXTS_JSON_FILE" "*env REQUIRED_CONTEXTS_JSON_FILE=\$rcf python3 ../$RCC*" "$s"
chk "ship: the step prints RCC-CONTEXTS-SHIPPED"       '*echo RCC-CONTEXTS-SHIPPED fetched=*' "$s"
chk "ship: step differs from the reference"            'differ' "$([ "$s" = "$sr" ] && echo same || echo differ)"
chk "ship: launcher logs the fetch"                    '*GATEROW-RCC *contexts fetched*Rustfmt*' "$(tail -n 1 $T/gaterow-rcc.log 2>/dev/null)"
b=$(b64of "$s"); echo "$b" | base64 -d > $T/shipped.json 2>/dev/null
chk "ship: decoded payload = the stub's JSON"          'same' "$(python3 -c 'import json,sys; print("same" if json.load(open(sys.argv[1]))==json.loads(sys.argv[2]) else "differ")' $T/shipped.json "$REAL" 2>&1)"
chk "ship: real gate (main) with the shipped file rc=0" '0' "$(gate $T/shipped.json)"
mkgh "echo '[\"Detect Rust changes\", \"Rustfmt\", \"Flutter analyze\", \"No Such Job\"]'"
b=$(b64of "$(run o3 new.sh "$RCC")"); echo "$b" | base64 -d > $T/planted.json 2>/dev/null
chk "falsifier: a context nobody produces ships"       '*No Such Job*' "$(cat $T/planted.json)"
chk "falsifier: real gate with it rc=1"                '1' "$(gate $T/planted.json)"
for c in "exit 1" "echo ''" "echo '[\"x; rm -rf /tmp/zz\"]'" "echo '{\"a\":1}'" "echo 'not json'"; do mkgh "$c"
  s=$(run o4 new.sh "$RCC")
  chk "no ship ($c): step byte-identical to the reference" 'same' "$([ "$s" = "$sr" ] && echo same || echo differ)"
  chk "no ship ($c): launcher says fetch FAILED"           '*GATEROW-RCC *fetch FAILED*' "$(tail -n 1 $T/gaterow-rcc.log 2>/dev/null)"; done
chk "no file, no gh: real gate rc=2 (NO DATA)"         '2' "$(gate "")"
chk "the gate's own --self-test passes"                '*15 passed, 0 failed*' "$(cd $W && python3 -I $RCC --self-test 2>&1 | tail -n 1)"
echo "RESULT $pass passed, $fail failed ($L)"; [ $fail = 0 ]
