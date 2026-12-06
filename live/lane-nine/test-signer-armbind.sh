#!/bin/bash
# test-signer-armbind.sh: XO MAJOR 2 Dec. The arm result file is per PR+host, not per head; the signer may use it for head H
# only when the NEWEST arm of that PR on that host (across its run logs) is H and finished (ARM-DONE). Exit 0 = PASS.
set -u; T=$(mktemp -d); trap 'rm -rf "$T"' EXIT
python3 -I - /var/tmp/lane-nine/autosign-l9.py "$T" <<'PY'
import importlib.util, sys, os, time
spec = importlib.util.spec_from_file_location('a', sys.argv[1]); m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
T = sys.argv[2]; m.HA = T; bad = 0
def ok(n, c):
    global bad; print(('PASS ' if c else 'FAIL ') + n); bad += not c
def w(name, txt, age):
    f = os.path.join(T, name); open(f, 'w').write(txt); t = time.time() - age; os.utime(f, (t, t))
A = lambda p, h, host='worker_a': f'{p} ARM {p} head={h} base=6c66846f host=nostromo-build-{host} 07:24:24Z\n'
D = lambda p: f'{p} SUMMARY ran=5 rc0=5 nonzero=0\n{p} ARM-DONE {p} secs=400\n'
def arm(p, h): why = []; r = m.find_arm(p, h, why); return r, why
# 1) the combined log (two PRs, one file): both finished -> each head binds to its own result
w('run-14943-14961.log', A(14943, '90014349') + D(14943) + A(14961, '308e9c69') + D(14961) + 'HOST-CHAIN-DONE\n', 100)
r, why = arm(14961, '308e9c69'); ok('combined log, finished arm at this head -> result file used', r.endswith('l6-14961-res-worker_a.json') and not why)
r, why = arm(14943, '90014349'); ok('combined log, the other PR also binds', r.endswith('l6-14943-res-worker_a.json') and not why)
# 2) a NEWER arm of 14961 at a new head on the same host, still running -> the old head must NOT use the overwritten/partial file
w('run-14961.log', A(14961, 'baa39c10'), 10)
r, why = arm(14961, '308e9c69'); ok('old head after a newer arm started on the same host -> refused', r == 'BOUND-FAIL' and 'newest: baa39c10' in why[0])
r, why = arm(14961, 'baa39c10'); ok('new head whose arm is still running (no ARM-DONE) -> refused, not the old rows', r == 'BOUND-FAIL' and 'not done' in why[0])
w('run-14961.log', A(14961, 'baa39c10') + D(14961), 5)
r, why = arm(14961, 'baa39c10'); ok('new head once its arm finished -> bound', r.endswith('l6-14961-res-worker_a.json') and not why)
# 3) a newer arm on the OTHER host does not unbind this host's result
w('run-14970.log', A(14970, '025a2e88') + D(14970), 50); w('run-14970-x.log', A(14970, 'ffffffff', 'worker_b'), 5)
r, why = arm(14970, '025a2e88'); ok('a newer arm on the other host leaves this host bound', r.endswith('l6-14970-res-worker_a.json') and not why)
# 4) a later ARM-DONE of a different arm in the same log does not count for an unfinished one
w('run-15000.log', A(15000, 'aaaaaaaa') + A(15000, 'bbbbbbbb', 'worker_b') + D(15000), 5)
r, why = arm(15000, 'aaaaaaaa'); ok("another arm's ARM-DONE later in the log does not finish this one", r == 'BOUND-FAIL')
r, why = arm(15001, 'cccccccc'); ok('no log at all -> None (no arm result)', r is None and not why)
sys.exit(1 if bad else 0)
PY
rc=$?; [ $rc = 0 ] && echo TEST-SIGNER-ARMBIND PASS || echo TEST-SIGNER-ARMBIND FAIL; exit $rc
