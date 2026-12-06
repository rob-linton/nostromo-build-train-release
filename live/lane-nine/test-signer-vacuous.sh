#!/bin/bash
# test-signer-vacuous.sh: XO 2 Dec (L5 #85020). A GREEN step that NAMES what it tests (--test X, a nextest binary()/test()
# filter, a test-name filter) and ran 0 tests is refused "V: ... row vacuous, fix the feature or filter"; a named step that ran
# >= 1 test passes; a step that names nothing (whole crate, clippy, doc) is untouched; the rule is OFF without its switch.
# Part 1 runs the real COLLECT script (gawk, as on the hosts) over fixture logs; part 2 drives rows_verdict.
set -u; T=$(mktemp -d); trap 'rm -rf "$T"' EXIT; mkdir -p $T/rr/launch $T/home/demo/detached
D=$T/home/demo/detached
# --- fixture logs (the shapes the slot q filter keeps: Running / test result / Summary / == rc lines) ---
cat > $D/l5pb1-aaaaaaaa-3.log <<'EOF'
REMOTE-RUN START host=worker-2 sha=aaaaaaaa
     Running tests/memory_tool.rs (/t/debug/deps/memory_tool-d9)
running 0 tests
test result: ok. 0 passed; 0 failed; 0 ignored; 0 measured; 0 filtered out; finished in 0.00s
== rc=0 T:memory-tool
     Running tests/memory_tool.rs (/t/debug/deps/memory_tool-d9)
running 3 tests
test a ... ok
test result: ok. 3 passed; 0 failed; 0 ignored; 0 measured; 0 filtered out; finished in 0.10s
== rc=0 T:memory-tool-on
     Running tests/a.rs (/t/debug/deps/a-1)
test result: ok. 0 passed; 0 failed; 2 ignored; 0 measured; 0 filtered out; finished in 0.00s
     Running unittests src/lib.rs (/t/debug/deps/x-2)
test result: ok. 5 passed; 0 failed; 0 ignored; 0 measured; 0 filtered out; finished in 0.00s
== rc=0 T:mixed
     Summary [  25.136s] 0 tests run: 0 passed, 4 skipped
== rc=0 T:nx-named
     Summary [  25.136s] 285 tests run: 285 passed, 4 skipped
== rc=0 T:nx-named-ok
running 0 tests
test result: ok. 0 passed; 0 failed; 0 ignored; 0 measured; 0 filtered out; finished in 0.00s
== rc=0 T:whole
PROBE red-proof i=1 rc=0 test result: ok. 1 passed
-- tail
== rc=0 T:echoed
test result: FAILED. 0 passed; 1 failed; 0 ignored; 0 measured; 31 filtered out; finished in 1.04s
RED-SHOWN
== rc=0 T:redonce
test result: FAILED. 0 passed; 1 failed; 0 ignored; 0 measured; 31 filtered out; finished in 1.04s
== rc=0 T:redonce-noshown
running 0 tests
test result: ok. 0 passed; 0 failed; 0 ignored; 0 measured; 0 filtered out; finished in 0.00s
RED-SHOWN
== rc=0 T:redonce-nofail
test result: FAILED. 0 passed; 1 failed; 0 ignored; 0 measured; 31 filtered out; finished in 1.04s
echo not RED-SHOWN
== rc=0 T:redonce-inexact
DETACHED-END rc=0 utc=2026-12-01T19:00:00Z
EOF
cat > $T/rr/queue-X-fix.sh <<'EOF'
q l5pb1-x-3 $H \
  "T:memory-tool|cargo test --locked -p sampleci-mcp --test memory_tool --no-fail-fast" \
  "T:memory-tool-on|cargo test --locked -p sampleci-mcp --features mcp-server --test memory_tool --no-fail-fast" \
  "T:mixed|cargo test --locked -p x --test a --no-fail-fast && cargo test --locked -p x --lib" \
  "T:nx-named|../scripts/nextest-lanes.sh --slots 12 -- --locked -p x -E 'test(foo)'" \
  "T:nx-named-ok|../scripts/nextest-lanes.sh --slots 12 -- --locked -p x -E 'test(foo)'" \
  "T:whole|cargo test --locked -p x --no-fail-fast" \
  "T:clippy|cargo clippy --locked -p x --all-targets -- -D warnings" \
  "T:filt|cargo test -p x -- some_name" \
  "T:flags|cargo test -p x -- --test-threads=1 --nocapture" \
  "T:pkg|cargo nextest run -p x -E 'package(x)'" \
  "T:pos|cargo test --locked -p x some_name --no-fail-fast" \
  "T:warm|cargo test --locked -p x --test pr8 --no-run" \
  "T:d17|cargo test --locked -p x --test pr8 -- d17_name" \
  "T:onlynorun|cargo test --locked -p x --features y --test memory_tool --no-run 2>&1 | tail -n 3" \
  "T:two-a|cargo fmt --check -p x && echo FMT-OK" "T:two-b|cargo test -p x --test \$RT --no-fail-fast" \\
  "T:redonce|cargo test --locked -p x --test c7 -- --exact a_name" \
  "T:redonce-noshown|cargo test --locked -p x --test c7 -- --exact a_name" \
  "T:redonce-nofail|cargo test --locked -p x --test c7 -- --exact a_name" \
  "T:redonce-inexact|cargo test --locked -p x --test c7 -- --exact a_name" \
  "T:echoed|for i in 1; do X=1 cargo test \$F --test t -- --exact a_name >/tmp/o 2>&1; echo \"PROBE red-proof i=\$i rc=\$? \$(grep -oE 'test result: [a-z]+. [0-9]+ passed' /tmp/o)\"; done"
