#!/bin/bash
# test-signer-dbnotrun.sh: XO super-tick. A RED step whose log segment or RAW file shows the test DB refusing connections
# ("sorry, too many clients already" / "pool timed out while waiting for an open connection") is NOT-RUN (re-run), never red;
# a real red without those strings still refuses; a newer green re-run clears the NOT-RUN. Uses the signer's own COLLECT
# script (run locally against fixture logs) and its parser + rows_verdict. Exit 0 = PASS.
set -u; T=$(mktemp -d); trap 'rm -rf "$T"' EXIT; D=$T/review_lane/detached; mkdir -p $D $T/raw
printf 'line\n' > $T/raw/clean.out; printf 'x\nError: pool timed out while waiting for an open connection\nFATAL: sorry, too many clients already\n' > $T/raw/pool.out
printf 'x\nError: pool timed out while waiting for an open connection\n' > $T/raw/poolonly.out
B() { printf -- "---- %s stdout ----\nthread '%s' panicked at t.rs:1:1:\n%s\n\n" "$1" "$1" "$2"; }
{ echo failures:; B a 'called Result::unwrap() on an Err value: Database(PgDatabaseError { message: "sorry, too many clients already" })'; B b 'pool error: pool timed out while waiting for an open connection; FATAL: sorry, too many clients already'; echo failures:; echo "test result: FAILED. 5 passed; 2 failed"; echo "== rc=101 T:e"; echo "DETACHED-END rc=101"; } > $D/p1-bbbbbbbb-1.log
{ echo failures:; B a 'Database(PgDatabaseError { message: "sorry, too many clients already" })'; B b 'assertion `left == right` failed: level 4 vs 0'; echo failures:; echo "test result: FAILED. 5 passed; 2 failed"; echo "== rc=101 T:f"; echo "DETACHED-END rc=101"; } > $D/p2-bbbbbbbb-2.log
{ echo failures:; B a 'pool timed out while waiting for an open connection'; echo failures:; echo "test result: FAILED. 5 passed; 1 failed"; echo "== rc=101 T:g"; echo "DETACHED-END rc=101"; } > $D/p3-bbbbbbbb-3.log
{ echo failures:; B a 'error connecting to 127.0.0.12:5432: Connection refused (os error 111)'; echo failures:; echo "test result: FAILED. 5 passed; 1 failed"; echo "== rc=101 T:h"; echo "DETACHED-END rc=101"; } > $D/p4-bbbbbbbb-4.log
{ echo failures:; B a 'error connecting to 192.0.2.5:9000: Connection refused (os error 111)'; echo failures:; echo "test result: FAILED. 5 passed; 1 failed"; echo "== rc=101 T:i"; echo "DETACHED-END rc=101"; } > $D/p5-bbbbbbbb-5.log
printf "RAW=$T/raw/poolonly.out\n== rc=1 T:j\nDETACHED-END rc=1\n" > $D/p6-bbbbbbbb-6.log
{ echo "FATAL: sorry, too many clients already"; echo "error[E0063]: missing field"; echo "== rc=101 T:k"; echo "DETACHED-END rc=101"; } > $D/p7-bbbbbbbb-7.log
# review HIGH inputs (each must stay RED)
{ echo failures:; printf -- "---- pool_err_maps_503 stdout ----\nthread 'pool_err_maps_503' panicked at tests/e.rs:9:5:\nassertion \`left == right\` failed: status for 'sorry, too many clients already'\n  left: 500\n right: 503\n\n"; echo failures:; echo "test result: FAILED. 5 passed; 1 failed"; echo "== rc=101 T:h1"; echo "DETACHED-END rc=101"; } > $D/q1-cccccccc-1.log
{ echo failures:; printf -- "---- s3_put stdout ----\ndb: postgres://contact-199471@example.invalid:5432/sampleci_test\nthread 's3_put' panicked at tests/s3.rs:40:5:\ncalled Result::unwrap() on an Err value: reqwest::Error { url: \"http://127.0.0.1:9000/\", Connection refused (os error 111) }\n\n"; echo failures:; echo "test result: FAILED. 5 passed; 1 failed"; echo "== rc=101 T:h2"; echo "DETACHED-END rc=101"; } > $D/q2-cccccccc-2.log
{ echo failures:; B a 'Database(PgDatabaseError { message: "sorry, too many clients already" })'; echo failures:; echo "test result: FAILED. 5 passed; 1 failed"; echo "process didn't exit successfully: target/debug/deps/z (signal: 11, SIGSEGV: invalid memory reference)"; echo "== rc=101 T:h3"; echo "DETACHED-END rc=101"; } > $D/q3-cccccccc-3.log
{ echo failures:; B a 'Database(PgDatabaseError { message: "sorry, too many clients already" })'; echo failures:; echo "test result: FAILED. 5 passed; 1 failed"; echo "error[E0063]: missing field"; echo "error: could not compile"; echo "== rc=101 T:h4"; echo "DETACHED-END rc=101"; } > $D/q4-cccccccc-4.log
{ echo "WARN connect attempt 1: FATAL: sorry, too many clients already; retrying"; echo "--- FAIL: TestSchemaDrift"; echo "== rc=1 T:h5"; echo "DETACHED-END rc=1"; } > $D/q5-cccccccc-5.log
{ echo "WARN connect attempt 1: FATAL: sorry, too many clients already; retrying"; echo "CHECK-X: FAIL: schema drift"; echo "== rc=1 T:h6"; echo "DETACHED-END rc=1"; } > $D/q6-cccccccc-6.log
{ echo "FATAL: sorry, too many clients already"; printf '\033[1m\033[38;5;9merror[E0425]\033[0m: cannot find value\n'; echo "== rc=101 T:h7"; echo "DETACHED-END rc=101"; } > $D/q7-cccccccc-7.log
{ echo "error connecting to 127.0.0.1:5432: Connection refused (os error 111), retrying"; echo "not ok 2 - license gate denies"; echo "== rc=1 T:h8"; echo "DETACHED-END rc=1"; } > $D/q8-cccccccc-8.log
{ echo "error connecting to 127.0.0.1:54321: Connection refused (os error 111)"; echo "== rc=1 T:h9"; echo "DETACHED-END rc=1"; } > $D/q9-cccccccc-9.log
printf '== rc=0 T:helper\nFATAL: sorry, too many clients already\n== rc=101 T:a\nok\n== rc=0 T:b\nDETACHED-END rc=1\n' > $D/x-aaaaaaaa-1.log
printf "RAW=$T/raw/clean.out\nassertion failed\n== rc=101 T:c\nDETACHED-END rc=1\n" > $D/y-aaaaaaaa-2.log
printf "RAW=$T/raw/pool.out\n== rc=1 T:d\nDETACHED-END rc=1\n" > $D/z-aaaaaaaa-3.log
# XO 01:0xZ: test-lane's own "(NO DATA, the command did not run)" marker = NOT-RUN whatever the rc and whatever the PG error text
ND='[test-lane] ERROR: could not create an empty lane database sample_project_test_l10 on 127.0.0.12 for lane 10 (NO DATA, the command did not run)'
{ echo "$ND: ERROR:  could not write to file \"base/1/PG_VERSION\": No space left on device"; echo "== rc=1 T:sampleci-mcp[mcp-server-doc]"; echo "DETACHED-END rc=1"; } > $D/n1-dddddddd-1.log
{ echo "$ND: psql: error: connection to server at \"127.0.0.12\", port 5432 failed: FATAL:  the database system is not yet accepting connections"; echo "== rc=3 T:sampleci-agent[runner-doc]"; echo "DETACHED-END rc=3"; } > $D/n2-dddddddd-2.log
{ echo "$ND: ERROR:  No space left on device"; echo "--- FAIL: TestSchemaDrift"; echo "== rc=1 T:nd-plus-real"; echo "DETACHED-END rc=1"; } > $D/n3-dddddddd-3.log
printf '#!/bin/bash\n[ "$1" = worker_a ] && HOME=%s bash -s || cat >/dev/null\n' "$T" > $T/bh.sh; chmod +x $T/bh.sh
python3 -I - /var/tmp/lane-nine/autosign-l9.py "$T" <<'PY'
import importlib.util, sys, os, time
spec = importlib.util.spec_from_file_location('a', sys.argv[1]); m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
T = sys.argv[2]; m.BH = T + '/bh.sh'; bad = 0; m.HOST_STOPPED_DIR = T   # L6 2 Dec: independent of the live HOST-STOPPED-<host> files
def ok(n, c):
    global bad; print(('PASS ' if c else 'FAIL ') + n); bad += not c
