#!/usr/bin/env python3
"""test-lib-feature-gate.py [named-cover.py]   the --lib step turns on the features that gate the edited src files (24 Dec 2026).
Read-only: runs the given named-cover.py on real merge commits (head = the merge, base = its parent) and on #88803's head.
Default: the file beside this one. Run it on the live file before the install (it must FAIL) and after (it must PASS)."""
import os, subprocess, sys
F = os.path.abspath(sys.argv[1]) if len(sys.argv) > 1 else os.path.join(os.path.dirname(os.path.abspath(__file__)), 'named-cover.py')
R = '/home/reviewer/src/sample_project6'
rev = lambda x: subprocess.run(['git', '-C', R, 'rev-parse', x], capture_output=True, text=True).stdout.strip()
def step(h, b, label):
    o = subprocess.run([sys.executable, '-I', F, '0', rev(h), b], capture_output=True, text=True, env=dict(os.environ, NAMED_COVER_LOG='/dev/null'))
    return next((l for l in o.stdout.splitlines() if l.startswith(f'T:{label}|')), None)
form = lambda pkg, feats: (f'T:{pkg}-lib|( @TL@ cargo test --locked --no-fail-fast -p {pkg}{" --features " + feats if feats else ""} --lib -- --test-threads=1 )')
bad = 0
def case(name, got, want):
    global bad
    ok = got == want; bad += not ok; print(('PASS ' if ok else 'FAIL ') + name + ('' if ok else f'\n   got  {got}\n   want {want}'))
case('#88803 src/audit_tool.rs, gated on its mod line in lib.rs', step('d9cf59ff', 'origin/main', 'sampleci-mcp-lib'), form('sampleci-mcp', 'mcp-server'))
case('#88884 src/small_round.rs, sampleci-agent runner', step('0a84ce61', rev('0a84ce61^'), 'sampleci-agent-lib'), form('sampleci-agent', 'runner'))
case('#89034 src/classify_adapter.rs, docextract', step('061b0744', rev('061b0744^'), 'sample_project-docextract-lib'), form('sample_project-docextract', 'classify-adapter'))
case('#89125 a named test step is unchanged', step('aea9efaf', 'origin/main', 'sampleci-mcp-named'),
     'T:sampleci-mcp-named|( @TL@ cargo test --locked --no-fail-fast -p sampleci-mcp --features mcp-server --test call_api_tool -- --test-threads=1 )')
for sha, pkg in [l.split() for l in open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'ungated-cases.txt')) if l.strip() and l[0] != '#']:
    case(f'ungated {pkg} at {sha}: byte-identical to the old form', step(sha, rev(sha + '^'), pkg + '-lib'), form(pkg, ''))
print(f'{bad} failed'); sys.exit(1 if bad else 0)