EOF
echo "{\"tag\": \"l5pb1-aaaaaaaa-3\", \"script\": \"$T/rr/queue-X-fix.sh\"}" > $T/rr/launch/l5pb1-aaaaaaaa-3.json
printf '# crate\tlabel\tcommand\nst\tst[az]\tcargo test --locked -p st --features az --test azure_integration --no-fail-fast\nw\tw[f]\t$TL cargo test --locked -p w --features f --no-fail-fast\n' > $T/rr/gated-rows.tsv
python3 -I - "${SIGNER:-/var/tmp/lane-nine/autosign-l9.py}" "$T" <<'PY'
import importlib.util, sys, os, subprocess
spec = importlib.util.spec_from_file_location('a', sys.argv[1]); m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
T = sys.argv[2]; m.RR = T + '/rr'; bad = 0
def ok(n, c):
    global bad; print(('PASS ' if c else 'FAIL ') + n); bad += not c
# part 1: the real COLLECT text, run locally with HOME=$T/home (worker_b reads nothing: HOME has no such logs twice)
def lsh(cmd, inp=None, t=200):
    if cmd[1] != 'worker_a': return 0, ''
    r = subprocess.run(['bash', '-s'], input=inp, capture_output=True, text=True, env=dict(os.environ, HOME=T + '/home')); return r.returncode, r.stdout
m.sh = lsh
logs = m.collect(['aaaaaaaa']); tc = logs['l5pb1-aaaaaaaa-3.log'].get('tc', {})
ok('collect: a 0-test named step counts tot=0', tc.get('T:memory-tool', {}).get('tot') == 0)
ok('collect: the same step with the feature counts tot>0', tc.get('T:memory-tool-on', {}).get('tot', 0) > 0)
ok('collect: per-file keys (tests/a.rs=0, unittests_src/lib.rs=5)', tc.get('T:mixed', {}).get('keys') == {'tests/a.rs': 0, 'unittests_src/lib.rs': 5})
ok('collect @@T: the job test count includes nextest Summary passes (285), not only cargo/flutter lines', logs['l5pb1-aaaaaaaa-3.log']['passed'] >= 285)
ok('collect: nextest Summary 0 passed -> tot 0; 285 passed -> nx 285', tc.get('T:nx-named', {}).get('tot') == 0 and tc.get('T:nx-named-ok', {}).get('nx') == 285)
os.environ['L9_VACUOUS'] = '1'
def V(steps, tcs, f='l5pb1-aaaaaaaa-3.log'):
    d = {f: dict(host='worker_a', mtime=1, start=1, end='DETACHED-END rc=0', steps=steps, passed=9, notrun=[], tc=tcs)}
    why, _ = m.rows_verdict(d); return [w for w in why if w.startswith('V:')]
