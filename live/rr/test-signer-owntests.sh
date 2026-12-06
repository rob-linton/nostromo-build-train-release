#!/bin/bash
# test-signer-owntests.sh: XO ruling 2 Dec 07:2xZ (#85241): the own-tests T rule. Collector @@UB/@@UC on fake logs, then the
# pure unit rule both halves: own tests ran = pass; unrelated tests, a red step, a vacuous workspace run, a second untested
# unit or a unit with no tests = refuse. SIGNER= overrides (run it on the old copy: RED).
set -u; S=${SIGNER:-/var/tmp/lane-nine/autosign-l9.py}; T=$(mktemp -d); trap 'rm -rf "$T"' EXIT
cp "$S" $T/signer.py; mkdir -p $T/home/demo/detached; D=$T/home/demo/detached
w() { printf '%b' "$2" > "$D/$1-aaaaaaaa-a.log"; }
w cargo 'x; case T:unit in T:*) echo; ( cd .. && cargo test -p sample_project-db ) > /tmp/l6o\n     Running unittests src/lib.rs (target/debug/deps/sample_project_db-5643b53b)\ntest result: ok. 12 passed; 0 failed\n   Doc-tests sample_project_db\ntest result: ok. 3 passed; 0 failed\n     Running tests/pr_x_tests.rs (/h/t/debug/deps/pr_x_tests-89ab)\ntest result: ok. 0 passed; 0 failed\n== rc=0 T:unit\nDETACHED-END rc=0\n'
w nx '        PASS [   0.012s] (1/3) sampleci-ctl::cli_tests one\n        PASS [   0.010s] sampleci-ctl two\n== rc=0 T:nx\nDETACHED-END rc=0\n'
w iso 'RESULT pr_2026_09_26_boot_tests rc=0 passed=9 ignored=0 result_lines=1\nRESULT vac_tests rc=0 passed=0 ignored=0\n== rc=0 T:check-tests-lane\nDETACHED-END rc=0\n'
w fsc 'FULL-SURFACE VERDICT=PASS arms=debug:green groups=sample_project-api:140/141;sample_project-db:15/15;sampleci-nas:0/4 features=x\n== rc=0 T:check-full-surface-classification\nDETACHED-END rc=0\n'
w py 'y; ( cd .. && python3 -m unittest discover -s tools/agent-eval ) > o; case T:agent-eval-unittest in T:*) echo\nRan 35 tests in 0.110s\n\nOK\nRan 2 tests in 0.1s\n\nFAILED (failures=1)\n== rc=0 T:agent-eval-unittest\nDETACHED-END rc=0\n'
w vss 'v; case T:check-vector-security-suites in T:*) ( cd .. && bash scripts/check-vector-security-suites.sh ) >\n    sample_project_arrow_flight   ok  passed=218 failed=0 ignored=0\n    pr_2026_10_06_cbr_agent_levels_tests   ok  passed=77 failed=0 ignored=2\n    zero_tests   ok  passed=0 failed=0 ignored=0\n== rc=0 T:check-vector-security-suites\nDETACHED-END rc=0\n'
w fl 'cd backend; case T:sqlc in T:*) echo; echo "== rc=$r T:sqlc"; done; ( cd ../chat && flutter test ) > o\ngrep x; case T:chat-tests in T:*) echo; ( bash ../scripts/check-chat-tests.sh ) > o\nz; case T:chat-suite in T:*) echo\n00:12 +40: All tests passed!\n== rc=0 T:sqlc\n== rc=0 T:chat-tests\nCHAT-TESTS VERDICT=PASS files=489/489 passed=5265 failed=0 skipped=18\n== rc=0 T:chat-suite\nDETACHED-END rc=0\n'
w mock 'm; case T:mock in T:*) echo\nMOCK-DRIVE rc=0 pass=24 fail=0\nMOCK-ROW: PASS\n== rc=0 T:mock\nk; case T:mockred in T:*) echo\nMOCK-ROW: FAIL\n== rc=1 T:mockred\nDETACHED-END rc=1\n'
w pydup 'y; ( cd .. && python3 -m unittest discover -s tools/agent-eval ) > o; case T:pyd in T:*) echo\nRan 23 tests in 0.050s\n\nOK\n-- tail\nRan 23 tests in 0.050s\n\nOK\n== rc=0 T:pyd\nz; case T:pyd2 in T:*) echo\nRan 23 tests in 0.050s\n\nOK\n== rc=0 T:pyd2\nDETACHED-END rc=0\n'
python3 - "$T" <<'PY'
import sys, os, subprocess, importlib.util, collections
T = sys.argv[1]; sp = importlib.util.spec_from_file_location('signer', T + '/signer.py'); m = importlib.util.module_from_spec(sp); sp.loader.exec_module(m)
bad = 0
def ok(n, c):
    global bad; bad += not c; print(('PASS ' if c else 'FAIL ') + n)
