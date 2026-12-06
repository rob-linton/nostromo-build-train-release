#!/bin/bash
# test-etx-pair.sh: the XO 3 Dec ETXTBSY-PAIRED interim in autosign-l9.py. A red sampleci-ctl parallel step pairs with a serial
# green at the same head ONLY when every failing test fails with "Text file busy (os error 26)", the serial `--test-threads=1`
# sampleci-ctl step is rc 0 with 0 failed and a count >= the parallel run's, and the pairing is named ("ETXTBSY-PAIRED:").
# Built on L8's REAL rows (rr/fixtures/etx-par.log = l8ctlpar-399f0f1d-3u, etx-serial.log = l8ctlserial-8a0db55f-q), read
# through collect(). Off when the switch file is absent or the fix PR has merged. SIGNER= overrides (mutant runs). 0 = PASS.
set -u; T=$(mktemp -d); trap 'rm -rf "$T"' EXIT; FX=/var/tmp/example-lane/rr/fixtures
cp "${SIGNER:-/var/tmp/lane-nine/autosign-l9.py}" $T/sig.py; D=$T/home/demo/detached; mkdir -p $D
P=$FX/etx-par.log; S=$FX/etx-serial.log
put() { cp "$2" $D/l8ctlpar-$1-3u.log; [ -n "${3:-}" ] && cp "$3" $D/l8ctlserial-$1-q.log; true; }
put eeee0001 $P $S                                                       # 1 real pair
put eeee0002 $P                                                          # 2 no serial row
sed 's/Text file busy (os error 26)/Permission denied (os error 13)/' $P > $T/p3; put eeee0003 $T/p3 $S   # 3 other failure text
awk '{print} /^failures:$/ && !d {d=1; print ""; print "---- other::asserts stdout ----"; print "thread x panicked at src/x.rs:1:1:"; print "assertion `left == right` failed"; print "  left: 1"; print " right: 2"}' $P \
  | sed 's/1 failed;/2 failed;/' > $T/p4; put eeee0004 $T/p4 $S               # 4 an extra assert failure
sed 's/ok\. 1106 passed/ok. 1000 passed/' $S > $T/s5; put eeee0005 $P $T/s5    # 5 serial count below the parallel's
sed 's/^== rc=0 /== rc=101 /' $S > $T/s6; put eeee0006 $P $T/s6               # 6 serial red
sed 's/ -- --test-threads=1//' $S > $T/s7; put eeee0007 $P $T/s7              # 7 serial not --test-threads=1
sed 's#tools/sampleci-ctl/Cargo.toml#tools/other/Cargo.toml#g' $P > $T/p8; put eeee0008 $T/p8 $S   # 8 not a sampleci-ctl step
touch $T/ON
HOME=$T/home ON=$T/ON python3 -I - $T/sig.py <<'PY'
import importlib.util, sys, os, subprocess
spec = importlib.util.spec_from_file_location('a', sys.argv[1]); m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
bad = 0
def ok(n, c):
    global bad; print(('PASS ' if c else 'FAIL ') + n); bad += not c
GH = {'state': 'OPEN'}
def sh(cmd, inp=None, t=200):
    if inp is not None: r = subprocess.run(['bash', '-s'], input=inp, capture_output=True, text=True); return r.returncode, r.stdout
    if cmd[:3] == ['gh', 'pr', 'view']: return 0, GH['state'] + '\n'
    r = subprocess.run(cmd, capture_output=True, text=True); return r.returncode, r.stdout
m.sh = sh; m.ETX_PAIR_FILE = os.environ['ON']
H = ['eeee000%d' % i for i in range(1, 9)]
L = m.collect(H)
LAB = 'T:ctl-tests-par'
def rv(h):
    m._ETX_ON.clear()
    logs = {f: v for f, v in L.items() if f'-{h}-' in f}
    rw, _ = m.rows_verdict(logs); return rw, [x for x in m.LAST_IGN if x.startswith('ETXTBSY-PAIRED')]
def red(rw): return any(r.startswith(f'R: {LAB} newest rc=') for r in rw)
tp = next(v for f, v in L.items() if 'l8ctlpar-eeee0001' in f).get('tt', {}).get(LAB, {})
ts = next(v for f, v in L.items() if 'l8ctlserial-eeee0001' in f).get('tt', {}).get('T:ctl-tests-serial', {})
ok(f'collector: real parallel row = ETXTBSY-only sampleci-ctl, 1 failed, distinct count 1123 ({tp})', tp == dict(tot=1123, failed=1, etx=1, ctl=1, ser=0))
ok(f'collector: real serial row = sampleci-ctl --test-threads=1, 0 failed, count 1125 ({ts})', ts == dict(tot=1125, failed=0, etx=0, ctl=1, ser=1))
rw, pa = rv('eeee0001')
ok('case 1: real pair -> no R: reason for the parallel red, ETXTBSY-PAIRED line names both rows and counts', not red(rw) and len(pa) == 1 and 'l8ctlserial-eeee0001-q.log' in pa[0] and '1 failing test(s) of 1123' in pa[0] and 'ran 1125 tests, 0 failed' in pa[0])
for h, what in [('eeee0002', 'no serial row'), ('eeee0003', 'another failure text (os error 13)'), ('eeee0004', 'an extra assert failure beside the ETXTBSY one'),
                ('eeee0005', 'serial count 1019 < parallel 1123'), ('eeee0006', 'serial row red'), ('eeee0007', 'serial run not --test-threads=1'), ('eeee0008', 'not a sampleci-ctl step')]:
    rw, pa = rv(h)
    ok(f'refuses: {what} -> R: {LAB} red, no pairing', red(rw) and not pa)
os.remove(os.environ['ON']); rw, pa = rv('eeee0001')
ok('interim off (switch file absent) -> the real pair is a red again', red(rw) and not pa)
open(os.environ['ON'], 'w').close(); m.ETX_FIX_PR = 99999; GH['state'] = 'OPEN'; rw, pa = rv('eeee0001')
ok('fix PR open -> interim still on', not red(rw) and pa)
GH['state'] = 'MERGED'; rw, pa = rv('eeee0001')
ok('fix PR MERGED -> interim ends at once (red again)', red(rw) and not pa)
sys.exit(1 if bad else 0)
PY
r=$?; [ $r = 0 ] && echo "TEST-ETX-PAIR: PASS" || echo "TEST-ETX-PAIR: FAIL"; exit $r