v = V(logs['l5pb1-aaaaaaaa-3.log']['steps'], tc)
ok('DENY: --test memory_tool green with 0 tests is refused V (vacuous)', any('T:memory-tool in' in w and 'row vacuous, fix the feature or filter' in w for w in v))
ok('ALLOW: the same named step that ran 3 tests passes', not any('T:memory-tool-on ' in w for w in v))
ok('DENY: mixed step, its named file ran 0 (2 ignored) while the lib ran 5 -> refused', any('T:mixed ' in w for w in v))
ok('DENY: nextest -E test(...) with 0 run is refused', any('T:nx-named ' in w for w in v))
ok('ALLOW: nextest -E test(...) with 285 run passes', not any('T:nx-named-ok ' in w for w in v))
ok('UNTOUCHED: a whole-crate cargo test with 0 tests is not refused', not any('T:whole ' in w for w in v))
ok('ALLOW: a named step whose output goes to a file and that echoes its own "test result: ok. 1 passed" (#85168 red-proof-optin)', not any('T:echoed ' in w for w in v) and tc.get('T:echoed', {}).get('tot') == 1)
ok('collect: a red-once step (FAILED 0 passed; 1 failed + exact RED-SHOWN) counts rs=1', tc.get('T:redonce', {}).get('rs') == 1)
ok('ALLOW: a green red-once step showing its intended red (RED-SHOWN, 0 passed; 1 failed) is not vacuous (XO 2 Dec, #85425)', not any('T:redonce in' in w for w in v))
ok('DENY: the same FAILED 0 passed; 1 failed without a RED-SHOWN line is still vacuous', any('T:redonce-noshown in' in w for w in v))
ok('DENY: RED-SHOWN after a 0-test ok result (nothing failed) is still vacuous', any('T:redonce-nofail in' in w for w in v))
ok('DENY: RED-SHOWN only inside a longer line is not the proof line: still vacuous', any('T:redonce-inexact in' in w for w in v))
ok('collect: an old-format @@V line without rs= still parses (rs absent -> 0)', all(k != 'rs' for k in tc.get('T:mixed', {}).get('keys', {})))
ok('STEP-CUT (#85375): the first of two steps on one line ends at its own closing quote', m.step_cmd('l5pb1-aaaaaaaa-3.log', 'T:two-a') == 'cargo fmt --check -p x && echo FMT-OK')
ok('STEP-CUT: the second step on that line is still read whole', m.step_cmd('l5pb1-aaaaaaaa-3.log', 'T:two-b') == 'cargo test -p x --test \\$RT --no-fail-fast')
ok('STEP-CUT: a step with escaped quotes inside is read to its real end', 'grep -oE' in (m.step_cmd('l5pb1-aaaaaaaa-3.log', 'T:echoed') or '') and (m.step_cmd('l5pb1-aaaaaaaa-3.log', 'T:echoed') or '').endswith('done'))
ok('STEP-CUT: a fmt step sharing a line with a --test step and 0 tests is not refused V', not V([('T:two-a', 0)], {'T:two-a': dict(tot=0, nx=0, keys={})}))
ok('STEP-CUT: ... while that --test step with 0 tests still is', bool(V([('T:two-b', 0)], {'T:two-b': dict(tot=0, nx=0, keys={})})))
Z = dict(tot=0, nx=0, keys={})
for lab, exp, why in (('T:clippy', 0, 'clippy -- -D warnings names nothing'), ('T:filt', 1, 'a test-name filter after -- names a test'),
                      ('T:flags', 0, 'libtest flags after -- name nothing'), ('T:pkg', 0, "nextest -E 'package(x)' names no test"),
                      ('T:pos', 1, 'a bare positional filter names a test')):
    ok(f'{"DENY" if exp else "UNTOUCHED"}: {why} (0 tests)', bool(V([(lab, 0)], {lab: Z})) == bool(exp))
