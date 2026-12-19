#!/usr/bin/env python3
"""Fixture for signer-failures-block. Usage: python3 fixture.py <autosign-l9.py>. Exit 0 = every case passes.

It takes the INHERITED emitter (the awk after `# @@PK-END` in COLLECT) and inh_items() out of the given file, without
running the signer, and grades three cargo outputs. Case 1 is the 18 Dec defect: with --nocapture a tracing line lands on
the "test X ... " line, so no "test X ... FAILED" line and no "---- X stdout ----" block exist; only cargo's closing
"failures:" block names the two failures. Today's live file reads "2 failed but 0 named"."""
import ast, collections, re, subprocess, sys, tempfile

src = open(sys.argv[1]).read()
tree = ast.parse(src)
collect = next(n.value.value for n in tree.body if isinstance(n, ast.Assign) and getattr(n.targets[0], 'id', '') == 'COLLECT')
fn = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == 'inh_items')
ns = {'re': re, 'collections': collections}
exec(compile(ast.Module(body=[fn], type_ignores=[]), 'inh_items', 'exec'), ns)
inh_items = ns['inh_items']
a = collect.index("awk -v F=\"$f\" 'function em(k, v)")
b = collect.index("' \"$f\"   # L9 12 Dec INHERITED", a)
prog = collect[a + len("awk -v F=\"$f\" '"):b]

def grade(log):
    with tempfile.NamedTemporaryFile('w', suffix='.log', delete=False) as t:
        t.write(log + '\n== rc=101 T:sample_project-api-api_05\n')
    out = subprocess.run(['awk', '-v', 'F=x.out', prog, t.name], capture_output=True, text=True, check=True).stdout
    ev = []
    for l in out.splitlines():
        p = l.split(' ', 4)
        if p[0] == '@@FI' and len(p) >= 5: ev.append((p[3], p[4]))
    return inh_items(ev)

R = '     Running tests/api_05.rs (target/debug/deps/api_05-0123456789abcdef)\n'
cases = {
 'nocapture: names only in the failures: block': (R +
   'running 3 tests\n'
   'test a::one ... 2026-12-18T01:40:00Z  WARN sample_project_db::pool: DSN has NO client cert\n'
   'ok\n'
   'test a::two ... 2026-12-18T01:40:01Z  WARN sample_project_api::state: System not initialized\n'
   "thread 'a::two' panicked at tests/api_05.rs:10:5:\nassertion failed\n"
   'FAILED\n'
   'test a::three ... 2026-12-18T01:40:02Z  INFO x: y\nFAILED\n'
   '\nfailures:\n    a::three\n    a::two\n\n'
   'test result: FAILED. 1 passed; 2 failed; 0 ignored; 0 measured; 0 filtered out; finished in 1.00s\n',
   frozenset({'api_05::a::two', 'api_05::a::three'})),
 'plain output: both blocks, the same two names': (R +
   'running 3 tests\ntest a::one ... ok\ntest a::two ... FAILED\ntest a::three ... FAILED\n\n'
   'failures:\n\n---- a::two stdout ----\n    stack\nassertion failed\n\n---- a::three stdout ----\nboom\n\n'
   'failures:\n    a::three\n    a::two\n\n'
   'test result: FAILED. 1 passed; 2 failed; 0 ignored; 0 measured; 0 filtered out; finished in 1.00s\n',
   frozenset({'api_05::a::two', 'api_05::a::three'})),
 'an indented word in a stdout block is not a name': (R +
   'running 1 test\ntest a::two ... FAILED\n\nfailures:\n\n---- a::two stdout ----\n    stack\n    backtrace\n\n'
   'failures:\n    a::two\n\n'
   'test result: FAILED. 0 passed; 1 failed; 0 ignored; 0 measured; 0 filtered out; finished in 1.00s\n',
   frozenset({'api_05::a::two'})),
}
fails = 0
# the shell quoting: COLLECT runs as a bash script on the host, so it must parse there (L9 20 Dec: an apostrophe in an awk
# comment ended the single quote early; the cases below lift the awk in Python and could not see it)
sh = subprocess.run(['bash', '-n'], input=collect, capture_output=True, text=True)
ok = sh.returncode == 0
fails += not ok
print(('PASS ' if ok else 'FAIL ') + 'COLLECT parses as bash (bash -n)' + ('' if ok else ': ' + sh.stderr.strip()[:200]))
for name, (log, want) in cases.items():
    got, why = grade(log)
    ok = got == want
    fails += not ok
    print(('PASS ' if ok else 'FAIL ') + name + ('' if ok else f': got {sorted(got) if got else None} ({why})'))
print(f'{len(cases) + 1 - fails} of {len(cases) + 1} pass')
sys.exit(1 if fails else 0)