L = m.collect(['aaaaaaaa'])
ok('DB-refused red step (log text) -> NOT-RUN', L['x-aaaaaaaa-1.log']['notrun'] == ['T:a'] and ('T:b', 0) in L['x-aaaaaaaa-1.log']['steps'])
P = m.collect(['bbbbbbbb']); nr = lambda f: P[f]['notrun']
ok('XO: every failing test refused by the slot DB (too many clients) -> NOT-RUN', nr('p1-bbbbbbbb-1.log') == ['T:e'])
ok('XO: DB refusal in one test + a real assert in another -> RED, not NOT-RUN', nr('p2-bbbbbbbb-2.log') == [] and ('T:f', 101) in P['p2-bbbbbbbb-2.log']['steps'])
ok('XO: a bare pool timed out (no refusal in the block) -> RED', nr('p3-bbbbbbbb-3.log') == [] and ('T:g', 101) in P['p3-bbbbbbbb-3.log']['steps'])
ok('XO: connection refused to the slot PG address -> NOT-RUN', nr('p4-bbbbbbbb-4.log') == ['T:h'])
ok('XO: connection refused to some other address -> RED', nr('p5-bbbbbbbb-5.log') == [] and ('T:i', 101) in P['p5-bbbbbbbb-5.log']['steps'])
ok('XO: a RAW with only pool timed out -> RED', nr('p6-bbbbbbbb-6.log') == [])
ok('XO: a DB refusal next to a compile error (no test block) -> RED', nr('p7-bbbbbbbb-7.log') == [])
N = m.collect(['dddddddd']); nn = lambda f: N[f]['notrun']
ok('XO NO-DATA: test-lane NO DATA (No space left on device), rc 1 -> NOT-RUN', nn('n1-dddddddd-1.log') == ['T:sampleci-mcp[mcp-server-doc]'])
ok('XO NO-DATA: test-lane NO DATA (not yet accepting connections), rc 3 -> NOT-RUN', nn('n2-dddddddd-2.log') == ['T:sampleci-agent[runner-doc]'])
ok('XO NO-DATA: the marker plus a real --- FAIL in the same step -> RED, not NOT-RUN', nn('n3-dddddddd-3.log') == [] and ('T:nd-plus-real', 1) in N['n3-dddddddd-3.log']['steps'])
Q = m.collect(['cccccccc'])
for f, n in (('q1-cccccccc-1.log', 'assert ON the refusal text (500 vs 503)'), ('q2-cccccccc-2.log', 'slot address and connection refused on different lines (S3 refused)'),
             ('q3-cccccccc-3.log', 'refused block + another binary killed by SIGSEGV'), ('q4-cccccccc-4.log', 'refused block + a compile error'),
             ('q5-cccccccc-5.log', 'no block: refusal WARN + --- FAIL'), ('q6-cccccccc-6.log', 'no block: refusal WARN + CHECK FAIL:'),
             ('q7-cccccccc-7.log', 'no block: refusal + coloured error[E0425]'), ('q8-cccccccc-8.log', 'no block: slot refusal + not ok N'),
             ('q9-cccccccc-9.log', 'port 54321 is not the slot PG')):
    ok('review HIGH: ' + n + ' -> RED', Q[f]['notrun'] == [] and any(rc != 0 for _, rc in Q[f]['steps']))