ok('ALLOW: a test-name filter that ran 1 test passes', not V([('T:filt', 0)], {'T:filt': dict(tot=1, nx=0, keys={})}))
ok('DENY: a gated-rows.tsv --test row (gated-nx log, no script literal) with 0 tests', bool(V([('T:st[az]', 0)], {'T:st[az]': Z}, 'gatednx1-aaaaaaaa-2.log')))
ok('UNTOUCHED: a gated whole-crate row and its -doc half with 0 tests', not V([('T:w[f]', 0), ('T:w[f-doc]', 0)], {'T:w[f]': Z, 'T:w[f-doc]': Z}, 'gatednx1-aaaaaaaa-2.log'))
ok('UNTOUCHED: a step whose command cannot be found is not judged', not V([('T:nowhere', 0)], {'T:nowhere': Z}, 'other-aaaaaaaa-2.log'))
ok('a RED named step stays an R: red, not a V:', not V([('T:memory-tool', 101)], {'T:memory-tool': Z}))
# XO 2 Dec (MAJOR, both ways): (1) a --no-run warm-up step then the real `cargo test --test X` is NOT refused (fails if --no-run
# is judged as a named 0-test step); (2) a step that ran ONLY --no-run is no pass for its label: it stays NOT RUN (fails if it is
# simply un-named and counted green); a red --no-run step (a compile error) stays red.
v1 = V([('T:warm', 0), ('T:d17', 0)], {'T:warm': Z, 'T:d17': dict(tot=6, nx=0, keys={})})
ok('NO-RUN (1): a --no-run warm-up step followed by the real --test step that ran 6 is not refused', v1 == [])
d = {'l5pb1-aaaaaaaa-3.log': dict(host='worker_a', mtime=1, start=1, end='DETACHED-END rc=0', steps=[('T:onlynorun', 0), ('T:d17', 0)], passed=6, notrun=[], tc={'T:onlynorun': Z, 'T:d17': dict(tot=6, nx=0, keys={})})}
why, nw = m.rows_verdict(d)
ok('NO-RUN (2): a step that ran ONLY --no-run is no result for its label (absent from the graded steps: NOT RUN)', 'T:onlynorun' not in nw and 'T:d17' in nw)
ok('NO-RUN (2): ... and it is listed NO-TEST-CLAIM, not refused V', any('NO-TEST-CLAIM: T:onlynorun' in x for x in m.LAST_IGN) and not any(w.startswith('V:') for w in why))
d['l5pb1-aaaaaaaa-3.log']['steps'] = [('T:onlynorun', 101)]; d['l5pb1-aaaaaaaa-3.log']['end'] = 'DETACHED-END rc=101'
why, nw = m.rows_verdict(d)
ok('NO-RUN: a RED --no-run step (a compile error) stays red', any('T:onlynorun newest rc=101' in w for w in why))
ok('NO-RUN: named_tests sees no claim in --no-run, a claim once a real run follows', m.named_tests('cargo test -p x --test t --no-run')[0] is False and m.named_tests('cargo test -p x --test t --no-run && cargo test -p x --test t')[0] is True)
ok('NO-RUN: `-- --no-run` after the libtest separator is not cargo\'s --no-run', m.norun_only('cargo test -p x --test t -- --no-run') is False)
# XO 2 Dec (review MED): redirects are not name filters; a real filter still is
for cmd, exp, why in (('cargo test --locked -p x --no-fail-fast 2>&1 > /tmp/f', False, 'whole crate with 2>&1 > f'),
                      ('$TL cargo test --locked -p x --features y --no-fail-fast >/tmp/o 2>&1', False, 'whole crate with >/tmp/o 2>&1'),
                      ('cargo test -p x &>/dev/null', False, 'whole crate with &>/dev/null'),
                      ('cargo test -p x 2>/dev/null | tail -n 5', False, 'whole crate with 2>/dev/null | tail'),
                      ('cargo test -p x -- some_name 2>&1 | tee /tmp/f', True, '-- name with 2>&1 | tee'),
                      ('cargo test -p x --test t >/tmp/o 2>&1', True, '--test t with >/tmp/o 2>&1'),
                      ('cargo test -p x -- 2', True, 'a bare numeric filter with no redirect is still a filter')):
    ok(f'{"NAMED" if exp else "NOT NAMED"}: {why}', m.named_tests(cmd)[0] == exp)
# XO 2 Dec (review LOW): a bad byte or a directory skips that one step without stopping the round
open(T + '/rr/launch/dir-aaaaaaaa-1.json', 'w').write('{"tag": "dir-aaaaaaaa-1", "script": "%s/rr"}' % T)
try: r = V([('T:x', 0)], {'T:x': Z}, 'dir-aaaaaaaa-1.log'); ok('a launch record whose script is a DIRECTORY: no V, no crash', r == [])
except Exception as e: ok(f'a launch record whose script is a DIRECTORY: no crash ({e!r})', False)
open(T + '/rr/launch/bad-aaaaaaaa-1.json', 'wb').write(b'\xff\xfe{not json')
try: r = V([('T:x', 0)], {'T:x': Z}, 'bad-aaaaaaaa-1.log'); ok('a launch record with bad bytes: no V, no crash', r == [])
except Exception as e: ok(f'a launch record with bad bytes: no crash ({e!r})', False)
open(T + '/rr/gated-rows.tsv', 'wb').write(b'# x\nst\tst[az]\tcargo test --locked -p st --test azure_integration \xff\xfe\n'); m._GROWS = None
try: r = V([('T:st[az]', 0)], {'T:st[az]': Z}, 'gatednx2-aaaaaaaa-2.log'); ok('a gated-rows.tsv with a bad byte is still read (no crash), its --test row still judged', len(r) == 1)
except Exception as e: ok(f'a gated-rows.tsv with a bad byte: no crash ({e!r})', False)
m.step_cmd = lambda f, lab: (_ for _ in ()).throw(RuntimeError('boom'))
try: r = V([('T:memory-tool', 0)], {'T:memory-tool': Z}); ok('any exception in one step is skipped (that step not judged), the round goes on', r == [])
except Exception as e: ok(f'an exception in step_cmd stops the round ({e!r})', False)
del os.environ['L9_VACUOUS']
ok('OFF: without L9_VACUOUS / the VACUOUS-ON file nothing is refused V', os.path.exists('/var/tmp/lane-nine/VACUOUS-ON') or not V(logs['l5pb1-aaaaaaaa-3.log']['steps'], tc))
sys.exit(1 if bad else 0)
PY
rc=$?; [ $rc = 0 ] && echo TEST-SIGNER-VACUOUS PASS || echo TEST-SIGNER-VACUOUS FAIL; exit $rc