out = subprocess.run(['bash', '-c', m.COLLECT % 'aaaaaaaa'], capture_output=True, text=True, env=dict(os.environ, HOME=T + '/home')).stdout
ub = collections.defaultdict(dict); uc = collections.defaultdict(set)
for l in out.splitlines():
    p = l.split(' ')
    if p[0] == '@@UB': ub[(os.path.basename(p[1]).split('-')[0], p[2])][p[3]] = int(p[4])
    if p[0] == '@@UC': uc[(os.path.basename(p[1]).split('-')[0], p[2])].update(p[3:])
ok('collector: cargo lib binary 12 (doc-tests and a 0-passed binary not credited)', ub[('cargo', 'T:unit')] == {'sample_project_db': 12})
ok('collector: nextest ids with and without (n/m)', ub[('nx', 'T:nx')] == {'NX:sampleci-ctl::cli_tests': 1, 'NX:sampleci-ctl': 1})
ok('collector: isolated-runner RESULT, passed=0 not credited', ub[('iso', 'T:check-tests-lane')] == {'pr_2026_09_26_boot_tests': 9})
ok('collector: full-surface groups=, a 0/4 group not credited', ub[('fsc', 'T:check-full-surface-classification')] == {'CR:sample_project-api': 140, 'CR:sample_project-db': 15})
ok('collector: Python "Ran 35" + OK credited, "Ran 2" + FAILED not', ub[('py', 'T:agent-eval-unittest')] == {'PY': 35})
ok('collector: vss per-suite rows credited per binary (passed=0 not)', ub[('vss', 'T:check-vector-security-suites')] == {'sample_project_arrow_flight': 218, 'pr_2026_10_06_cbr_agent_levels_tests': 77})
tv = [l for l in out.splitlines() if l.startswith('@@V ') and 'vss-' in l]
ok('collector: vss rows give the gate a test count (@@V tot=295)', any(' tot=295 ' in l + ' ' for l in tv))
ok('collector: flutter All tests passed lands on the step that printed it (T:sqlc here: the first == rc after it)', ub[('fl', 'T:sqlc')] == {'FL': 1})
ok('collector: CHAT-TESTS VERDICT=PASS passed=N credits chat', ub[('fl', 'T:chat-suite')] == {'FLCHAT': 5265})
ok('collector: real layout: a step command sits BEFORE its case marker (T:chat-tests gets chat/, T:sqlc gets backend/)', 'chat/' in uc[('fl', 'T:chat-tests')] and 'backend/' in uc[('fl', 'T:sqlc')] and 'chat/' not in uc[('fl', 'T:sqlc')])
ok('collector: step command paths', 'tools/agent-eval' in uc[('py', 'T:agent-eval-unittest')])
# pure rule
u = m.t_units(['backend/crates/sample_project-db/src/a.rs', 'backend/migrations/1.sql', 'tools/agent-eval/x.py', 'docs/a.md', 'chat/lib/a.dart',
               'backend/Cargo.lock', 'scripts/check-x.sh', '.claude/hooks/h.py', 'Documentation/v/README.md', 'deploy/x.yml', 'e2e/a.ts'])
