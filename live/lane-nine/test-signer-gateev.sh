#!/bin/bash
# test-signer-gateev.sh: the XO 2 Dec gate-row evidence rule, end to end. The host half is the exact snippet the gate rows
# ship (/var/tmp/example-lane/rr/l6-gateev.snip; GATEEV_SNIP overrides), run in a scratch git repo on a gate's output; the
# signer half is parse_gateev() + gate_evidence() from autosign-l9.py (SIGNER overrides). Exit 0 = PASS.
set -u; S=${GATEEV_SNIP:-/var/tmp/example-lane/rr/l6-gateev.snip}; A=${SIGNER:-/var/tmp/lane-nine/autosign-l9.py}
T=$(mktemp -d); trap 'rm -rf "$T"' EXIT; bad=0
git -C $T init -q; mkdir -p $T/backend $T/scripts; echo 'echo hi' > $T/scripts/test-sampleci-deb-depends.sh; echo x > $T/backend/.keep
git -C $T add -A; git -C $T -c user.name=t -c user.email=t@t commit -qm init
# real output of #83784's row debctl13784b-67d8ca8d-f, step T:test-sampleci-deb-depends (note "FAILS"/"PASSES" inside ok lines)
REAL='  ok   self-test: no python3-yaml FAILS, python3-yaml only as an alternative FAILS, python3-yaml as its own group PASSES
  ok   python3-yaml is its own Depends group (the packaged validate-monitoring.sh imports yaml)
SAMPLECI-DEB-DEPENDS: PASS'
ev(){ # $1 = output text, $2 = rc  -> prints the counted checks and reason from the signer
  printf '%s\n' "$1" > $T/o; l=$(cd $T/backend && o=$T/o r=$2 G=scripts/test-sampleci-deb-depends.sh bash -c "$(cat $S)" | grep '^GATEEV-VERDICT ' | sed 's/^GATEEV-VERDICT //')
  python3 -I -c "
import importlib.util,sys; sp=importlib.util.spec_from_file_location('a','$A'); m=importlib.util.module_from_spec(sp); sp.loader.exec_module(m)
e=m.parse_gateev(sys.argv[1]); print(*(m.gate_evidence(e) if e else (0,'unparsed')))" "$l"; }
ok(){ if [ "$2" = 1 ]; then echo "PASS $1"; else echo "FAIL $1 ($3)"; bad=1; fi; }
r=$(ev "$REAL" 0); ok "XO 1: real row output (rc 0, own PASS line, 2 checks; FAILS inside an ok line is not FAIL) -> counts 2" "$([ "${r%% *}" = 2 ] && echo 1 || echo 0)" "$r"
r=$(ev "$(printf '%s\n' "$REAL" | grep -v '^  ok')" 0); ok "XO 2: same row, check lines stripped -> 0" "$([ "${r%% *}" = 0 ] && echo 1 || echo 0)" "$r"
r=$(ev "$(printf '%s\n' "$REAL" | grep -v ': PASS$')" 0); ok "XO 3: rc 0, no PASS line -> 0" "$([ "${r%% *}" = 0 ] && echo 1 || echo 0)" "$r"
r=$(ev "$REAL
NO DATA: dpkg-deb missing" 0); ok "XO 4: rc 0 with a NO DATA line (even before/after its PASS) -> 0" "$([ "${r%% *}" = 0 ] && echo 1 || echo 0)" "$r"
r=$(ev "$(printf '%s\n' "$REAL" | sed 's/^SAMPLECI-DEB-DEPENDS: PASS$/INSTALL-MONITORING-ORDER: PASS/')" 0); ok "XO 5: PASS line names a different gate -> 0" "$([ "${r%% *}" = 0 ] && echo 1 || echo 0)" "$r"
r=$(ev "$REAL" 1); ok "rc 1 -> 0" "$([ "${r%% *}" = 0 ] && echo 1 || echo 0)" "$r"
r=$(ev "$REAL
CFN-TESTS VERDICT=FAIL
VERDICT=FAIL" 0); ok "a later FAIL verdict after its PASS -> 0" "$([ "${r%% *}" = 0 ] && echo 1 || echo 0)" "$r"
r=$(ev "  ok   a SKIP: nothing supported
SAMPLECI-DEB-DEPENDS: PASS" 0); ok "SKIP inside a check line -> 0 (XO: anywhere)" "$([ "${r%% *}" = 0 ] && echo 1 || echo 0)" "$r"
r=$(ev "  ok   x
RESULT: PASS" 0); ok "RESULT: PASS form with a check -> counts" "$([ "${r%% *}" = 1 ] && echo 1 || echo 0)" "$r"
echo 'echo changed' >> $T/scripts/test-sampleci-deb-depends.sh; r=$(ev "$REAL" 0); ok "XO (5): script modified at the head (ad hoc) -> 0" "$([ "${r%% *}" = 0 ] && echo 1 || echo 0)" "$r"
[ $bad = 0 ] && echo TEST-SIGNER-GATEEV PASS || echo TEST-SIGNER-GATEEV FAIL; exit $bad
