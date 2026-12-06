#!/bin/bash
# test-signer-skip.sh (XO 3 Dec item 3): the signer's round-speed skip. Unchanged refused PRs are skipped; any change to the
# head, CI rollup, an arm file, a row at the head, a ruling file, age > SKIP_MAXAGE, a D: or transient reason, or no cache
# re-grades; old (>7 d) PRs with rr/HOLD-<PR>.txt are skipped, young ones are not. SIGNER= overrides (mutant runs). Exit 0 = PASS.
set -u; SIGNER=${SIGNER:-/var/tmp/lane-nine/autosign-l9.py}
python3 -I - "$SIGNER" <<'PY'
import importlib.util, sys, os, time, tempfile, json
spec = importlib.util.spec_from_file_location('a', sys.argv[1]); m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
bad = 0
def ok(n, c):
    global bad; print(('PASS ' if c else 'FAIL ') + n); bad += not c
for fn in ('skip_sig', 'skip_check', 'skip_cache_update'):
    if not hasattr(m, fn): print('FAIL signer has no ' + fn); sys.exit(1)
T = tempfile.mkdtemp(); m.HA = T + '/ha'; m.RR = T + '/rr'; os.makedirs(m.HA); os.makedirs(m.RR)
m.XO_GO_FILE = T + '/xogo'; m.ETX_PAIR_FILE = T + '/etx'
P = '99001'; H = 'a' * 40; now = time.time()
open(f'{m.HA}/run-{P}-par.log', 'w').write(f'{P} ARM {P} head=aaaaaaaa\n{P} ARM-DONE {P} secs=1\n')
open(f'{m.HA}/l6-{P}-res-worker_a-par.json', 'w').write('[]')
M = dict(state='OPEN', isDraft=False, baseRefName='main', title='x', createdAt=time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime(now - 86400)),
         statusCheckRollup=[dict(name='Rustfmt', status='COMPLETED', conclusion='SUCCESS')])