ok('DB-refused red step (RAW file) -> NOT-RUN', L['z-aaaaaaaa-3.log']['notrun'] == ['T:d'])
ok('real red without the strings stays red', L['y-aaaaaaaa-2.log']['steps'] == [('T:c', 101)] and not L['y-aaaaaaaa-2.log']['notrun'])
ok('green step before the DB line keeps its rc', ('T:helper', 0) in L['x-aaaaaaaa-1.log']['steps'])
why, _ = m.rows_verdict(L)
ok('NOT-RUN reasons say re-run', any('T:a NOT-RUN' in w for w in why) and any('T:d NOT-RUN' in w for w in why))
ok('the real red still refuses', any('T:c newest rc=101' in w for w in why))
ok('the DB-refused job (ended rc 1) still needs its row re-run', any('x-aaaaaaaa-1.log ended' in w for w in why))
time.sleep(1.1)
open(T + '/review_lane/detached/x2-aaaaaaaa-4.log', 'w').write('== rc=0 T:helper\n== rc=0 T:a\n== rc=0 T:b\n== rc=0 T:d\nDETACHED-END rc=0\ntest result: ok. 5 passed; 0 failed\n')
open(T + '/review_lane/detached/z-aaaaaaaa-6.log', 'w').write('== rc=0 T:d\nDETACHED-END rc=0\ntest result: ok. 1 passed; 0 failed\n')   # the re-launch of row z (same stem)
why, _ = m.rows_verdict(m.collect(['aaaaaaaa']))
ok('a newer green re-run of the row clears the NOT-RUN', not any('NOT-RUN' in w for w in why) and not any('x-aaaaaaaa-1.log ended' in w for w in why))
ok('...but the real red still refuses', any('T:c newest rc=101' in w for w in why))
open(T + '/bh.sh', 'w').write('#!/bin/bash\n[ "$1" = worker_a ] && { HOME=%s bash -s; exit 0; }; cat >/dev/null; exit 255\n' % T)
m.COLLECT_FAIL.clear(); m.collect(['aaaaaaaa'])
ok('an unreadable host is recorded (every head then refuses)', m.COLLECT_FAIL == ['worker_b rc=255'])   # L6 2 Dec: worker_c terminated, never contacted (Captain 21:36 AEDT)
L = {'k-aaaaaaaa-5.log': dict(host='worker_a', mtime=1, start=1, end='DETACHED-END NOTRUN-ENOSPC', steps=[('T:z', 0)], passed=0, notrun=['T:y'])}
why, _ = m.rows_verdict(L)
ok('an ENOSPC job: its NOT-RUN labels are dropped and the job is NOT-RUN', any('no step and no green twin' in w for w in why))
sys.exit(1 if bad else 0)
PY
r=$?; [ $r = 0 ] && echo TEST-SIGNER-DBNOTRUN PASS || echo TEST-SIGNER-DBNOTRUN FAIL; exit $r