ok('t_units: crate, migrations (workspace-like), tool, flutter, workspace, script, other; docs/.claude/md/reports skipped',
   u == {'backend/crates/sample_project-db': 'crate', 'backend/migrations': 'workspace', 'tools/agent-eval': 'tool', 'chat': 'flutter', 'backend': 'workspace', 'scripts/check-x.sh': 'script', 'e2e/a.ts': 'other'})
ok('t_units: reports/** evidence scripts are not units', m.t_units(['reports/x/y.py', 'reports/z.sh']) == {})
cts = {'backend/crates/sample_project-db/Cargo.toml': '[package]\nname = "sample_project-db"\n[dependencies]\nname = "x"\n',
       'backend/crates/sample_project-api/Cargo.toml': '[package]\nname = "sample_project-api"\n[[test]]\nname = "pr_2026_09_26_boot_tests"\npath="tests/b.rs"\n',
       'tools/sampleci-ctl/Cargo.toml': '[package]\nname = "sampleci-ctl"\n'}
paths = ['tools/sampleci-ctl/tests/cli_tests.rs', 'backend/crates/sample_project-db/tests/pr_x_tests.rs', 'backend/crates/sample_project-api/tests/b.rs', 'tools/agent-eval/test_tasks.py', 'chat/test/a_test.dart']
b2u, p2u, hasd = m.t_index(cts, paths)
ok('t_index: lib name, tests/ stem, [[test]] name, package map', 'backend/crates/sample_project-db' in b2u['sample_project_db'] and 'backend/crates/sample_project-db' in b2u['pr_x_tests']
   and 'backend/crates/sample_project-api' in b2u['pr_2026_09_26_boot_tests'] and p2u['sampleci-ctl'] == 'tools/sampleci-ctl' and hasd.get('backend/crates/sample_project-db'))
def L(**steps):   # name -> (rc, ub, uc)
    return {f'{n}-aaaaaaaa-a.log': dict(steps=[(f'T:{n}', rc)], ub={f'T:{n}': ub}, uc={f'T:{n}': set(uc)}) for n, (rc, ub, uc) in steps.items()}
