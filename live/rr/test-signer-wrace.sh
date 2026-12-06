#!/bin/bash
# test-signer-wrace.sh (L9 3 Dec, #85018): a round never withdraws a head whose receipt is newer than its own collect; an older
# receipt (or none) is withdrawn as before; the kept head is never skip-cached. SIGNER= overrides. Exit 0 = PASS.
set -u; SIGNER=${SIGNER:-/var/tmp/lane-nine/autosign-l9.py}
python3 -I - "$SIGNER" <<'PY'
import importlib.util, sys, os, time, tempfile
spec = importlib.util.spec_from_file_location('a', sys.argv[1]); m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
bad = 0
def ok(n, c):
    global bad; print(('PASS ' if c else 'FAIL ') + n); bad += not c
f = getattr(m, 'fresh_sign', None)
if f is None: print('FAIL signer has no fresh_sign'); sys.exit(1)
T = tempfile.mkdtemp(); m.OK = T; H = 'c' * 40; t0 = time.time()
ok('no receipt -> not fresh (withdraw as before)', not f(H, t0))
open(os.path.join(T, H), 'w').write('#1 x AUTOSIGN-L9\n'); os.utime(os.path.join(T, H), (t0 - 60, t0 - 60))
ok('receipt older than the collect -> not fresh (withdraw)', not f(H, t0))
os.utime(os.path.join(T, H), (t0 + 30, t0 + 30))
ok('receipt written after the collect -> fresh (no withdraw this round)', f(H, t0))
src = open(sys.argv[1]).read()
ok('collect time taken just before collect()', "T_COLLECT = time.time()" in src and src.index("T_COLLECT = time.time()") < src.index("logs_all = collect("))
ok('withdraw branch checks fresh_sign first', src.index("fresh_sign(H, T_COLLECT)") < src.index("withdraw(RR + '/' + qf, p, H):"))
ok('a kept fresh head is never skip-cached', "res_w.startswith('NOT WITHDRAWN'): CACHE.pop" in src)
ok('--recheck (the merge-time check) does not use fresh_sign', 'fresh_sign' not in src[src.index('        if recheck:\n            hd = held'):src.index("qf = queue_file")])
sys.exit(1 if bad else 0)
PY
r=$?; [ $r = 0 ] && echo "TEST-SIGNER-WRACE: PASS" || echo "TEST-SIGNER-WRACE: FAIL"; exit $r
