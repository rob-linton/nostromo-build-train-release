#!/usr/bin/env python3
"""L6 3 Dec (XO 10:33 ruling): test-file-only check for the nine cut-33 heads. Read-only.
Per PR: files vs merge-base(head, origin/main); test-only = every file is backend/crates/<c>/tests/<name>.rs (top level);
program = the [[test]] whose path is that file, else (autotests not false) the auto target 'tests/<name>.rs';
fallback WHOLE-CRATE if another file in the crate names the file (#[path], include!, mod <stem>) or the mapping fails.
Pass evidence: a row at the head whose step ran 'tests/<name>.rs' with >0 passed and step rc 0 (signer collect() tc keys).
Note: cargo metadata is NOT run (no local cargo rule); mapping reads Cargo.toml [[test]] + auto-discovery instead."""
import importlib.util, re, subprocess, sys, tomllib
G = '/home/reviewer/src/sample_project6'
sys.argv = ['x']
spec = importlib.util.spec_from_file_location('a', '/var/tmp/lane-nine/autosign-l9.py'); a = importlib.util.module_from_spec(spec); spec.loader.exec_module(a)
def git(*x): return subprocess.run(['git', '-C', G, *x], capture_output=True, text=True)
pairs = [x.split(':') for x in open('/tmp/lane_six/nine-args.txt').read().split()]
git('fetch', '-q', 'origin', 'main', *[f'+pull/{p}/head:refs/l6/pr{p}' for p, _ in pairs])
logs = a.collect(sorted({h[:8] for _, h in pairs}))
for p, H in pairs:
    mb = git('merge-base', H, 'origin/main').stdout.strip()
    files = [f for f in git('diff', '--name-only', mb, H).stdout.split() if f]
    rx = [re.fullmatch(r'backend/crates/([^/]+)/tests/([^/]+)\.rs', f) for f in files]
    if not files or not all(rx):
        print(f'#{p} {H[:8]} NOT-TEST-ONLY: {" ".join(f for f, m in zip(files, rx) if not m)[:160]}'); continue
    out = []
    for f, m in zip(files, rx):
        c, stem = m.group(1), m.group(2)
        try: ct = tomllib.loads(git('show', f'{H}:backend/crates/{c}/Cargo.toml').stdout)
        except Exception as e: out.append(f'{f}: WHOLE-CRATE (Cargo.toml unreadable {e})'); continue
        rel = f'tests/{stem}.rs'; tests = ct.get('test', []) or []
        hit = [t for t in tests if t.get('path') in (rel, './' + rel)]
        auto = ct.get('package', {}).get('autotests', True)
        if hit: prog = hit[0].get('name', stem)
        elif auto: prog = stem
        else: out.append(f'{f}: WHOLE-CRATE (autotests=false, no [[test]] path)'); continue
        refs = [l for l in git('grep', '-nE', rf'(#\[path[^]]*{re.escape(stem)}\.rs|include!\([^)]*{re.escape(stem)}\.rs|\bmod {re.escape(stem)}\b)', H, '--', f'backend/crates/{c}').stdout.splitlines() if f'{c}/tests/{stem}.rs:' not in l]
        if refs: out.append(f'{f}: WHOLE-CRATE (referenced: {refs[0][:120]})'); continue
        ev, red = [], []
        for lf, v in logs.items():
            if f'-{H[:8]}-' not in lf: continue
            rcs = dict(v.get('steps') or [])
            for lab, t in (v.get('tc') or {}).items():
                n = (t.get('keys') or {}).get(rel)
                if n is None: continue
                (ev if rcs.get(lab) == 0 and n > 0 else red).append(f'{lf[:-4]} {lab} passed={n} rc={rcs.get(lab)}')
        out.append(f'{f}: program {prog} ({c}) | PASS-IN: {"; ".join(ev) or "NONE"}' + (f' | NOT-OK: {"; ".join(red)}' if red else ''))
    print(f'#{p} {H[:8]} TEST-ONLY'); [print('   ' + o) for o in out]
