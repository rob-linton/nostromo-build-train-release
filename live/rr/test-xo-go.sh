#!/bin/bash
# test-xo-go.sh: the XO one-off GO exemption in autosign-l9.py (xo_go_apply). A line "<PR> <head40> <reason prefix> # ruling"
# drops ONLY that reason for that PR at exactly that head, and notes it for the receipt. SIGNER= overrides. Exit 0 = PASS.
set -u; T=$(mktemp -d); trap 'rm -rf "$T"' EXIT
H=e4632cc6fd47c637f34ffca53f3a268cd9f7806d; O=92fd1a62318a5b5b513646c217262ba4ca7e7820
printf '15202 %s T: zero tests reported at this head # XO GO one-off 3 Dec\n15203 %s T: zero # too short? no: 7 chars ok\n99 %s T: # short prefix\n' $H $O $H > $T/go
python3 -I - "${SIGNER:-/var/tmp/lane-nine/autosign-l9.py}" $T/go $H $O <<'PY'
import importlib.util, sys
spec = importlib.util.spec_from_file_location('a', sys.argv[1]); m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
go, H, O = sys.argv[2:5]; bad = 0
def ok(n, c):
    global bad; print(('PASS ' if c else 'FAIL ') + n); bad += not c
W = ['T: zero tests reported at this head', 'A: arm bad x', 'C: CI RED']
k, n = m.xo_go_apply(15202, H, W, go)
ok('listed PR + exact head: drops only the named reason, keeps A: and C:', k == ['A: arm bad x', 'C: CI RED'] and len(n) == 1 and 'XO-GO one-off' in n[0] and 'XO GO one-off 3 Dec' in n[0])
k, n = m.xo_go_apply(15202, O, W, go); ok('same PR, another head (a push) -> nothing dropped', k == W and n == [])
k, n = m.xo_go_apply(15201, H, W, go); ok('another PR at that head -> nothing dropped', k == W and n == [])
k, n = m.xo_go_apply(99, H, ['T: x'], go); ok('a prefix under 6 chars is ignored', k == ['T: x'] and n == [])
k, n = m.xo_go_apply(15202, H, W, go + '.missing'); ok('unreadable file -> nothing dropped', k == W and n == [])
src = open(sys.argv[1]).read()
ok('applied before the CI reason is added (a CI red can never be dropped)', src.index('why, xg = xo_go_apply(p, H, why)') < src.index("if ci.strip() != 'GREEN': why.append('C: CI '"))
sys.exit(1 if bad else 0)
PY
r=$?; [ $r = 0 ] && echo "TEST-XO-GO: PASS" || echo "TEST-XO-GO: FAIL"; exit $r
