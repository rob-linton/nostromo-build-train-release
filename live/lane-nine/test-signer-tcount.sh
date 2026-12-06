#!/bin/bash
# test-signer-tcount.sh: XO 08:50 audit + ruling. (1) @@T counts pytest / Playwright / N/N passed / checks=N failed=0, and NOTHING
# for 0 passed, a bare PASS, a Playwright run with failed/flaky/interrupted, or a FAIL/NO-DATA/SKIP/UNHEALTHY line.
# (2) find_arm finds a finished arm logged as run-<p>-par-<x>.log or arm_worker/l6-arm-<p>-*.out.
set -u; S=${SIGNER:-/var/tmp/lane-nine/autosign-l9.py}; T=$(mktemp -d); trap 'rm -rf "$T"' EXIT
cp "$S" $T/signer.py; mkdir -p $T/home/demo/detached $T/ha
D=$T/home/demo/detached
w() { printf '%b' "$2" > "$D/$1-aaaaaaaa-a.log"; }
w pytest   '== rc=0 T:x\n============ 14 passed in 10.65s ============\nDETACHED-END rc=0\n'
w pytestf  '== rc=0 T:x\n===== 1 failed, 13 passed in 10.65s =====\nDETACHED-END rc=0\n'
w pw       '== rc=0 T:x\n  98 passed (8.3m)\nDETACHED-END rc=0\n'
w pwflaky  '== rc=0 T:x\n  2 flaky\n  98 passed (8.3m)\nDETACHED-END rc=0\n'
w arms     '== rc=0 T:x\n10/10 arms passed\nDETACHED-END rc=0\n'
w armsp    '== rc=0 T:x\n9/10 arms passed\nDETACHED-END rc=0\n'
w checks   '== rc=0 T:x\nmonitoring-reload-confirm: PASS checks=24 failed=0\nDETACHED-END rc=0\n'
w bare     '== rc=0 T:x\ncheck-sampleci-embed-tests: PASS (floor 12 binaries)\nDETACHED-END rc=0\n'
w zero     '== rc=0 T:x\n=== 0 passed in 0.01s ===\nDETACHED-END rc=0\n'
w nodata   '== rc=0 T:x\nNO-DATA: checks=5 failed=0\nDETACHED-END rc=0\n'
w pw97a    '== rc=0 T:x\n  1 failed\n  97 passed (8.1m)\nDETACHED-END rc=0\n'
w pw97b    '== rc=0 T:x\n  97 passed, 1 failed (8.1m)\nDETACHED-END rc=0\n'
w pw0      '== rc=0 T:x\n  0 passed (1.0s)\nDETACHED-END rc=0\n'
w cargo    '== rc=0 T:x\ntest result: ok. 7 passed; 0 failed; 0 ignored\nDETACHED-END rc=0\n'
python3 - "$T" <<'PY'
import sys, os, json, subprocess, importlib.util
T = sys.argv[1]; sp = importlib.util.spec_from_file_location('signer', T + '/signer.py'); m = importlib.util.module_from_spec(sp); sp.loader.exec_module(m)
out = subprocess.run(['bash', '-c', m.COLLECT % 'aaaaaaaa'], capture_output=True, text=True, env=dict(os.environ, HOME=T + '/home')).stdout
got = {l.split()[1].split('-')[0]: int(l.split()[2]) for l in out.splitlines() if l.startswith('@@T ')}
want = dict(pytest=14, pytestf=0, pw=98, pwflaky=0, arms=10, armsp=0, checks=24, bare=0, zero=0, nodata=0, cargo=7, pw97a=0, pw97b=0, pw0=0)
bad = 0
for k, v in want.items():
    ok = got.get(k) == v; bad += not ok; print(('PASS' if ok else 'FAIL'), f'@@T {k}: got {got.get(k)} want {v}')
# find_arm on the newly scanned names
HA = T + '/ha'; m.HA = HA
for p, name, h in (('15064', 'run-15064-par-b.log', 'f3df48fe'), ('15160', 'l6-arm-15160-0ac0a8a6.out', '0ac0a8a6'), ('14211', 'run-14211-par-i1.log', 'b4c56d81')):
    open(f'{HA}/{name}', 'w').write(f'{p} ARM {p} head={h} base=x host=worker-1 15:00:00Z\n{p} ARM-DONE {p} secs=1\n')
    open(f'{HA}/l6-{p}-res-worker_a-par.json', 'w').write('{}')
    why = []; r = m.find_arm(p, h, why); ok = r == f'{HA}/l6-{p}-res-worker_a-par.json'; bad += not ok
    print(('PASS' if ok else 'FAIL'), f'find_arm {name}: {r} {why}')
open(f'{HA}/run-15999-par-b.log', 'w').write('15999 ARM 15999 head=11111111 base=x host=worker-1 1Z\n')
why = []; r = m.find_arm('15999', '11111111', why); ok = r == 'BOUND-FAIL'; bad += not ok
print(('PASS' if ok else 'FAIL'), f'find_arm unfinished par-b arm is not bound: {r}')
# L6 #85179: a VOID worker_a arm (result moved aside *.void-*) then a clean worker_b arm at the same head -> worker_b wins
open(f'{HA}/run-15179-par.log', 'w').write('15179 ARM 15179 head=8fb1f2ba base=x host=worker-1 20:55:00Z\n15179 ARM-DONE 15179 secs=1\n15179 ARM 15179 head=8fb1f2ba base=x host=worker-2 21:12:00Z\n15179 ARM-DONE 15179 secs=1\n')
open(f'{HA}/l6-15179-res-worker_a-par.json.void-shm-2104Z', 'w').write('{}'); open(f'{HA}/l6-15179-res-worker_b-par.json', 'w').write('{}')
why = []; r = m.find_arm('15179', '8fb1f2ba', why); ok = r == f'{HA}/l6-15179-res-worker_b-par.json'; bad += not ok
print(('PASS' if ok else 'FAIL'), f'find_arm: void worker_a result does not mask the clean worker_b arm: {r}')
os.rename(f'{HA}/l6-15179-res-worker_b-par.json', f'{HA}/l6-15179-res-worker_b-par.json.void-x')
why = []; r = m.find_arm('15179', '8fb1f2ba', why); ok = r is not None and r.endswith('-par.json') and '.void' not in r and not os.path.exists(r); bad += not ok
print(('PASS' if ok else 'FAIL'), f'find_arm: no complete result anywhere -> a bound path that does not exist (NOT-RUN), never a .void file: {r}')
print('TEST-SIGNER-TCOUNT', 'PASS' if not bad else 'FAIL'); sys.exit(1 if bad else 0)
PY
