#!/usr/bin/env python3
"""selg.py <clone> <head40> <base-branch>: the head's OWN scripts/train2.py select_gates over merge-base(origin/<base>, head)..head
with the head's scripts/local-gates.tsv. Prints one gate token per line (script[+arg...]); cargo rows (skipped) print as
CARGO <key>, not-applicable as NA <key>. Read-only (temp dir)."""
import importlib.util, os, subprocess, sys, tempfile
G, H, BB = sys.argv[1:4]
run = lambda *a: subprocess.run(['git', '-C', G, *a], capture_output=True, text=True, check=True).stdout
d = tempfile.mkdtemp()
open(f'{d}/t2.py', 'w').write(run('show', f'{H}:scripts/train2.py'))
tsv = run('show', f'{H}:scripts/local-gates.tsv')
mb = run('merge-base', f'origin/{BB}', H).strip()
files = [x for x in run('diff', '--name-only', mb, H).splitlines() if x]
sp = importlib.util.spec_from_file_location('t2h', f'{d}/t2.py'); m = importlib.util.module_from_spec(sp)
cwd = os.getcwd(); os.chdir(G)
try:
    sp.loader.exec_module(m); sel = m.select_gates(tsv, {'PR/x': files})
finally:
    os.chdir(cwd)
print(f'# mb={mb[:8]} files={len(files)} gates={len(sel)}', file=sys.stderr)
for g in sel:
    tok = '+'.join([g['script'], *g['args']])
    print(('CARGO ' if g.get('skipped') else 'NA ' if g.get('not_applicable') else '') + tok)