L = {'/x/gated99001-aaaaaaaa-h.log': dict(mtime=100, end='DETACHED-END rc=1')}
why = ['G: gated row sampleci-mcp has no rc-0 step at this head (red rc=1)']
s0 = m.skip_sig(P, M, H, L); C = {}; m.skip_cache_update(C, P, s0, why, now)
r = m.skip_check(P, M, s0, C, now + 60)
ok('unchanged refused PR inside 30 min -> skipped UNCHANGED', bool(r) and r[0] == 'UNCHANGED')
ok('skipped PR still prints its G: reason (launch-missing reads it)', bool(r) and any(w.startswith('   ') is False and w.startswith('G: gated row') for w in r[1]))
ok('no cache entry -> graded', m.skip_check(P, M, s0, {}, now) is None)
ok('new head -> graded', m.skip_check(P, M, m.skip_sig(P, M, 'b' * 40, L), C, now + 60) is None)
M2 = dict(M, statusCheckRollup=[dict(name='Rustfmt', status='IN_PROGRESS', conclusion='')])
ok('CI rollup changed -> graded', m.skip_check(P, M2, m.skip_sig(P, M2, H, L), C, now + 60) is None)
ok('draft flipped -> graded', m.skip_check(P, dict(M, isDraft=True), m.skip_sig(P, dict(M, isDraft=True), H, L), C, now + 60) is None)
L2 = dict(L); L2['/x/cover99001-aaaaaaaa-e.log'] = dict(mtime=200, end='')
ok('new row at the head -> graded', m.skip_check(P, M, m.skip_sig(P, M, H, L2), C, now + 60) is None)
L3 = {'/x/gated99001-aaaaaaaa-h.log': dict(mtime=150, end='DETACHED-END rc=0')}
ok('row finished / grew -> graded', m.skip_check(P, M, m.skip_sig(P, M, H, L3), C, now + 60) is None)
time.sleep(0.01); open(f'{m.HA}/l6-{P}-res-worker_a-par.json', 'w').write('[ ]')
ok('arm result rewritten -> graded', m.skip_check(P, M, m.skip_sig(P, M, H, L), C, now + 60) is None)
s1 = m.skip_sig(P, M, H, L); C = {}; m.skip_cache_update(C, P, s1, why, now)
open(f'{m.HA}/run-{P}-par.log', 'a').write(f'{P} ARM {P} head=aaaaaaaa\n')
ok('new arm line in the run log -> graded', m.skip_check(P, M, m.skip_sig(P, M, H, L), C, now + 60) is None)
s2 = m.skip_sig(P, M, H, L); C = {}; m.skip_cache_update(C, P, s2, why, now)
open(m.RR + '/void-rows.txt', 'w').write('gated99001-aaaaaaaa-h void\n')
ok('void-rows.txt changed -> graded', m.skip_check(P, M, m.skip_sig(P, M, H, L), C, now + 60) is None)
s3 = m.skip_sig(P, M, H, L); C = {}; m.skip_cache_update(C, P, s3, why, now)
open(m.XO_GO_FILE, 'w').write(f'{P} {H} G: gated # x\n')
ok('XO one-off GO file changed -> graded', m.skip_check(P, M, m.skip_sig(P, M, H, L), C, now + 60) is None)
s4 = m.skip_sig(P, M, H, L); C = {}; m.skip_cache_update(C, P, s4, why, now)
ok('same sig after 31 min -> graded (bounded staleness)', m.skip_check(P, M, s4, C, now + 1860) is None)
ok('same sig at 29 min -> still skipped', bool(m.skip_check(P, M, s4, C, now + 1740)))
C = {}; m.skip_cache_update(C, P, s4, ['D: not TREE-EQ and no union PASS on merge tree x (NONE)'], now)
ok('D: (docs/union, base-tip) refusal -> never skipped', m.skip_check(P, M, s4, C, now + 60) is None)
C = {}; m.skip_cache_update(C, P, s4, ['R: cannot read the job logs from worker_a rc=2: refuse'], now)
ok('transient refusal -> not cached, graded', P not in C and m.skip_check(P, M, s4, C, now + 60) is None)
C = {}; m.skip_cache_update(C, P, s4, why, now); m.skip_cache_update(C, P, s4, [], now + 10)
ok('a SIGN clears the cache entry', P not in C)
MO = dict(M, createdAt=time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime(now - 8 * 86400)))
ok('opened 8 days ago, no HOLD file -> graded', m.skip_check(P, MO, s4, {}, now) is None)
open(f'{m.RR}/HOLD-{P}.txt', 'w').write('held\n')
r = m.skip_check(P, MO, s4, {}, now)
ok('opened 8 days ago + rr/HOLD-<PR>.txt -> skipped HOLD-OLD', bool(r) and r[0] == 'HOLD-OLD')
ok('opened 1 day ago + HOLD file -> graded', m.skip_check(P, M, s4, {}, now) is None)
open(f'{m.RR}/HOLD-{P}.txt.released', 'w').write('x'); os.remove(f'{m.RR}/HOLD-{P}.txt')
ok('released HOLD (renamed) -> graded', m.skip_check(P, MO, s4, {}, now) is None)
src = open(sys.argv[1]).read()
ok('skip only in --sign --queue timer mode, never --recheck or back-test', "SKIPMODE = sign and queue and not recheck and not AT" in src)
ok('skip never on a round whose host collect failed', "not COLLECT_FAIL and p in BATCH" in src)
ok('AUTOSIGN_NOSKIP=1 disables it', "AUTOSIGN_NOSKIP" in src)
sys.exit(1 if bad else 0)
PY
r=$?; [ $r = 0 ] && echo "TEST-SIGNER-SKIP: PASS" || echo "TEST-SIGNER-SKIP: FAIL"; exit $r