gh = lambda unit: unit == 'backend/crates/sample_project-db'
hh = lambda pth: pth == 'scripts/test-check-x.sh' or pth == 'scripts/check-x.sh'
def own(files, logs): return m.t_own(files, logs, {}, b2u, p2u, hasd, paths, gh, hh, serves={})
n, _ = own(['tools/agent-eval/a.py', 'docs/x.md'], L(bt=(0, {'sample_project_db': 1466}, ())))
ok('#85241 shape: only unrelated bin-target tests at the head -> refuse', n == ['T: unit tools/agent-eval: no green step at this head ran a test of it'])
n, nt = own(['tools/agent-eval/a.py', 'docs/x.md'], L(bt=(0, {'sample_project_db': 1466}, ()), py=(0, {'PY': 35}, ('tools/agent-eval',))))
ok('#85241 shape + its own Python tests (step names tools/agent-eval) -> pass', n == [] and any('tools/agent-eval tested' in x for x in nt))
n, _ = own(['tools/agent-eval/a.py'], L(py=(0, {'PY': 35}, ('tools/other',))))
ok('Python tests of ANOTHER tool do not count', n != [])
n, _ = own(['backend/crates/sample_project-api/src/x.rs'], L(tl=(0, {'pr_2026_09_26_boot_tests': 9}, ())))
ok('crate tested by a workspace run that executed a binary of it -> pass', n == [])
n, _ = own(['backend/crates/sample_project-api/src/x.rs'], L(tl=(0, {'pr_x_tests': 9}, ())))
ok('workspace run with no binary of the crate (vacuous for it) -> refuse', n == ['T: unit backend/crates/sample_project-api: no green step at this head ran a test of it'])
n, _ = own(['backend/crates/sample_project-api/src/x.rs'], L(tl=(1, {'pr_2026_09_26_boot_tests': 9}, ())))
ok('a red step never counts', n != [])
n, _ = own(['backend/crates/sample_project-api/src/x.rs'], L(fs=(0, {'CR:sample_project-api': 140}, ())))
ok('full-surface groups= credit the crate', n == [])
n, _ = own(['backend/crates/sample_project-api/src/x.rs', 'backend/crates/sample_project-db/src/y.rs'], L(fs=(0, {'CR:sample_project-api': 140}, ())))
ok('strict: a second changed crate with no tested row -> refuse', n == ['T: unit backend/crates/sample_project-db: no green step at this head ran a test of it'])
n, _ = own(['tools/sampleci-ctl/src/a.rs'], L(nx=(0, {'NX:sampleci-ctl::cli_tests': 4}, ())))
ok('nextest id credits the tool package', n == [])
n, _ = own(['tools/notests/src/a.rs'], {})
ok('(f) a unit with no tests -> "has no tests"', n == ['T: unit tools/notests has no tests'])
n, _ = own(['chat/lib/a.dart'], L(fl=(0, {'FL': 1}, ('chat/',))))
ok('flutter pass in a step naming chat/ -> pass', n == [])
n, _ = own(['backend/Cargo.lock'], L(u=(0, {'sample_project_db': 3}, ())))
ok('workspace file: any backend crate binary -> pass', n == [])
n, _ = own(['chat/lib/a.dart'], L(cs=(0, {'FLCHAT': 5265}, ())))
ok('chat suite verdict credits chat', n == [])
n, _ = own(['backend/migrations/9.sql'], L(u=(0, {'pr_2026_09_26_boot_tests': 3}, ())))
ok('migration: any backend crate binary at the head -> pass', n == [])
n, _ = own(['docs/a.md', '.claude/x.py'], {})
ok('docs and .claude only -> no T reason', n == [])
n, _ = own(['e2e/a.ts'], {})
ok('other code with no mapped test -> refuse', n and 'has no tests' in n[0])
ok('collector: MOCK-ROW: PASS credits MOCK, MOCK-ROW: FAIL does not', ub[('mock', 'T:mock')] == {'MOCK': 1} and ('mock', 'T:mockred') not in ub)
ok('t_units: chat/design/mock is its own mock unit; chat/lib stays flutter', m.t_units(['chat/design/mock/mock.js', 'chat/lib/a.dart', 'chat/design/mock/s.png']) == {'chat/design/mock': 'mock', 'chat': 'flutter'})
n, nt = own(['chat/design/mock/mock.js', 'chat/design/mock/README.md'], L(mock=(0, {'MOCK': 1}, ())))
ok('#85018 shape: mock files + a green mock row -> pass', n == [] and any('chat/design/mock tested' in x for x in nt))
n, _ = own(['chat/design/mock/mock.js'], L(cs=(0, {'FLCHAT': 5265}, ())))
ok('the chat Flutter suite is not a test of the mock -> refuse', n == ['T: unit chat/design/mock: no green step at this head ran a test of it'])
n, _ = own(['chat/design/mock/mock.js'], L(mock=(1, {'MOCK': 1}, ())))
ok('a red mock row does not credit', n != [])
n, _ = own(['chat/design/mock/mock.js', 'chat/lib/a.dart'], L(mock=(0, {'MOCK': 1}, ())))
ok('mock row does not credit chat Dart -> refuse for chat', any(x.startswith('T: unit chat:') for x in n))
ok('collector: a step printing its Python run twice (cat + tail) counts it once; the next step counts its own', ub[('pydup', 'T:pyd')] == {'PY': 23} and ub[('pydup', 'T:pyd2')] == {'PY': 23})
print('TEST-SIGNER-OWNTESTS: ' + ('PASS' if bad == 0 else 'FAIL')); sys.exit(1 if bad else 0)
PY
